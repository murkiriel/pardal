"""DER-SP — rodovia estadual de São Paulo. Duas listas de radares:
  * Artesp "Recursos Operacionais" (concessões)                      -> _artesp
  * DER-SP radares.xlsx (Edital 145/2023 e parte das concessões)     -> _der_sp_own
source="DER-SP" nas duas. `active` vem do status/cancelamento; o ponto que a Artesp dá como inativo volta a
ativo se o DER tem ali um radar em operação (a lista da Artesp é mais velha que a do DER).
Sentido: a Artesp dá o sentido nominal da rodovia (Norte/Sul/Leste/Oeste) e o DER-SP as faixas
por sentido ("N-1, S-1" = os dois; "O-1" = só oeste). Viram heading_hint, que o build converte
em direction_deg com a geometria do OSM (common/direction.py).

Nenhuma das duas dá o limite. Ele vem da terceira base: o radares.xml da página oficial "Localização de
radares" (`PesquisaRadar.aspx`), com a velocidade regulamentada de cada equipamento ("090/080 Km/h" =
veículo leve/pesado; carro e moto são leves, e é esse o limite do radar). Um limite errado é pior que
nenhum, então o radar só ganha o do equipamento de mesma rodovia, com o km a até SAME_KM e a posição a até
SAME_M, e que ainda tenha o mesmo código (planilha do DER) ou o mesmo sentido (a Artesp não traz o código).
Dois limites possíveis: fica sem. Conferido em 2026-12-24 com os estudos técnicos do próprio DER, o número de
série no Inmetro e as notas da Sala de Imprensa (FONTES.md).

As duas listas dão rodovia e km ("SP330" + "km 060+550" na Artesp, "SP 008" + 96.86 no DER), o mesmo
cadastro do Inmetro: vão em road_km, e por ele inmetro_status.py dá ao radar que ficou sem limite a
velocidade nominal do medidor válido, e tira o limite do que o medidor desmente (a situação continua a da
fonte).
"""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

import openpyxl

from datakit.context import SourceData, BuildContext
from datakit.common import Camera, CameraKind, Limit, haversine_m, in_bbox
from datakit.common.direction import hint_from_text
from datakit.common.lrs import parse_km, parse_road
from datakit.sources._http import get_bytes, in_br, to_float

ARTESP_XLSX = ("https://dadosabertos.artesp.sp.gov.br/dataset/491d79c5-ee09-4fe8-a3ce-1b425fe60bbe/"
               "resource/8b3212ff-1647-42ad-8a45-39e9934c92e1/download/recursos.xlsx")
DER_SP_OWN_XLSX = ("https://dersp.der.sp.gov.br/WebSite/Arquivos/DadosAbertos/AtivosRodoviarios/"
                   "Radar/radares.xlsx")
DER_SP_LISTING_XML = "https://dersp.der.sp.gov.br/Upload/XML/radares.xml"

# Mesmo ponto nas duas bases (ver o topo do módulo). Medido em 2026-12-24 nos 1.152 radares da planilha com o
# código, a rodovia e o km do radares.xml: 1.076 a até 60 m, 32 entre 60 e 300 m (praças de pedágio, coordenada
# arredondada) e 44 mais longe, quase todos com a coordenada errada numa das duas bases: esses ficam sem.
SAME_KM = 0.15
SAME_M = 300.0
# Menos radares fixos com velocidade que esta parte da lista = o formato mudou (em 2026-12-24, 1.669 de 1.670).
MIN_WITH_SPEED = 0.8
# Tipos que não são o radar de um ponto: os que mudam de lugar ("Portátil", "Portátil/Estático", "Estático") e o
# "Equipamento Não metrológico", que não mede velocidade (evasão de pedágio, avanço de sinal).
_NOT_A_RADAR = ("Port", "Est", "Equipamento N")

_ARTESP_RADAR = re.compile(r"medidor de velocidade|radar fixo|lombada eletr", re.I)
_ARTESP_DEAD = {"Inativo", "Desativado"}
# "Ponto Inativo de Operação de Radar Fixo": lugar que já teve radar. Vem com a situação "Sem Telemetria", a mesma
# de radar que funciona, e saía como radar ativo: 169 linhas em 2026-12-24, só 5 com radar em operação no
# radares.xml (entre os de situação "Ativo", 404 de 416 têm).
_ARTESP_INACTIVE = re.compile(r"\binativ", re.I)


@dataclass(frozen=True)
class Listed:
    """Radar fixo do radares.xml, com o que serve para achar o limite de um radar das outras listas."""
    code: str                             # "CEV250003", "17549"; vazio = sem código
    road: str                             # "SP255", "SPA009010" (road_name)
    km: Optional[float]
    pos: Optional[Tuple[float, float]]
    hint: Optional[str]                   # "N", "S", "L", "O"; None = os dois sentidos
    limit_kmh: Optional[int]              # do veículo leve
    heavy_kmh: Optional[int] = None       # do veículo pesado (com o do leve, ou nenhum dos dois)
    working: bool = True                  # "Apto" na página do DER


class Listing:
    """Os radares fixos do radares.xml, por rodovia."""

    def __init__(self, items: Iterable[Listed] = ()):
        self._by_road: Dict[str, List[Listed]] = defaultdict(list)
        for x in items:
            self._by_road[x.road].append(x)

    def at(self, code: str, road: str, km: Optional[float], pos: Tuple[float, float],
           hint: Optional[str]) -> List[Listed]:
        """Os equipamentos do ponto de um radar que trazem o limite: o de mesmo código, se está em operação; senão
        os do mesmo sentido em operação (o DER trocou o equipamento, às vezes com outro limite, e guarda o que
        saiu); sem nenhum em operação, os que já estiveram ali."""
        if km is None:
            return []
        here = [x for x in self._by_road.get(road, [])
                if x.limit_kmh is not None and x.km is not None and abs(x.km - km) <= SAME_KM + 1e-9
                and x.pos is not None and haversine_m(pos, x.pos) <= SAME_M]
        own = [x for x in here if code and x.code == code]
        side = [x for x in here if x.hint is None or hint is None or x.hint == hint]
        for group in ([x for x in own if x.working], [x for x in side if x.working], own, side):
            if group:
                return group
        return []


def only_limit(items: Iterable[Listed]) -> Tuple[Optional[int], Optional[int]]:
    """(limite do leve, do pesado) dos equipamentos do ponto, se o do leve for um só; senão (None, None)."""
    pairs = {(x.limit_kmh, x.heavy_kmh) for x in items if x.limit_kmh is not None and x.heavy_kmh is not None}
    return min(pairs) if len({light for light, _ in pairs}) == 1 else (None, None)


def equipment_code(value) -> str:
    """O código do equipamento, igual nas duas bases do DER: '00017549' e 17549 -> '17549'."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper()).lstrip("0")


def road_name(value) -> str:
    """'SP 255' e 'SP255' -> 'SP255'; o acesso 'SPA 009/010' -> 'SPA009010'."""
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def regulated_speed(text: Optional[str]) -> Tuple[Optional[int], Optional[int]]:
    """'090/080 Km/h' (leve/pesado) -> (90, 80). Vazio, '000/000' e número que não é de placa ('100/800') ->
    (None, None)."""
    m = re.match(r"\s*(\d{1,3})\s*/\s*(\d{1,3})\b", text or "")
    if not m:
        return None, None
    light, heavy = int(m.group(1)), int(m.group(2))
    ok = all(20 <= v <= 120 and v % 10 == 0 for v in (light, heavy)) and heavy <= light
    return (light, heavy) if ok else (None, None)


def parse_listing(data: bytes) -> List[Listed]:
    """radares.xml -> radares fixos. Lista sem as velocidades = erro: a fonte inteira fica na cópia anterior, em
    vez de perder os limites em silêncio."""
    out: List[Listed] = []
    for node in ET.fromstring(data).iter("radares"):
        r = {child.tag: (child.text or "").strip() for child in node}
        if not r.get("TipoRadar") or r["TipoRadar"].startswith(_NOT_A_RADAR):
            continue
        lat, lng = to_float(r.get("Latitude")), to_float(r.get("Longitude"))
        way = r.get("Orientacao", "")
        light, heavy = regulated_speed(r.get("rad_vel_regul"))
        out.append(Listed(
            code=equipment_code(r.get("tra_numero_der")), road=road_name(r.get("Rodovia")),
            km=to_float(r.get("KmInicial")),
            pos=(lat, lng) if lat is not None and lng is not None and in_br(lat, lng) else None,
            hint=None if " e " in way else hint_from_text(way),
            limit_kmh=light, heavy_kmh=heavy, working=r.get("trc_em_operacao") == "true"))
    if not out or sum(x.limit_kmh is not None for x in out) < MIN_WITH_SPEED * len(out):
        raise ValueError(f"radares.xml: {len(out)} radares fixos, {sum(x.limit_kmh is not None for x in out)} com "
                         f"velocidade (formato mudou?)")
    return out


def _artesp(bbox, listing: Listing) -> List[Camera]:
    wb = openpyxl.load_workbook(io.BytesIO(get_bytes(ARTESP_XLSX)), read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    h = [str(c).strip() if c is not None else "" for c in next(rows)]
    di, si = h.index("Desc_Componente"), h.index("Cod_Status")
    la, lo = h.index("Latitude"), h.index("Longitude")
    dir_col = h.index("Sentido") if "Sentido" in h else None
    ri = h.index("Rodovia") if "Rodovia" in h else None
    ki = h.index("Localizacao") if "Localizacao" in h else None
    out: List[Camera] = []
    for row in rows:
        if not _ARTESP_RADAR.search(str(row[di] or "")):
            continue
        lat, lng = to_float(row[la]), to_float(row[lo])
        if lat is None or lng is None or not in_br(lat, lng) or not in_bbox(bbox, lat, lng):
            continue
        hint = hint_from_text(row[dir_col]) if dir_col is not None else None
        rk: Optional[Tuple[Tuple[str, int], float]] = None
        there: List[Listed] = []
        if ri is not None and ki is not None:
            rk = road_km(row[ri], row[ki])
            there = listing.at("", road_name(row[ri]), km_value(row[ki]), (lat, lng), hint)
        gone = str(row[si] or "").strip() in _ARTESP_DEAD or _ARTESP_INACTIVE.search(str(row[di]))
        active = not gone or any(x.working for x in there)
        light, heavy = only_limit(there)
        out.append(Camera(round(lat, 6), round(lng, 6), CameraKind.FIXED, light, "DER-SP", active,
                          heading_hint=hint, road_km=rk, heavy_kmh=heavy))
    return out


def km_value(km) -> Optional[float]:
    """'km 060+550' -> 60.55; 96.86 -> 96.86; ilegível -> None."""
    if isinstance(km, (int, float)):
        return float(km)
    text = str(km or "")
    return parse_km(text) if re.search(r"km", text, re.I) else to_float(text)


def road_km(rodovia, km) -> Optional[Tuple[Tuple[str, int], float]]:
    """('SP330', 'km 060+550') -> (('SP', 330), 60.55); ('SP 008', 96.86) -> (('SP', 8), 96.86).
    Acesso ('SPA 009/010') ou km ilegível -> None."""
    road, k = parse_road(str(rodovia or "")), km_value(km)
    return (road, k) if road is not None and k is not None else None


def lanes_hint(faixas: Optional[str]) -> Optional[str]:
    """'O-1' / 'O-1, O-2' -> 'O'; 'N-1, S-1' (os dois sentidos) ou vazio -> None."""
    letters = set(re.findall(r"\b([NSLO])-\d", str(faixas or "")))
    return letters.pop() if len(letters) == 1 else None


def _der_sp_own(bbox, listing: Listing) -> List[Camera]:
    wb = openpyxl.load_workbook(io.BytesIO(get_bytes(DER_SP_OWN_XLSX)), read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    h = [str(c).strip() if c is not None else "" for c in next(rows)]
    ci, cx = h.index("Coordenadas"), h.index("Cancelamento")
    fx = h.index("Faixas") if "Faixas" in h else None
    ri = h.index("Rodovia") if "Rodovia" in h else None
    ki = h.index("Km") if "Km" in h else None
    co = h.index("Código") if "Código" in h else None
    out: List[Camera] = []
    for row in rows:
        cell = str(row[ci] or "")
        if "," not in cell:
            continue
        a, _, b = cell.partition(",")
        lat, lng = to_float(a), to_float(b)
        if lat is None or lng is None or not in_br(lat, lng) or not in_bbox(bbox, lat, lng):
            continue
        active = row[cx] in (None, "")
        hint = lanes_hint(row[fx]) if fx is not None else None
        rk: Optional[Tuple[Tuple[str, int], float]] = None
        there: List[Listed] = []
        if ri is not None and ki is not None:
            rk = road_km(row[ri], row[ki])
            code = equipment_code(row[co]) if co is not None else ""
            there = listing.at(code, road_name(row[ri]), km_value(row[ki]), (lat, lng), hint)
        light, heavy = only_limit(there)
        out.append(Camera(round(lat, 6), round(lng, 6), CameraKind.FIXED, light, "DER-SP", active,
                          heading_hint=hint, road_km=rk, heavy_kmh=heavy))
    return out


def load(raw_dir: str, bbox: Optional[Tuple[float, float, float, float]] = None
         ) -> Tuple[List[Camera], List[Limit]]:
    from datakit import failures

    cams: List[Camera] = []
    listing = Listing()
    try:
        listing = Listing(parse_listing(get_bytes(DER_SP_LISTING_XML)))
    except Exception as e:  # noqa: BLE001 — sem os limites, os radares seguem
        failures.record("DER-SP (radares.xml, limites)", e)
    for fn in (_artesp, _der_sp_own):
        try:
            cams += fn(bbox, listing)
        except Exception as e:  # noqa: BLE001 — uma base fora não derruba a outra
            failures.record(f"DER-SP ({fn.__name__})", e)
    limits = sum(c.limit_kmh is not None for c in cams)
    print(f"[build] DER-SP: {len(cams)} radares, {limits} com o limite do radares.xml")
    return cams, []


def fetch(ctx: BuildContext) -> SourceData:
    """Contrato das fontes (datakit/context.py)."""
    return SourceData(*load(ctx.raw_dir))
