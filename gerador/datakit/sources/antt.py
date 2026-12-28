"""ANTT — dataset "Radar" (concessões federais).

CSV com latitude/longitude prontos, delimitado por ';', encoding latin-1. Só os 'Ativo'.
'velocidade_leve' vira o limite (é o do veículo leve, serve pra moto); 'velocidade_pesado' vai junto, para comparar com o
medidor do Inmetro (inmetro_status.py). source="ANTT".
'rodovia' e 'km_m' vão em road_km: por eles a montagem confere a coordenada (road_check.py), acha o mesmo radar na
planilha da PRF (prf_concessions.py) e dá ao radar sem limite o do medidor do Inmetro (inmetro_status.py).
'sentido' (Crescente/Decrescente) vira direction_deg pela rota do SNV da BR (ver
common/direction.py); "Crescente/Decrescente" fica vazio e com both_ways: o mesmo ponto pode ter outra linha, de um
sentido só (9 dos 192 radares dos dois sentidos, em 29/09/2026), que não cala o outro lado.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Callable, List, Optional, Tuple

from datakit.context import SourceData, BuildContext
from datakit.common import Camera, CameraKind, Limit, in_bbox
from datakit.common.lrs import SnvRoutes, parse_road
from datakit.common.direction import direction_on, parse_increasing, says_both
from datakit.sources import snv
from datakit.sources._http import ckan_resources, get_bytes, in_br, newest, to_float

SNAP_M = 150.0

CKAN = "https://dados.antt.gov.br/api/3/action/package_show?id=radar"


def load(raw_dir: str, bbox: Optional[Tuple[float, float, float, float]] = None,
         routes: Optional[Callable[[], Optional[SnvRoutes]]] = None) -> Tuple[List[Camera], List[Limit]]:
    """`routes`: devolve as rotas do SNV (para o sentido); sem ele, carrega do raw_dir."""
    res = newest(ckan_resources(CKAN), "CSV", "dados dos radares")
    text = get_bytes(res["url"]).decode("latin-1")
    reader = csv.reader(io.StringIO(text), delimiter=";")
    header = [h.strip().lower() for h in next(reader)]
    idx = {name: header.index(name) for name in
           ("latitude", "longitude", "situacao", "velocidade_leve", "velocidade_pesado", "rodovia", "uf", "sentido", "km_m")
           if name in header}
    if not {"latitude", "longitude", "situacao"} <= idx.keys():
        raise RuntimeError(f"colunas ANTT inesperadas: {header}")

    get_routes = routes or (lambda: snv.load_routes(raw_dir))
    snv_routes = get_routes() if "sentido" in idx else None
    out: List[Camera] = []
    for row in reader:
        if len(row) <= max(idx.values()):
            continue
        if row[idx["situacao"]].strip().lower() != "ativo":
            continue
        lat, lng = to_float(row[idx["latitude"]]), to_float(row[idx["longitude"]])
        if lat is None or lng is None or not in_br(lat, lng) or not in_bbox(bbox, lat, lng):
            continue
        light, heavy = _kmh(row, idx, "velocidade_leve"), _kmh(row, idx, "velocidade_pesado")
        direction = None
        if snv_routes is not None:
            direction = _direction(snv_routes, row, idx, lat, lng)
        out.append(Camera(round(lat, 6), round(lng, 6), CameraKind.FIXED, light, "ANTT", True, direction_deg=direction,
                          road_km=_road_km(row, idx), heavy_kmh=heavy if light is not None else None,
                          both_ways="sentido" in idx and says_both(row[idx["sentido"]])))
    return out, []


def _kmh(row, idx, column: str) -> Optional[int]:
    digits = re.sub(r"\D", "", row[idx[column]]) if column in idx else ""
    return int(digits) if digits else None


def _road_km(row, idx) -> Optional[Tuple[Tuple[str, int], float]]:
    """(("BR", 101), 55.389). O acesso ("Acesso BR-277"), o contorno e a rodovia só com o número ("151", a PR-151) têm km
    próprio, que não é o de uma BR: None."""
    if "rodovia" not in idx or "km_m" not in idx or not row[idx["rodovia"]].strip().upper().startswith("BR"):
        return None
    road, km = parse_road(row[idx["rodovia"]]), to_float(row[idx["km_m"]])
    return (road, km) if road is not None and km is not None else None


def _direction(routes, row, idx, lat: float, lng: float) -> Optional[int]:
    increasing = parse_increasing(row[idx["sentido"]])
    m = re.search(r"(\d{2,3})", row[idx["rodovia"]]) if "rodovia" in idx else None
    if increasing is None or m is None or "uf" not in idx:
        return None
    hit = routes.nearest(int(m.group(1)), row[idx["uf"]].strip(), (lat, lng), SNAP_M)
    if hit is None:
        return None
    line, km, _ = hit
    return direction_on(line, km, increasing)


def fetch(ctx: BuildContext) -> SourceData:
    """Contrato das fontes (datakit/context.py); as rotas do SNV vêm do contexto (uma carga só)."""
    return SourceData(*load(ctx.raw_dir, routes=ctx.snv_routes))
