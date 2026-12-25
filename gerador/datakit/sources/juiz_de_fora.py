"""JUIZ-DE-FORA — radares de Juiz de Fora/MG: o cadastro da Prefeitura, confirmado pelo Inmetro.

A Secretaria de Mobilidade Urbana publica os radares no servidor de mapas da cidade (ArcGIS REST, sem token, camada
`mob_radares`). Campos usados: `ponto` (o código, "08", e "08b" no outro sentido), `tipo`, `velocidade_max_permitida`
("60 km/h" ou "N/A"), `endereco_logradouro` ("Avenida Brasil (Margem Direita)"), `endereco_numero` ("3357", "235-236",
"Interseção com Rua Halfeld", "S/N (Atrás do Museu)"), `endereco_sentido` ("Centro - Bairro") e a geometria (as colunas
`latitude` e `longitude` são texto em graus, minutos e segundos).

O cadastro não acompanha a rede: é o retrato de 2022 (a mesma lista que a Prefeitura divulgou em 29/04/2022). De lá para
cá pontos foram desligados e mudados de lugar, e o limite de alguns baixou de 60 para 50 km/h; em 13/08/2026 a Prefeitura
contava 41 radares funcionando, 6 em mudança e 13 locais parados. Por isso só entra o radar do cadastro que tem, no mesmo
endereço E no mesmo sentido, um medidor do Inmetro com a aferição em dia (sources/inmetro.py). O que não tem fica de fora,
e não como inativo: inativo, ele apagaria o radar do OSM a até 30 m, e em três pontos há um. Radar em conserto ou com a
aferição vencida volta sozinho quando o Inmetro o aprova.

O limite é o do cadastro quando o medidor o confirma; quando os dois discordam, o do medidor, que é o de hoje. E o
medidor que confirma fica no ponto do cadastro (`SourceData.meter_spots`), sem ser procurado pelo endereço: o cadastro
de endereços do IBGE põe o da Rua Coronel Vidal, 580, a 1,5 km dali, e o da Av. Deusdedith Salgado, 4895, a 680 m.

Os cinco pontos de faixa exclusiva e o de restrição de caminhões também ficam de fora: não medem velocidade, então o
Inmetro não os confirma, e na mesma data a Prefeitura dizia ter só dois tipos em operação, os de velocidade e os mistos.
O sentido é só nominal ("Centro - Bairro"): serve para casar com o medidor e não vira rumo, como em Mogi das Cruzes.

Medido em 25/12/2026, com o Inmetro de 08/11/2026: 75 registros, 69 de velocidade, 32 confirmados.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple

from datakit import inmetro_places
from datakit.common import Camera, CameraKind, in_bbox
from datakit.context import BuildContext, SourceData
from datakit.inmetro_places import Place
from datakit.sources._arcgis import query_all
from datakit.sources.inmetro import Meter, MeterSpots

CODE = "JUIZ-DE-FORA"
OPTIONAL = True                        # nunca lida ainda: falha vira aviso (datakit/context.py)
LAYER = "https://sisurb.pjf.mg.gov.br/server/rest/services/mob_radares/MapServer/0/query"
CITY = "JUIZ DE FORA"                  # como o Inmetro escreve o município
AREA = (-22.05, -43.75, -21.45, -43.10)   # o município, com folga

_CROSSING = re.compile(r"\s*INTERSE[CÇ][AÃ]O COM\s+", re.I)
_PARENS = re.compile(r"\([^)]*\)")
_BANKS = ("MD", "ME")   # a margem da Av. Brasil não distingue ruas: o cadastro e o Inmetro a trocam


@dataclass(frozen=True)
class Listed:
    """Um radar do cadastro da Prefeitura."""
    ref: str
    lat: float
    lng: float
    place: Place
    way: str                    # "BAIRRO/CENTRO" | "CENTRO/BAIRRO"
    limit_kmh: Optional[int]


def parse(features: Iterable[dict], bbox=None) -> List[Listed]:
    """Os radares de velocidade do cadastro (só velocidade ou velocidade e avanço de sinal) com endereço e sentido
    legíveis."""
    out: List[Listed] = []
    for f in features:
        a, g = f.get("attributes") or {}, f.get("geometry") or {}
        if not str(a.get("tipo") or "").startswith("Velocidade") or g.get("x") is None or g.get("y") is None:
            continue
        lat, lng = round(g["y"], 6), round(g["x"], 6)
        street = _PARENS.sub(" ", str(a.get("endereco_logradouro") or "")).strip()
        spot = str(a.get("endereco_numero") or "")
        crossing = _CROSSING.match(spot)
        place = inmetro_places.place(f"{street} X {spot[crossing.end():]}" if crossing else f"{street}, {spot}")
        way = inmetro_places.way(str(a.get("endereco_sentido") or ""))
        ref = str(a.get("ponto") or "").strip()
        if not ref or place is None or way is None or not in_bbox(AREA, lat, lng) or not in_bbox(bbox, lat, lng):
            continue
        v = re.match(r"(\d+)\s*km", str(a.get("velocidade_max_permitida") or ""), re.I)
        limit = int(v.group(1)) if v and 20 <= int(v.group(1)) <= 130 else None
        out.append(Listed(ref, lat, lng, place, way, limit))
    return out


def confirm(listed: Iterable[Listed], meters: Iterable[Meter]) -> Tuple[List[Camera], MeterSpots]:
    """(radares, onde ficam os medidores que os confirmam). Entram os do cadastro com um medidor de aferição em dia no mesmo
    endereço e no mesmo sentido, com o limite que ele confirma: o do cadastro, se for a velocidade de alguma faixa dali;
    senão o do medidor, se for um só. Velocidades diferentes e nenhuma igual à do cadastro: sem limite."""
    lanes = inmetro_places.lanes(list(meters), CITY)
    out: List[Camera] = []
    spots: MeterSpots = {}
    for c in listed:
        seen = [(m, speed) for m, place, way, speed in lanes if way == c.way and inmetro_places.same_place(c.place, place, _BANKS)]
        if not seen:
            continue
        speeds = {v for _, v in seen if v is not None}
        limit = c.limit_kmh
        if speeds and limit not in speeds:
            limit = speeds.pop() if len(speeds) == 1 else None
        streets = (c.place.street, c.place.crossing) if c.place.crossing else (c.place.street,)
        out.append(Camera(c.lat, c.lng, CameraKind.FIXED, limit, CODE, True, source_ref=(CODE, c.ref), streets=streets))
        for place in dict.fromkeys(m.place for m, _ in seen):
            spots.setdefault(place, []).append((c.lat, c.lng))
    return out, spots


def load(meters: Iterable[Meter], bbox: Optional[Tuple[float, float, float, float]] = None
         ) -> Tuple[List[Camera], MeterSpots]:
    listed = parse(query_all(LAYER, {"where": "1=1", "outFields": "*", "outSR": "4326"}, order_by="OBJECTID"), bbox)
    if not listed:
        raise RuntimeError(f"{CODE}: nenhum radar lido de {LAYER} (formato mudou?)")
    cams, spots = confirm(listed, meters)
    print(f"[build] {CODE}: {len(listed)} radares no cadastro, {len(cams)} com medidor do Inmetro em dia no mesmo "
          "endereço e sentido")
    if not cams:
        raise RuntimeError(f"{CODE}: nenhum dos {len(listed)} radares do cadastro tem medidor em dia no Inmetro")
    return cams, spots


def fetch(ctx: BuildContext) -> SourceData:
    """Contrato das fontes (datakit/context.py)."""
    cams, spots = load(ctx.meters())
    return SourceData(cams, meter_spots=spots)
