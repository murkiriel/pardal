"""Situação dos radares pela aferição do Inmetro (rodovias federais).

Para cada radar FIXED a menos de 60 m de uma BR (SNV Rotas), toma o km dele sobre a rota e
procura medidores fixos do Inmetro na mesma BR/UF com km a até MATCH_KM:
  * algum medidor válido perto            -> ativo (confirmado)
  * só medidores vencidos/reprovados perto e nenhum válido a até GUARD_KM -> inativo
  * nenhum medidor perto                  -> fica como veio da fonte
Radar que traz o km do próprio cadastro (road_km: DNIT, DER-SP) casa por ele, que é o mesmo do
Inmetro: em Itaberaí (BR-070) o SNV erra o km em 1,9 km. Os outros, pelo km do SNV (só BR).
Radar sem limite (o PNCV do DNIT não traz nenhum) confirmado por medidor válido ganha a velocidade
nominal dele: o medidor que confirma é o mesmo equipamento. Vale o do km mais perto; dois no mesmo
km (um por sentido), o menor.
Fonte com situação própria (DER-SP) e km do cadastro, também em rodovia estadual: só o limite que
faltar, do medidor válido a até MATCH_KM; a situação não muda. Em SP (2026-10-05), o limite do medidor
bate com o do OSM em 302 de 320 radares DER-SP+OSM; a diferença é quase sempre OSM 110 e medidor 90/100.
Quando a própria fonte dá o limite, com o do veículo pesado junto (DER-SP, pelo radares.xml, e ANTT), e o medidor
válido do mesmo km não mostra nenhum dos dois, o radar fica SEM limite: os dois cadastros são oficiais, e um
limite errado é pior que nenhum. Em 2026-12-24 eram 6 dos 1.097 radares com as duas informações; pelo estudo
técnico do DER, o radares.xml errava em 4, o medidor em 1 e cada um num sentido em 1 (FONTES.md).
No da ANTT há quem desempate (`Witnesses`): a planilha da PRF, no mesmo km, e o radar do OSM ao lado. Se eles dizem um
dos dois números, e só um, é ele. No DER-SP quem decide é o estudo técnico, à mão (correcoes.csv).
Trechos de concessão federal ficam de fora: ali o km cadastrado é o da concessão, não o do
SNV (ver common/lrs.py). O km do SNV cai a ~230 m da coordenada real na mediana, por isso a
janela larga e a trava de "nenhum válido por perto" antes de desligar um radar.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Dict, Iterable, List, Optional, Set, Tuple

from datakit.common.lrs import SnvRoutes, in_ranges
from datakit.common.model import Camera, CameraKind, plate_kmh, source_parts
from datakit.common.spatial import Grid
from datakit.sources.inmetro import Meter
from datakit.sources.prf_concessions import Record

# Só fontes sem situação própria: ANTT e DER-SP/Artesp já dizem se o radar está ativo.
STATUS_FROM_INMETRO = {"OSM", "DNIT", "DER-GO", "DETRAN-DF"}

ON_ROUTE_M = 60.0
MATCH_KM = 1.0
GUARD_KM = 3.0
# Medidores a até isto além do mais perto contam como "no mesmo km" para o limite.
SAME_KM = 0.05
WITNESS_M = 60.0       # o radar do OSM a até isto do da ANTT vê a mesma placa

MeterAt = Tuple[float, bool, Optional[int]]   # (km, válido, velocidade nominal)
Road = Tuple[str, int]                         # ("BR", 60) / ("SP", 330)


class Witnesses:
    """Quem mais diz o limite de um radar de concessão federal: a planilha da PRF (`records`, os da UF), no mesmo km da mesma
    BR, e o radar do OSM ao lado (`osm`, antes de entrar no oficial, que fica com o limite do oficial)."""

    def __init__(self, osm: Iterable[Camera] = (), records: Iterable[Record] = ()):
        self._osm = Grid(WITNESS_M, ((c.lat, c.lng, c.limit_kmh) for c in osm if c.limit_kmh is not None))
        self._km: Dict[Road, List[Tuple[float, int]]] = defaultdict(list)
        for r in records:
            road, km = r.road_km
            kmh = plate_kmh(r.light_kmh)
            if kmh is not None:
                self._km[road].append((km, kmh))

    def settle(self, c: Camera, meters: Iterable[int]) -> Optional[int]:
        """O limite do radar que a fonte e o medidor dizem diferente: o único dos dois que as testemunhas repetem, ou None."""
        said: Set[Optional[int]] = {kmh for _, kmh in self._osm.within(c.lat, c.lng)}
        if c.road_km is not None:
            road, at = c.road_km
            said |= {kmh for km, kmh in self._km.get(road, ()) if abs(km - at) <= SAME_KM}
        agreed = said & {c.limit_kmh, *meters}
        return agreed.pop() if len(agreed) == 1 else None


def eligible(source: str) -> bool:
    """A situação do radar pode vir do Inmetro? Só se nenhuma das fontes oficiais dele tiver
    situação própria (radar juntado 'ANTT+OSM' fica com a situação da ANTT); só do OSM, sim."""
    official = [p for p in source_parts(source) if p != "OSM"]
    if not official:
        return "OSM" in STATUS_FROM_INMETRO
    return all(p in STATUS_FROM_INMETRO for p in official)


def index_meters(meters: List[Meter]) -> Dict[Tuple[Road, str], List[MeterAt]]:
    """((sigla, número), UF) -> [(km, válido, limite)] dos medidores fixos com rodovia + km,
    federal ou estadual. Vale a UF do lugar (`Meter.state`): a BR-060 recomeça o km na divisa do DF. Uma entrada por
    velocidade: 16 dos 7.806 medidores em dia têm faixas com limites diferentes, e o da fonte pode ser o de qualquer uma."""
    idx: Dict[Tuple[Road, str], List[MeterAt]] = defaultdict(list)
    for m in meters:
        if m.fixed and m.road and m.km is not None:
            speeds = {v for _, v in m.lanes if v is not None}
            if speeds:
                idx[(m.road, m.state)] += [(m.km, m.valid, v) for v in sorted(speeds)]
            else:
                idx[(m.road, m.state)].append((m.km, m.valid, m.limit_kmh))
    return dict(idx)


def decide(near: List[MeterAt], guard: List[MeterAt]):
    """None = sem opinião; True/False = ativo/inativo. `near` = medidores a até MATCH_KM,
    `guard` = a até GUARD_KM. Puro, testado."""
    if any(m[1] for m in near):
        return True
    if near and not any(m[1] for m in guard):
        return False
    return None


def meter_limit(near: List[MeterAt], km: float) -> Optional[int]:
    """Velocidade nominal do medidor válido de km mais perto; empate (mesmo km), a menor."""
    valid = [(abs(m[0] - km), m[2]) for m in near if m[1] and m[2] is not None]
    if not valid:
        return None
    closest = min(d for d, _ in valid)
    return min(v for d, v in valid if d <= closest + SAME_KM)


def _locate(c: Camera, uf: str, snv: SnvRoutes, concessions) -> Optional[Tuple[Road, float]]:
    """(rodovia, km) do radar para casar com o Inmetro: o da fonte, se ela dá; senão o do SNV (só
    BR), fora de trecho concedido (ali o km do Inmetro é o da concessão). None = não dá para casar."""
    if c.road_km is not None:
        return c.road_km
    hit = snv.nearest_any(uf, (c.lat, c.lng), ON_ROUTE_M)
    if hit is None:
        return None
    br, _, km, _ = hit
    return None if in_ranges(concessions.get((br, uf), []), km) else (("BR", br), km)


def contradicted(c: Camera, uf: str, meters_idx) -> List[int]:
    """As velocidades dos medidores válidos do km do radar (a até SAME_KM), se nenhuma for o limite que a própria
    fonte dá para o veículo leve; [] = não há medidor ali, ou ele confere. Só para a fonte que dá também o do pesado
    (`heavy_kmh`): o limite herdado do OSM não entra."""
    if c.heavy_kmh is None or c.road_km is None:
        return []
    road, km = c.road_km
    seen = {m[2] for m in meters_idx.get((road, uf), []) if m[1] and m[2] is not None and abs(m[0] - km) <= SAME_KM}
    return [] if c.limit_kmh in seen else sorted(seen)


def _checked(c: Camera, uf: str, meters_idx, witnesses: Optional[Witnesses]) -> Tuple[Camera, str]:
    """(radar, "") se nada muda; senão o radar com o limite que vale, ou sem ele, e a contagem que isso soma."""
    meters = contradicted(c, uf, meters_idx)
    if not meters:
        return c, ""
    settled = witnesses.settle(c, meters) if witnesses is not None and "ANTT" in source_parts(c.source) else None
    if settled is None and c.heavy_kmh in meters:
        return c, ""     # o medidor mostra o limite do pesado
    end = "sai sem limite" if settled is None else f"a PRF ou o OSM confirma {settled}"
    print(f"[build] {uf}: radar de {c.source} em {c.lat:.5f},{c.lng:.5f} ({_place(c)}): a fonte diz "
          f"{c.limit_kmh} km/h e o medidor do Inmetro, {'/'.join(map(str, meters))}; {end}")
    return replace(c, limit_kmh=settled, heavy_kmh=None), "limits_dropped" if settled is None else "limits_settled"


def _limit_only(c: Camera, uf: str, meters_idx) -> Optional[int]:
    """Fonte com situação própria: o limite do medidor válido no km do cadastro dela, sem mexer
    na situação. Só para radar fixo sem limite e com road_km."""
    if c.kind != CameraKind.FIXED or c.limit_kmh is not None or c.road_km is None:
        return None
    road, km = c.road_km
    return meter_limit([m for m in meters_idx.get((road, uf), []) if abs(m[0] - km) <= MATCH_KM], km)


def _place(c: Camera) -> str:
    """'SP-274 km 34,764', do km do cadastro da fonte."""
    if c.road_km is None:
        return "sem km"
    (sigla, number), km = c.road_km
    return f"{sigla}-{number:03d} km {km:.3f}".replace(".", ",")


def apply(cams: List[Camera], uf: str, meters_idx, snv: SnvRoutes, concessions,
          witnesses: Optional[Witnesses] = None) -> Tuple[List[Camera], Dict[str, int]]:
    stats = {"confirmed": 0, "deactivated": 0, "no_meter": 0, "limits_filled": 0, "limits_dropped": 0, "limits_settled": 0}
    out: List[Camera] = []
    for c in cams:
        if c.kind == CameraKind.FIXED and not eligible(c.source):
            checked, change = _checked(c, uf, meters_idx, witnesses)
            if change:
                stats[change] += 1
                out.append(checked)
                continue
            limit = _limit_only(c, uf, meters_idx)
            stats["limits_filled"] += limit is not None
            out.append(c if limit is None else replace(c, limit_kmh=limit))
            continue
        if c.kind != CameraKind.FIXED:
            out.append(c)
            continue
        located = _locate(c, uf, snv, concessions)
        if located is None:
            out.append(c)
            continue
        road, km = located
        ms = meters_idx.get((road, uf), [])
        near = [m for m in ms if abs(m[0] - km) <= MATCH_KM]
        guard = [m for m in ms if abs(m[0] - km) <= GUARD_KM]
        verdict = decide(near, guard)
        if verdict is None:
            stats["no_meter"] += 1
            out.append(c)
        elif verdict:
            stats["confirmed"] += 1
            limit = c.limit_kmh if c.limit_kmh is not None else meter_limit(near, km)
            stats["limits_filled"] += limit != c.limit_kmh
            out.append(replace(c, active=True, limit_kmh=limit))
        else:
            stats["deactivated"] += 1
            out.append(replace(c, active=False))
    return out, stats
