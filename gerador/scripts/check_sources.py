"""Diagnóstico das fontes: cada endereço que o gerador usa responde daqui?

    python scripts/check_sources.py                 # tabela no terminal
    python scripts/check_sources.py --json saida.json

Faz uma requisição leve por fonte (a mesma rota do gerador: Python/requests, ou curl onde o
gerador usa curl), sem novas tentativas, e mede status e tempo. Serve para descobrir, antes de
um build longo, se alguma fonte está fora do ar ou bloqueia o lugar de onde se roda (por
exemplo, as máquinas do GitHub Actions, fora do Brasil). Não grava nada em data/.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import requests  # noqa: E402

from datakit.common import ufpoly  # noqa: E402
from datakit.sources import (  # noqa: E402
    _powerbi, ageto_to, antt, antt_pedagio, antt_placas, bh, cet_sp, cnefe, der_go, der_mg, der_pe, der_se, der_sp, detran_ma,
    df_detran, dnit, dnit_icm, eptc, inmetro, joinville, juiz_de_fora, mogi_sp, municipal, osm_pbf, prf_concessions,
    prf_fines, prf_portable_radar, rio, santo_andre, sc_portable_radar, seinfra_ba, semtran_pvh, snv, transalvador,
)
from datakit.sources._http import UA  # noqa: E402

TIMEOUT = 60


def _req(method, url, **kw):
    if method == "HEAD":   # sem corpo: ler o fluxo ficaria esperando
        r = requests.head(url, headers={**UA, **kw.pop("headers", {})}, timeout=TIMEOUT, allow_redirects=True, **kw)
        return r.status_code, b""
    r = requests.request(method, url, headers={**UA, **kw.pop("headers", {})}, timeout=TIMEOUT,
                         stream=True, **kw)
    body = r.raw.read(4096, decode_content=True)   # só o começo: basta para ver se é o dado ou um bloqueio
    r.close()
    return r.status_code, body


def _curl(url):
    p = subprocess.run(["curl", "-sSL", "-m", str(TIMEOUT), "-A", "Mozilla/5.0", "-o", os.devnull,
                        "-w", "%{http_code}", url], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or f"curl saiu com {p.returncode}")
    return int(p.stdout or 0), b""


def _pbi(source):
    key = _powerbi.resource_key(source.PBI_VIEW)
    return 200, str(_powerbi.model_id(source.PBI_API, key)).encode()


def _webdav():
    r = requests.request("PROPFIND", snv.SHARE + requests.utils.quote(snv.ROUTES), auth=(snv.TOKEN, ""),
                         headers={**UA, "Depth": "1"}, timeout=TIMEOUT)
    return r.status_code, r.content[:4096]


SOURCES = [
    # (fonte, o que é, função que faz a requisição)
    ("DNIT (PNCV)", "catálogo CKAN dos radares federais", lambda: _req("GET", dnit.CKAN)),
    ("DNIT (SNV)", "rotas com km, WebDAV", _webdav),
    ("DNIT (buracos, ICM)", "catálogo CKAN", lambda: _req("GET", dnit_icm.CKAN)),
    ("ANTT (radares)", "catálogo CKAN", lambda: _req("GET", antt.CKAN)),
    ("ANTT (placas)", "catálogo CKAN", lambda: _req("GET", antt_placas.CKAN)),
    ("ANTT (pedágios)", "catálogo CKAN", lambda: _req("GET", antt_pedagio.CKAN)),
    ("PRF (concessões)", "página com a tabela de radares fixos", lambda: _req("GET", prf_concessions.PAGE)),
    ("PRF (portátil)", "página dos trechos críticos", lambda: _req("GET", prf_portable_radar.PAGE)),
    ("PRF (multas e acidentes)", "página dos dados abertos", lambda: _req("GET", prf_fines.PAGE)),
    ("Inmetro", "medidores de SP (json)", lambda: _req("GET", inmetro.URL.format(uf="SP"))),
    ("Inmetro (reserva)", "medidores do AC no PSIE (xml)", lambda: _req("GET", inmetro.RESERVE_URL.format(uf="AC"))),
    ("DER-GO (lista)", "página com a lista de equipamentos em PDF", lambda: _req("GET", der_go.PAGE)),
    ("DER-GO (malha)", "KMZ do mapa rodoviário (HEAD)", lambda: _req("HEAD", der_go.MAP_KMZ)),
    ("Artesp", "planilha de recursos (xlsx)", lambda: _req("GET", der_sp.ARTESP_XLSX)),
    ("DER-SP", "planilha de radares (xlsx)", lambda: _req("GET", der_sp.DER_SP_OWN_XLSX)),
    ("DER-SP (limites)", "lista da página Localização de radares (xml)", lambda: _req("GET", der_sp.DER_SP_LISTING_XML)),
    ("DER-MG (lista)", "página com a lista de radares", lambda: _req("GET", der_mg.PAGE)),
    ("DER-MG (malha)", "WFS da rede estadual (HEAD)", lambda: _req("HEAD", der_mg.NETWORK_URL)),
    ("DER-MG (municípios)", "API de localidades do IBGE", lambda: _req("GET", der_mg.TOWN_NAMES_URL)),
    ("SIE-SC (portátil)", "lista em PDF", lambda: _req("GET", sc_portable_radar.PDF_URL)),
    ("DER-PE", "página com a tabela de lombadas", lambda: _req("GET", der_pe.URL)),
    ("DER-PE (mistos)", "página com a lista de equipamentos mistos", lambda: _req("GET", der_pe.MISTOS_URL)),
    ("DER-SE", "página com a planilha", lambda: _req("GET", der_se.PAGE)),
    ("AGETO-TO", "página com a lista em PDF", lambda: _req("GET", ageto_to.PAGE)),
    ("Detran-MA", "página com a lista em PDF", lambda: _req("GET", detran_ma.PAGE)),
    ("SEINFRA-BA", "página com a lista em PDF", lambda: _req("GET", seinfra_ba.PAGE)),
    ("João Pessoa", "ArcGIS", lambda: _req("GET", municipal.PMJP_FS, params={"where": "1=1", "returnCountOnly": "true", "f": "json"})),
    ("Fortaleza", "GeoJSON", lambda: _req("GET", municipal.FORTALEZA_GEOJSON)),
    ("Recife", "CSV", lambda: _req("GET", municipal.RECIFE_CSV)),
    ("BH (BHTrans)", "catálogo CKAN (via curl)", lambda: _curl(bh.CKAN)),
    ("Detran-DF", "ArcGIS", lambda: _req("GET", df_detran.BASE, params={"f": "json"})),
    ("Rio (lista)", "página da lista de radares", lambda: _req("GET", rio.LIST_PAGE)),
    ("Rio (geocodificador)", "ArcGIS da prefeitura", lambda: _req("GET", rio.GEOCODE, params={"SingleLine": "AVENIDA BRASIL 1000", "f": "json"})),
    ("Rio (trechos)", "ArcGIS da prefeitura", lambda: _req("GET", rio.SEGMENTS_URL, params={"where": "1=1", "returnCountOnly": "true", "f": "json"})),
    ("Curitiba (Setran)", "página da fiscalização eletrônica", lambda: _req("GET", municipal.CURITIBA_PAGE)),
    ("Porto Alegre (EPTC)", "Power BI público", lambda: _pbi(eptc)),
    ("CET-SP (radares)", "Power BI público", lambda: _pbi(cet_sp)),
    ("CET-SP (reserva)", "CSV da CET no GitHub (HEAD)", lambda: _req("HEAD", cet_sp.GITHUB_CSV)),
    ("Salvador (Transalvador)", "página do mapa", lambda: _req("GET", transalvador.PAGE)),
    ("Porto Velho (SEMTRAN)", "página com a planilha em PDF", lambda: _req("GET", semtran_pvh.PAGE)),
    ("Mogi das Cruzes (Prefeitura)", "CSV da lista de radares (portal CKAN)", lambda: _req("GET", mogi_sp.CSV_URL)),
    ("Juiz de Fora (Prefeitura)", "ArcGIS (camada dos radares)", lambda: _req("GET", juiz_de_fora.LAYER, params={"where": "1=1", "returnCountOnly": "true", "f": "json"})),
    ("Santo André (Semob)", "página com a lista em PDF", lambda: _req("GET", santo_andre.PAGE)),
    ("Joinville (Prefeitura)", "página com um PDF por local", lambda: _req("GET", joinville.PAGE)),
    ("CET-SP (limites)", "GeoSampa WFS", lambda: _req("GET", cet_sp.WFS, params={"service": "WFS", "request": "GetCapabilities"})),
    ("OpenStreetMap", "Geofabrik (HEAD do extrato)", lambda: _req("HEAD", f"{osm_pbf.GEOFABRIK_BASE}/norte/norte-latest.osm.pbf")),
    ("IBGE (malha das UFs)", "API de malhas v3", lambda: _req("GET", ufpoly.MESH_URL)),
    ("IBGE (CNEFE)", "pasta dos endereços do Acre", lambda: _req("GET", f"{cnefe.BASE}/12_AC/")),
]


def _looks_blocked(body: bytes) -> bool:
    b = body[:2000].lower().replace(b"cdnjs.cloudflare.com", b"")   # as páginas da PRF puxam um estilo de lá
    return any(s in b for s in (b"captcha", b"access denied", b"forbidden", b"cloudflare", b"request rejected",
                                b"location.replace", b"bot protection"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="grava o resultado neste arquivo")
    args = ap.parse_args(argv)
    out = []
    for name, desc, fn in SOURCES:
        t0 = time.time()
        try:
            status, body = fn()
            ok = 200 <= status < 400 and not _looks_blocked(body)
            error = "" if ok else ("página de bloqueio" if _looks_blocked(body) else f"HTTP {status}")
        except Exception as e:  # noqa: BLE001
            status, ok, error = 0, False, f"{type(e).__name__}: {e}"[:200]
        dt = time.time() - t0
        out.append({"fonte": name, "o_que": desc, "ok": ok, "status": status, "segundos": round(dt, 1), "erro": error})
        print(f"{'OK  ' if ok else 'FALHA'} {name:22} {status:>4} {dt:6.1f}s  {desc}{'  -> ' + error if error else ''}", flush=True)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
    failures = [x["fonte"] for x in out if not x["ok"]]
    print(f"\n{len(out) - len(failures)}/{len(out)} fontes responderam" + (f"; falharam: {', '.join(failures)}" if failures else ""))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
