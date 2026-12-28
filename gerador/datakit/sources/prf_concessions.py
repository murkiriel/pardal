"""PRF — radares fixos das concessões federais, pela planilha que a página "Radares fixos" da PRF mostra.

A página oficial (gov.br) não traz arquivo: põe num iframe uma tabela externa ("TABELA DE RADARES FIXOS",
`mapas-html.vercel.app/tabela.html`), que lê uma planilha por um Google Apps Script (JSON público, sem chave,
`{"records": [...]}`). O endereço do script sai da tabela, e o da tabela, da página: quem mudar um deles não quebra os
outros. Medido em 2026-10-08: 1.589 equipamentos de 33 concessionárias em 15 UFs, 1.205 com coordenada; ATIVO 819,
INOPERANTE 491, "E/L ou CERTIFICADO VENCIDOS" 279 (estudo técnico ou aferição vencidos). Cada um traz UF, BR, km, o
sentido do km (crescente, decrescente, ambos), a coordenada e o limite de leves e de pesados.

Fonte informal: fora do gov.br, sem licença escrita, apontada pela página oficial da PRF. Uso (apply): o radar do pacote
que a planilha dá como inoperante ou vencido (a até MATCH_M), sem equipamento ativo dela por perto, sai inativo; o
equipamento ativo dela sem radar nenhum do pacote a até MATCH_M entra, com a fonte "PRF", o limite de leves e o rumo pelo
SNV. Em Goiás (03/10/2026): 10 ativos faltavam no pacote e 37 radares ativos no pacote estavam inoperantes ou vencidos.

A lista da ANTT traz a mesma BR e o mesmo km, digitados à parte. Por eles: o equipamento que o pacote já tem noutro ponto não
entra de novo (a coordenada das duas difere em centenas de metros, ou a da planilha está errada: dos 52 que entraram até
27/12/2026, 32 já estavam no pacote no mesmo km, 13 deles a mais de 2 km dali), e o radar da ANTT que a planilha põe a mais de
MOVED_M dali sai, se os vizinhos de km confirmam o ponto dela e nenhum confirma o da ANTT (`_moved`: seis em 28/12/2026, cinco
deles com a coordenada de outro radar da lista, a até 213 m). Registro longe da BR dele é ignorado (road_check.py).
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, replace
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from datakit.common import Camera
from datakit.common.direction import direction_on, parse_increasing
from datakit.common.geo import haversine_m
from datakit.common.model import plate_kmh, source_parts
from datakit.common.spatial import Grid
from datakit.road_check import Places
from datakit.sources._http import get_json, get_text, in_br

PAGE = "https://www.gov.br/prf/pt-br/assuntos/fiscalizacao-de-velocidade/radares-fixos"
SOURCE = "PRF"
# Mesmo equipamento: a coordenada da planilha cai a algumas dezenas de metros da da ANTT (medido em GO: até 150 m).
MATCH_M = 150.0
SNAP_M = 200.0
SAME_KM = 0.05        # mesma BR e km a até isto: o mesmo equipamento da lista da ANTT
MOVED_M = 2_000.0     # as duas listas põem o equipamento a mais que isto uma da outra: uma delas está errada
OTHER_M = 10_000.0    # e a mais que isto, com o km confirmado nos dois lugares, são dois: a BR tem um contorno com km próprio

_TABLE = re.compile(r'<iframe\b[^>]*title="[^"]*TABELA[^"]*"[^>]*src="([^"]+)"', re.I)
_SCRIPT = re.compile(r"https://script\.google\.com/macros/s/[\w-]+/exec")
_STATES: Dict[str, str] = {"ATIVO": "ACTIVE", "INOPERANTE": "INOPERATIVE", "E/L OU CERTIFICADO VENCIDOS": "EXPIRED"}


@dataclass(frozen=True)
class Record:
    """Um equipamento da planilha: situação (ACTIVE, INOPERATIVE, EXPIRED), lugar, sentido do km (None: os dois ou não
    dito) e o limite de leves."""
    state: str
    uf: str
    br: int
    km: float
    increasing: Optional[bool]
    lat: float
    lng: float
    light_kmh: Optional[int]

    @property
    def road_km(self) -> Tuple[Tuple[str, int], float]:
        """(("BR", 153), 70.8), como em Camera."""
        return ("BR", self.br), self.km


def table_url(page: str) -> str:
    """O endereço da tabela, do iframe "TABELA DE RADARES FIXOS" da página."""
    m = _TABLE.search(page)
    if not m:
        raise ValueError("a página 'Radares fixos' da PRF não tem a tabela")
    return html.unescape(m.group(1))


def script_url(table: str) -> str:
    """O endereço do Apps Script que a tabela lê."""
    m = _SCRIPT.search(table)
    if not m:
        raise ValueError("a tabela de radares fixos não aponta um Apps Script")
    return m.group(0)


def _number(value) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse(data: dict) -> List[Record]:
    """Os equipamentos com situação conhecida e coordenada no Brasil; o resto fica de fora."""
    out: List[Record] = []
    for r in data.get("records", []):
        state = _STATES.get(str(r.get("ESTADO") or "").strip().upper())
        lat, lng, km = _number(r.get("LATITUDE")), _number(r.get("LONGITUDE")), _number(r.get("LOCAL"))
        br = _number(r.get("BR"))
        if state is None or lat is None or lng is None or km is None or br is None or not in_br(lat, lng):
            continue
        light = _number(r.get("VELOCIDADE LEVE"))
        out.append(Record(state, str(r.get("UF") or "").strip().upper(), int(br), km,
                          parse_increasing(str(r.get("SENTIDO") or "")), lat, lng, int(light) if light else None))
    return out


def load() -> List[Record]:
    """Os equipamentos da planilha, pela página da PRF, a tabela e o Apps Script."""
    return parse(get_json(script_url(get_text(table_url(get_text(PAGE))))))


def _direction(routes, r: Record) -> Optional[int]:
    if routes is None or r.increasing is None:
        return None
    hit = routes.nearest(r.br, r.uf, (r.lat, r.lng), SNAP_M)
    return None if hit is None else direction_on(hit[0], hit[1], r.increasing)


def _same_km(records: Iterable[Record], c: Camera) -> List[Record]:
    if c.road_km is None:
        return []
    road, km = c.road_km
    return [r for r in records if r.road_km[0] == road and abs(r.km - km) <= SAME_KM]


def _apart(c: Camera, r: Record) -> float:
    return haversine_m((c.lat, c.lng), (r.lat, r.lng))


def _moved(c: Camera, records: Sequence[Record], places: Places) -> Optional[Record]:
    """O registro que mostra o radar noutro lugar: a mesma BR e km a mais de MOVED_M dali, num ponto que um vizinho de km
    confirma, quando nenhum confirma o do radar. None se algum registro do mesmo km fica perto dele: as listas concordam."""
    same = _same_km(records, c)
    if places.km.confirmed(c) is not False or any(_apart(c, r) <= MOVED_M for r in same):
        return None
    return next((r for r in same if places.km.confirmed(r)), None)


def _another(c: Camera, r: Record, places: Optional[Places]) -> bool:
    """O mesmo km da mesma BR em dois lugares: o Contorno de Florianópolis é BR-101 e tem um km 40,9, como Joinville."""
    return places is not None and _apart(c, r) > OTHER_M and places.km.confirmed(r) is True


def apply(cams: Sequence[Camera], records: Sequence[Record], routes, places: Optional[Places] = None
          ) -> Tuple[List[Camera], dict]:
    """(radares com a situação da planilha e os ativos que faltavam, contagens); `routes` é SnvRoutes ou None. `places`
    confere as posições pela rodovia e pelo km (road_check.py); sem ele, valem como vieram."""
    total = len(records)
    if places is not None:
        records = [r for r in records if not places.wrong(r)]
        kept = []
        for c in cams:
            moved = _moved(c, records, places) if c.source == "ANTT" else None   # "ANTT+OSM": o OSM viu um radar ali
            if moved is None:
                kept.append(c)
            else:
                print(f"[build] {moved.uf}: radar da ANTT em {c.lat:.6f},{c.lng:.6f} (BR-{moved.br:03d} km {moved.km:g}): a PRF "
                      f"o põe em {moved.lat:.6f},{moved.lng:.6f}, e os vizinhos de km concordam com ela; descartado")
        cams = kept
    active = Grid(MATCH_M, ((r.lat, r.lng, r) for r in records if r.state == "ACTIVE"))
    down = Grid(MATCH_M, ((r.lat, r.lng, r) for r in records if r.state != "ACTIVE"))
    out: List[Camera] = []
    retired = 0
    for c in cams:
        if c.active and any(down.within(c.lat, c.lng)) and not any(active.within(c.lat, c.lng)):
            c = replace(c, active=False)
            retired += 1
        out.append(c)
    # o que já está no pacote; entre os novos, os dois sentidos de um lugar são dois radares, a linha repetida é uma
    known = Grid(MATCH_M, ((c.lat, c.lng, c) for c in out))
    # os que a ANTT já pôs no pacote, pela BR e pelo km
    listed = {id(r) for c in out if c.active and "ANTT" in source_parts(c.source)
              for r in _same_km(records, c) if not _another(c, r, places)}
    added = []
    seen = set()
    for r in records:
        key = (round(r.lat, 5), round(r.lng, 5), r.increasing)
        if r.state == "ACTIVE" and key not in seen and id(r) not in listed and not any(known.within(r.lat, r.lng)):
            seen.add(key)
            added.append(Camera(r.lat, r.lng, limit_kmh=plate_kmh(r.light_kmh), source=SOURCE,
                                direction_deg=_direction(routes, r)))
    return out + added, {"records": total, "retired": retired, "added": len(added)}
