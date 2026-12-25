"""SANTO-ANDRE — fiscalização eletrônica de Santo André/SP: a lista da Semob em PDF, com o Inmetro.

A Prefeitura publica no Observatório da Mobilidade a lista dos equipamentos instalados: um PDF com texto, ligado da página
"Fiscalização Eletrônica de Trânsito" (o nome leva o mês da edição no caminho, por isso é procurado na página). Uma linha
por equipamento e sentido: número, local, latitude, longitude, faixas, km/h, registro e série do Inmetro e o código do local
no órgão de trânsito (quase todos terminam em 7057, o do município). As linhas vêm em seções, e a seção diz o que o equipamento faz:

| Seção | radares.csv | cameras_fiscalizacao.csv |
|---|---|---|
| velocidade (radar fixo e lombada eletrônica) | FIXED | |
| avanço de semáforo, parada sobre a faixa e velocidade | FIXED | STOP_ON_CROSSWALK |
| avanço de semáforo e parada sobre a faixa | RED_LIGHT | STOP_ON_CROSSWALK |
| restrição de caminhões (não metrológico) | | TRUCK_RESTRICTION |

Depois delas o PDF traz os pontos de coleta de imagens (muralha) e as câmeras de videomonitoramento, que não entram. Duas
linhas na mesma coordenada (os dois sentidos) viram um radar. O sentido é só nominal ("B/C", "SENT. SCS/S.A") e não vira
rumo. O radar de velocidade passa pelo Inmetro, pela série do equipamento (inmetro_serials.py): sem medidor em dia, fica de
fora; o limite que o medidor em dia nega sai vazio.

As coordenadas são digitadas à mão: falta o "-" ou o ponto em várias ("-23692717", "46.507112"), o que se refaz, porque a
cidade toda é sul e oeste; e há algarismo trocado, que só a rua pega (street_check.py): 4 linhas na edição de setembro de
2026, de 237 m a 2,9 km fora.

Medido em 25/12/2026, com a edição de setembro de 2026 e o Inmetro de 08/11/2026: 79 linhas, 67 pontos de velocidade ou avanço
de sinal (42 de velocidade, todos com medidor; 10 deles só com aferição vencida desde 2023 ou 2024).
"""
from __future__ import annotations

import functools
import html
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin

from datakit import inmetro_serials
from datakit.common import Camera, CameraKind, EnforcementCamera, in_bbox
from datakit.common.address import cited_streets
from datakit.context import BuildContext, SourceData
from datakit.sources._http import get_bytes, get_text
from datakit.sources._pdf import pdf_layout_text
from datakit.sources.der_go import parse_coordinate
from datakit.sources.inmetro import Meter, MeterSpots

CODE = "SANTO-ANDRE"
SOURCE_CAMERAS = "SANTO-ANDRE:CAM"
OPTIONAL = True                        # nunca lida ainda: falha vira aviso (datakit/context.py)
PAGE = "https://portais.santoandre.sp.gov.br/observatoriomob/fiscalizacao-eletronica-de-transito-radares/"
CITY = "SANTO ANDRE"                   # como o Inmetro escreve o município
AREA = (-23.85, -46.65, -23.55, -46.25)   # o município (com Paranapiacaba), com folga

_LINK = re.compile(r'href="([^"]+\.pdf)"', re.I)
# número, local (com letras: a linha de continuação tem só números), latitude, longitude e o resto das colunas (faixas,
# km/h, registro, série, código)
_ROW = re.compile(r"^\s*(\d{2})\s+(?=[^-]*[A-Za-z])(\S.*?)\s{2,}(-?\d[\d.,]*)\s+(-?\d[\d.,]*)\s+(\d.*)$")
_MORE = re.compile(r"^\s+\d{2}(\s+\S+){2,4}\s*$")      # outro grupo de faixas da linha de cima, só com as colunas finais
_TOTAL = re.compile(r"Total de locais fiscalizados:\s*(\d+)")
_LOCAL_CODE = re.compile(r"\d{6,8}")


@dataclass(frozen=True)
class Kind:
    camera: Optional[CameraKind]       # no radares.csv
    enforcement: Optional[str]         # no cameras_fiscalizacao.csv
    speed: bool                        # mede velocidade: tem km/h e série conferida no Inmetro


SPEED = Kind(CameraKind.FIXED, None, True)
SPEED_AND_LIGHT = Kind(CameraKind.FIXED, "STOP_ON_CROSSWALK", True)
LIGHT = Kind(CameraKind.RED_LIGHT, "STOP_ON_CROSSWALK", False)
TRUCK = Kind(None, "TRUCK_RESTRICTION", False)


@dataclass(frozen=True)
class Row:
    """Uma linha da lista."""
    number: str
    local: str
    lat: float
    lng: float
    kind: Kind
    limit_kmh: Optional[int]
    serials: Tuple[str, ...]
    code: Optional[str]                # o código do local no órgão de trânsito


def _section(header: str) -> Optional[Kind]:
    h = header.lower()
    if "caminh" in h:
        return TRUCK
    if "semáforo" in h:
        return SPEED_AND_LIGHT if "velocidade" in h else LIGHT
    return SPEED if "velocidade" in h else None


def pdf_link(page: str) -> str:
    """O PDF da lista de equipamentos ligado na página."""
    links = [html.unescape(u) for u in _LINK.findall(page)]
    found = list(dict.fromkeys(u for u in links if "fiscaliza" in u.lower()))
    if len(found) != 1:
        raise RuntimeError(f"{CODE}: esperado um PDF de fiscalização em {PAGE}, achados {len(found)} (página mudou?)")
    return urljoin(PAGE, found[0])


def _columns(rest: List[str], kind: Kind) -> Tuple[Optional[int], Tuple[str, ...], Optional[str]]:
    """(limite, séries, código do local) das colunas depois das coordenadas: faixas, km/h, registro, série e código nas
    seções de velocidade; faixas, série e código nas outras."""
    at = 4 if kind.speed else 2
    code = rest[at] if len(rest) > at and _LOCAL_CODE.fullmatch(rest[at]) else None
    if not kind.speed or len(rest) < 4:
        return None, (), code
    limit = int(rest[1]) if rest[1].isdigit() and 20 <= int(rest[1]) <= 130 else None
    return limit, (rest[3],), code


def parse_rows(text: str) -> List[Row]:
    """As linhas das seções de equipamentos do PDF (texto no desenho da página). Puro, testado."""
    out: List[Row] = []
    kind: Optional[Kind] = None
    total = 0
    for line in text.splitlines():
        if "PCLI" in line:                                 # daqui em diante não é fiscalização eletrônica
            break
        if "Equipamento Fixo" in line:
            kind = _section(line)
            continue
        stated = _TOTAL.search(line)
        if stated:
            total = int(stated.group(1))
            continue
        if kind is None:
            continue
        m = _ROW.match(line)
        if m is None:
            if out and _MORE.match(line):
                _, serials, _ = _columns(line.split(), out[-1].kind)
                last = out[-1]
                out[-1] = Row(last.number, last.local, last.lat, last.lng, last.kind, last.limit_kmh,
                              last.serials + serials, last.code)
            continue
        number, local, raw_lat, raw_lng, rest = m.groups()
        lat, lng = parse_coordinate(raw_lat), parse_coordinate(raw_lng)
        if lat is None or lng is None:
            continue
        lat, lng = round(-abs(lat), 6), round(-abs(lng), 6)    # a cidade toda é sul e oeste
        limit, serials, code = _columns(rest.split(), kind)
        out.append(Row(number, " ".join(local.split()), lat, lng, kind, limit, serials, code))
    if len({r.number for r in out}) < total or not out:
        raise RuntimeError(f"{CODE}: {len(out)} linhas lidas de {total} que a lista declara (formato mudou?)")
    return out


def radars(rows: Iterable[Row], bbox=None) -> List[Tuple[Camera, Tuple[str, ...]]]:
    """(radar, séries dos medidores dele), um por coordenada: velocidade vale sobre avanço de sinal; dois limites
    diferentes no mesmo ponto, sem limite."""
    spots: Dict[Tuple[float, float], List[Row]] = {}
    for r in rows:
        if r.kind.camera is not None and in_bbox(AREA, r.lat, r.lng) and in_bbox(bbox, r.lat, r.lng):
            spots.setdefault((r.lat, r.lng), []).append(r)
    out = []
    for (lat, lng), there in spots.items():
        speed = [r for r in there if r.kind.speed]
        main = (speed or there)[0]
        limits = {r.limit_kmh for r in speed if r.limit_kmh is not None}
        camera = Camera(lat, lng, main.kind.camera or CameraKind.FIXED, limits.pop() if len(limits) == 1 else None,
                        CODE, True, source_ref=(CODE, main.code) if main.code else None,
                        streets=cited_streets(main.local))
        out.append((camera, tuple(dict.fromkeys(s for r in speed for s in r.serials))))
    return out


def enforcement(rows: Iterable[Row]) -> List[EnforcementCamera]:
    """Os locais que fiscalizam outra infração além de velocidade e avanço de sinal, um por tipo e coordenada."""
    out: Dict[Tuple[float, float, str], EnforcementCamera] = {}
    for r in rows:
        k = r.kind.enforcement
        if k is None or not in_bbox(AREA, r.lat, r.lng):
            continue
        ref = (SOURCE_CAMERAS, r.code) if r.code else None
        out.setdefault((r.lat, r.lng, k), EnforcementCamera(r.lat, r.lng, k, SOURCE_CAMERAS, source_ref=ref,
                                                            streets=cited_streets(r.local)))
    return list(out.values())


@functools.lru_cache(maxsize=1)
def _rows() -> Tuple[Row, ...]:
    """A lista lida uma vez por execução (os radares e as outras câmeras saem dela). Falha não fica guardada."""
    return tuple(parse_rows(pdf_layout_text(get_bytes(pdf_link(get_text(PAGE))))))


def load_other_cameras() -> List[EnforcementCamera]:
    return enforcement(_rows())


def load(meters: Iterable[Meter], bbox: Optional[Tuple[float, float, float, float]] = None
         ) -> Tuple[List[Camera], MeterSpots]:
    listed = radars(_rows(), bbox)
    cams, spots = inmetro_serials.check(listed, meters, "SP", (CITY,))
    print(f"[build] {CODE}: {len(listed)} radares na lista, {len(cams)} entram "
          f"({len(listed) - len(cams)} sem medidor do Inmetro em dia)")
    return cams, spots


def fetch(ctx: BuildContext) -> SourceData:
    """Contrato das fontes (datakit/context.py)."""
    cams, spots = load(ctx.meters())
    return SourceData(cams, meter_spots=spots)
