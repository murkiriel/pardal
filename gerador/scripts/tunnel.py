"""Túnel da geração no GitHub Actions: sai por um servidor da VPN no Brasil que os sites aceitem.

    WG_CONF="$(cat vpn.conf)" TUNNEL_HOSTS="www.gov.br der.se.gov.br" python scripts/tunnel.py up

Vários sites do governo só aceitam conexão do Brasil, e o tráfego para eles (`TUNNEL_HOSTS`) sai por uma
VPN. De 08 a 10/12/2026 eles barraram também o servidor que a configuração traz: o túnel subia e saía por
São Paulo, mas o IBGE respondia 403 e o www.gov.br, o DER-SE e o DNIT não abriam conexão. As fontes ficaram
duas semanas na cópia guardada.

A chave de uma conta da Mullvad vale em todos os servidores dela: trocar de servidor é trocar a chave
pública e o endereço da seção [Peer]. Então `up` tenta o servidor da configuração e, se mais de
ENOUGH_CLOSED sites não abrirem por ele, os outros do Brasil, começando pelos de outro provedor (o bloqueio
costuma ser por faixa de endereços). Fica com o primeiro que basta ou, no fim, com o melhor. O site que
responde 403 conta como fechado; o que responde erro 5xx conta como aberto, porque o problema é dele e
trocar de servidor não ajuda.

No empate vale o que foi tentado antes, e a cada dia começa outro provedor. Em 27/12/2026 os de Fortaleza e os da Eisenia
abriam 6 de 10: por uns Curitiba não abria, pelos outros a SIE-SC. Com a ordem fixa, Curitiba não seria lida nunca.

Sai com 0 se há um túnel de pé com saída no Brasil, e com 1 se não há: quem chama decide seguir sem ele.
Nada da configuração vai para o log, só o nome público do servidor. O que toca a máquina (`System`) é
injetado, para os testes usarem um falso (datakit/tests/test_tunnel.py).
"""
from __future__ import annotations

import argparse
import os
import re
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import requests

RELAYS_URL = "https://api.mullvad.net/www/relays/wireguard/"
EXIT_HOST = "am.i.mullvad.net"   # só confere a saída do túnel; não é fonte
EXIT_URL = f"https://{EXIT_HOST}/json"
CONF_PATH = "/etc/wireguard/wg0.conf"
PORT = 51820
CONNECT_S, READ_S = 8, 15
# Sites fechados que ainda valem como "este servidor basta": sempre há um portal do governo fora do ar.
ENOUGH_CLOSED = 1
# Endereços reserva (a fonte principal é outra): vão pelo túnel, mas não contam na escolha do servidor.
SPARE_HOSTS = ("psie.inmetro.gov.br",)
# Tempo total para procurar servidor. Depois disto fica o melhor que apareceu.
BUDGET_S = 420.0
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"}

# O que pedir a cada site e o texto que a página tem de trazer. O padrão é a página inicial. O da CET-Rio
# responde 200 de fora do Brasil, mas sem o link da lista: sem o texto, o servidor não serve.
CHECKS: Dict[str, Tuple[str, str]] = {
    "servicodados.ibge.gov.br": ("/api/v1/localidades/estados/31/municipios", ""),
    "www.gov.br": ("/prf/pt-br/assuntos/fiscalizacao-de-velocidade/radares-fixos", ""),
    "der.se.gov.br": ("/localizacao-de-radares-fixos/", ""),
    "cetrio.prefeitura.rio": ("/fiscalizacao-eletronica/", "ListagemSMTR.pdf"),
}


@dataclass(frozen=True)
class Server:
    name: str
    city: str
    provider: str
    ip: str
    pubkey: str


# Os servidores do Brasil em 24/12/2026, para quando a lista pública não responder. A lista ao vivo vale mais.
FALLBACK = (
    Server("br-for-wg-001", "Fortaleza", "Zenlayer", "98.98.12.178", "CiPqGvrQidRVmKc6T8TORsAAZtQbsGzNEAKyd1iVlWY="),
    Server("br-for-wg-002", "Fortaleza", "Zenlayer", "98.98.12.182", "qXISz0Kl4oC0sypcjD6hIxplv8zzZGIJPQZc4/EGz2k="),
    Server("br-sao-wg-201", "Sao Paulo", "DataPacket", "169.150.198.66", "8c9M6w1BQbgMVr/Zgrj4GwSdU6q3qfQfWs17kMLC9y4="),
    Server("br-sao-wg-202", "Sao Paulo", "DataPacket", "169.150.198.79", "jWURoz8SLBUlRTQnAFTA/LDZUTpvlO0ghiVWH7MgaHQ="),
    Server("br-sao-wg-301", "Sao Paulo", "Eisenia", "147.90.89.3", "mWkFN+rnHoC8l/i4p1pj6E8aSZVYnJNu/68F/dhs4xM="),
    Server("br-sao-wg-302", "Sao Paulo", "Eisenia", "147.90.89.61", "Xv1QvURPbgywITL6MNVhbYtfZXTm0lR98SPaf3AXeCc="),
    Server("br-sao-wg-304", "Sao Paulo", "Eisenia", "147.90.89.177", "hmO6+lN2CrWMFdpiPtSZ3oPRmcsJlpIi00P+c5p6rQQ="),
)


# ── puro ─────────────────────────────────────────────────────────────────────

def parse_relays(payload: Iterable[dict]) -> List[Server]:
    """Os servidores ativos do Brasil na lista pública da Mullvad."""
    out = []
    for r in payload:
        if r.get("country_code") == "br" and r.get("active") and r.get("pubkey") and r.get("ipv4_addr_in"):
            out.append(Server(str(r.get("hostname")), str(r.get("city_name") or "?"), str(r.get("provider") or "?"),
                              str(r["ipv4_addr_in"]), str(r["pubkey"])))
    return out


def _value(conf: str, key: str) -> str:
    m = re.search(rf"^[ \t]*{key}[ \t]*=[ \t]*(\S+)", conf, re.M | re.I)
    return m.group(1) if m else ""


def order(servers: Sequence[Server], conf: str, turn: int = 0) -> List[Optional[Server]]:
    """A ordem de tentar: None (o servidor da própria configuração), um de cada outro provedor, os demais. `turn`: a vez de
    qual dos outros provedores vir primeiro."""
    own_key = _value(conf, "PublicKey")
    own = next((s for s in servers if s.pubkey == own_key), None)
    others = sorted((s for s in servers if s.pubkey != own_key), key=lambda s: s.name)
    seen = {own.provider} if own else set()
    first: List[Server] = []
    rest: List[Server] = []
    for s in others:
        (rest if s.provider in seen else first).append(s)
        seen.add(s.provider)
    turn = turn % len(first) if first else 0
    return [None, *first[turn:], *first[:turn], *rest]


def render(conf: str, ips: Sequence[str], server: Optional[Server]) -> str:
    """A configuração do wg0: sem DNS, só os `ips` pelo túnel e, com `server`, a chave e o endereço dele."""
    lines = [ln for ln in conf.splitlines() if not re.match(r"[ \t]*DNS[ \t]*=", ln, re.I)]
    allowed = "AllowedIPs = " + ", ".join(f"{ip}/32" for ip in ips)
    values = {"AllowedIPs": allowed}
    if server is not None:
        port = _value(conf, "Endpoint").rpartition(":")[2]
        values["PublicKey"] = f"PublicKey = {server.pubkey}"
        values["Endpoint"] = f"Endpoint = {server.ip}:{port if port.isdigit() else PORT}"
    out = []
    for ln in lines:
        key = next((k for k in values if re.match(rf"[ \t]*{k}[ \t]*=", ln, re.I)), None)
        out.append(values[key] if key else ln)
    return "\n".join(out) + "\n"


def is_open(status: int, text: str, needed: str) -> bool:
    """O site atende por aqui? 403 e 451 são recusa ao endereço; 5xx é problema do site, não do caminho."""
    return status not in (403, 451) and (not needed or needed in text)


def label(server: Optional[Server]) -> str:
    return "o da configuração" if server is None else f"{server.name} ({server.city})"


# ── a máquina ────────────────────────────────────────────────────────────────

class System:
    """O que toca a rede e o sistema. Os testes usam um falso com os mesmos métodos."""

    def relays(self) -> List[Server]:
        try:
            r = requests.get(RELAYS_URL, headers=UA, timeout=(CONNECT_S, READ_S))
            r.raise_for_status()
            return parse_relays(r.json()) or list(FALLBACK)
        except (requests.RequestException, ValueError, AttributeError) as e:
            print(f"[túnel] a lista de servidores da VPN não respondeu ({type(e).__name__}): uso a guardada")
            return list(FALLBACK)

    def addresses(self, hosts: Sequence[str]) -> List[str]:
        ips: Set[str] = set()
        for h in hosts:
            try:
                ips.update(str(i[4][0]) for i in socket.getaddrinfo(h, 443, socket.AF_INET, socket.SOCK_STREAM))
            except OSError:
                print(f"[túnel] {h}: o nome não resolveu")
        return sorted(ips)

    def up(self, conf: str) -> bool:
        """Grava a configuração e sobe o wg0. A saída do wg-quick não vai para o log: ela traz a configuração."""
        quiet = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        for args, text in ((["tee", CONF_PATH], conf), (["chmod", "600", CONF_PATH], None),
                           (["wg-quick", "up", "wg0"], None)):
            if subprocess.run(["sudo", *args], input=text, text=True, **quiet).returncode != 0:  # type: ignore[call-overload]
                return False
        return True

    def down(self) -> None:
        subprocess.run(["sudo", "wg-quick", "down", "wg0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def exits_in_brazil(self) -> bool:
        try:
            j = requests.get(EXIT_URL, headers=UA, timeout=(CONNECT_S, READ_S)).json()
        except (requests.RequestException, ValueError):
            return False
        return bool(j.get("mullvad_exit_ip")) and j.get("country") == "Brazil"

    def closed(self, hosts: Sequence[str]) -> List[str]:
        """Os sites que não atendem por este caminho, todos ao mesmo tempo."""
        def fails(host: str) -> bool:
            path, needed = CHECKS.get(host, ("/", ""))
            try:
                r = requests.get(f"https://{host}{path}", headers=UA, timeout=(CONNECT_S, READ_S))
            except requests.RequestException:
                return True
            return not is_open(r.status_code, r.text if needed else "", needed)
        with ThreadPoolExecutor(max_workers=max(1, len(hosts))) as pool:
            return [h for h, bad in zip(hosts, pool.map(fails, hosts)) if bad]


# ── a escolha ────────────────────────────────────────────────────────────────

def up(conf: str, hosts: Sequence[str], system: System, clock: Callable[[], float] = time.monotonic, turn: int = 0) -> bool:
    """Deixa de pé o túnel pelo servidor que mais sites aceitam. False se nenhum saiu pelo Brasil. `turn`: ver order()."""
    sites = [h for h in hosts if h != EXIT_HOST and h not in SPARE_HOSTS]
    servers, ips = system.relays(), system.addresses(hosts)
    if not ips:
        print("[túnel] nenhum dos sites resolveu o nome")
        return False
    print(f"[túnel] {len(sites)} sites, {len(ips)} endereços pelo túnel")
    start = clock()
    best: Optional[Tuple[int, Optional[Server], List[str]]] = None
    current: Optional[Server] = None
    standing = False
    for server in order(servers, conf, turn):
        if best is not None and clock() - start > BUDGET_S:
            print("[túnel] acabou o tempo de procurar servidor")
            break
        if standing:
            system.down()
        standing = system.up(render(conf, ips, server))
        if not standing or not system.exits_in_brazil():
            print(f"[túnel] {label(server)}: não respondeu ou não saiu pelo Brasil")
            system.down()
            standing = False
            continue
        current = server
        closed = system.closed(sites)
        print(f"[túnel] {label(server)}: {len(sites) - len(closed)} de {len(sites)} sites abriram"
              + (f"; fechados: {', '.join(closed)}" if closed else ""))
        if best is None or len(closed) < best[0]:
            best = (len(closed), server, closed)
        if len(closed) <= ENOUGH_CLOSED:
            break
    if best is None:
        return False
    if not standing or current != best[1]:
        if standing:
            system.down()
        if not system.up(render(conf, ips, best[1])):
            return False
    print(f"[túnel] fica {label(best[1])}")
    if best[0] > ENOUGH_CLOSED:
        print(f"::warning::a VPN não abriu {best[0]} sites por nenhum servidor do Brasil: {', '.join(best[2])}")
    return True


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Túnel da geração por um servidor da VPN que os sites aceitem.")
    ap.add_argument("action", choices=["up"])
    ap.parse_args(argv)
    conf, hosts = os.environ.get("WG_CONF", ""), os.environ.get("TUNNEL_HOSTS", "").split()
    if not conf.strip() or not hosts:
        print("[túnel] faltam WG_CONF ou TUNNEL_HOSTS")
        return 1
    return 0 if up(conf, hosts, System(), turn=date.today().toordinal()) else 1


if __name__ == "__main__":
    sys.exit(main())
