"""Radar de rodovia no lugar errado: a coordenada da lista contra a rodovia e o km que a própria lista cita.

ANTT, PRF e DER-SP dão, para cada radar, a rodovia, o km e a coordenada, digitados à mão. Um algarismo trocado põe o radar a
quilômetros da rodovia, às vezes em cima de uma rua qualquer, onde o alerta é falso. Duas provas independentes:

* a rodovia: a distância até a via mais perto do OSM com o `ref` dela, na mesma passada do extrato que lê os radares (RoadCheck);
* o km: a reta entre dois radares da mesma rodovia não passa da diferença de km entre eles (KmCheck). Sozinha não serve: o
  Contorno de Florianópolis é BR-101 com km próprio, e a concessão às vezes recomeça a contagem.

Está fora do lugar o radar a mais de FAR_M da rodovia dele e com pelo menos um vizinho de km que o desmente. Medido em 28/12/2026,
com o OSM de novembro, em 4.313 radares com rodovia e km: 52 a mais de 2 km, 48 deles fora do lugar (a 2,5 km ou mais), todos
conferidos um a um. Os outros quatro estão certos (a 2,3 km no máximo, no trecho urbano de Jaú, onde o OSM não põe o `ref`), e
nenhum vizinho os desmente. Rodovia que o OSM da região não tem não prova nada. O DNIT fica fora da conferência: as BRs dele que
coincidem com rodovia estadual estão no OSM com o `ref` do estado, e nenhum dos 1.774 radares da lista está longe de uma via.

O radar que está em cima da rodovia citada, mas num ponto que o km não confirma, fica: o errado pode ser o km (o "116,501" da
BR-101 em Biguaçu é o 196,5). O km só desempata entre duas posições do mesmo radar, em duas listas (join_lists aqui, e a ANTT
com a PRF em sources/prf_concessions.py).
"""
from __future__ import annotations

import re
from dataclasses import replace
from typing import Dict, Iterable, List, Mapping, Optional, Protocol, Sequence, Set, Tuple

from datakit.common.geo import haversine_m
from datakit.common.lrs import _proj_seg
from datakit.common.model import Camera, _audit_row
from datakit.common.spatial import lat_span_deg, lng_span_deg
from datakit.street_check import Tags

Road = Tuple[str, int]                 # ("SP", 294), ("BR", 116)
Spot = Tuple[float, float, Road]

# As listas que trazem rodovia, km e coordenada e que podem estar erradas (ver o topo do módulo).
CHECKED = ("ANTT", "DER-SP")
FAR_M = 2_000.0
REACH_M = 5_000.0                      # até onde a distância é medida; além disso é "longe" (infinito)

SPAN_KM = 60.0                         # vizinhos: os radares da rodovia a até isto no km
CLOSE_KM = 12.0                        # vizinho próximo: a reta até ele também não é curta demais para a diferença de km
SLACK_KM = 1.5                         # folga da reta: o arredondamento do km e da coordenada
MIN_KM = 0.2                           # mais perto que isto no km é o mesmo lugar, e não um vizinho
WINDING = 0.3                          # a estrada dá voltas, mas a reta não cai a menos disto do km (com 300 m de folga)
FIT_KM = 0.5                           # a folga da reta entre duas posições do mesmo radar, que se comparam uma com a outra

_REF = re.compile(r"\b([A-Z]{2})\s*-?\s*(\d{2,3})\b")
_CELL = 0.05


class OnRoad(Protocol):
    """Um radar com a rodovia e o km da fonte: `Camera`, ou o registro da planilha da PRF."""

    @property
    def lat(self) -> float: ...
    @property
    def lng(self) -> float: ...
    @property
    def road_km(self) -> Optional[Tuple[Road, float]]: ...


def spots(items: Iterable[OnRoad]) -> List[Spot]:
    """O que medir numa lista: o ponto e a rodovia de cada radar que os tem."""
    return [(x.lat, x.lng, x.road_km[0]) for x in items if x.road_km is not None]


class RoadCheck:
    """A distância de cada radar até a rodovia que a fonte cita: `way()` a cada via do extrato e, no fim, `gaps()`."""

    def __init__(self, wanted: Iterable[Spot]):
        self._cells: Dict[Road, Dict[Tuple[int, int], List[Spot]]] = {}
        self._gap: Dict[Spot, float] = {}
        self._seen: Set[Road] = set()
        for spot in set(wanted):
            lat, lng, road = spot
            self._gap[spot] = float("inf")
            cells = self._cells.setdefault(road, {})
            dy, dx = lat_span_deg(REACH_M), lng_span_deg(REACH_M, lat)
            for y in range(int((lat - dy) // _CELL), int((lat + dy) // _CELL) + 1):
                for x in range(int((lng - dx) // _CELL), int((lng + dx) // _CELL) + 1):
                    cells.setdefault((y, x), []).append(spot)

    def way(self, tags: Tags, pts: Sequence[Tuple[float, float]]) -> None:
        ref = tags.get("ref")
        if not ref:
            return
        for m in _REF.finditer(ref.upper()):
            road = (m.group(1), int(m.group(2)))
            cells = self._cells.get(road)
            if cells is None:
                continue
            self._seen.add(road)
            for spot in {s for lat, lng in pts for s in cells.get((int(lat // _CELL), int(lng // _CELL)), ())}:
                d = min(_proj_seg(spot[:2], a, b)[1] for a, b in zip(pts, pts[1:]))
                if d < self._gap[spot]:
                    self._gap[spot] = d

    def gaps(self) -> Dict[Spot, float]:
        """{radar: metros até a rodovia dele}, infinito além de REACH_M; só das rodovias que o extrato tem."""
        return {spot: d for spot, d in self._gap.items() if spot[2] in self._seen}


class KmCheck:
    """Os lugares de cada rodovia de uma UF, pelo km que as listas dão."""

    def __init__(self, items: Iterable[OnRoad]):
        self._places: Dict[Road, Dict[Tuple[float, float, float], Tuple[float, float, float]]] = {}
        for x in items:
            if x.road_km is not None:
                road, km = x.road_km
                self._places.setdefault(road, {})[self._key(x, km)] = (km, x.lat, x.lng)

    @staticmethod
    def _key(x: OnRoad, km: float) -> Tuple[float, float, float]:
        """Os dois sentidos e as duas listas põem o radar quase no mesmo ponto: um lugar só."""
        return round(km, 1), round(x.lat, 3), round(x.lng, 3)

    def _neighbours(self, x: OnRoad, reach: float, least: float = MIN_KM) -> List[Tuple[float, float]]:
        """(diferença de km, reta em km) de cada vizinho do radar, de `least` a `reach` no km."""
        if x.road_km is None:
            return []
        road, km = x.road_km
        return [(abs(other - km), haversine_m((x.lat, x.lng), (lat, lng)) / 1000)
                for key, (other, lat, lng) in self._places.get(road, {}).items()
                if least <= abs(other - km) <= reach and key != self._key(x, km)]

    def against(self, x: OnRoad) -> Tuple[int, int]:
        """(vizinhos de km que desmentem a posição do radar, vizinhos), o do mesmo km inclusive: longe dali, um dos dois erra."""
        near = self._neighbours(x, SPAN_KM, 0.0)
        return sum(straight > _longest(apart) for apart, straight in near), len(near)

    def confirmed(self, x: OnRoad) -> Optional[bool]:
        """Algum vizinho próximo está à distância que o km promete? None se não há vizinho a até CLOSE_KM."""
        near = self._neighbours(x, CLOSE_KM)
        return any(apart * WINDING - 0.3 <= straight <= _longest(apart) for apart, straight in near) if near else None

    def misfits(self, x: OnRoad) -> int:
        """Quantos vizinhos a posição deixa perto ou longe demais para a diferença de km, com pouca folga (FIT_KM). Para comparar
        duas posições do mesmo radar: um vizinho fora do lugar, ou uma rodovia sinuosa, pesa igual nas duas."""
        return sum(not apart * WINDING - 0.3 <= straight <= apart + FIT_KM for apart, straight in self._neighbours(x, SPAN_KM))


def _longest(apart: float) -> float:
    return apart * 1.02 + SLACK_KM


class Places:
    """As duas provas juntas, para os radares de uma UF. `gaps`: o que o RoadCheck mediu; `items`: todo radar da UF com
    rodovia e km, das várias listas. Só o radar que não está longe da rodovia dele serve de vizinho: o que está no lugar
    errado desmentiria os certos."""

    def __init__(self, gaps: Mapping[Spot, float], items: Iterable[OnRoad]):
        self._gaps = gaps
        self.km = KmCheck(x for x in items if (self.gap(x) or 0.0) <= FAR_M)

    def gap(self, x: OnRoad) -> Optional[float]:
        """Metros até a rodovia do radar; None se o OSM da região não a tem (ou o radar não cita nenhuma)."""
        return None if x.road_km is None else self._gaps.get((x.lat, x.lng, x.road_km[0]))

    def wrong(self, x: OnRoad) -> bool:
        gap = self.gap(x)
        return gap is not None and gap > FAR_M and self.km.against(x)[0] > 0


def road_name(road: Road) -> str:
    return f"{road[0]}-{road[1]:03d}"


def _place(x: OnRoad) -> str:
    assert x.road_km is not None
    return f"{road_name(x.road_km[0])} km {x.road_km[1]:.3f}".replace(".", ",")


def drop(uf: str, cams: Iterable[Camera], places: Places) -> List[Camera]:
    """Os radares sem os que estão fora do lugar, com uma linha no registro para cada um."""
    out = []
    for c in cams:
        if c.source in CHECKED and places.wrong(c):
            gap = places.gap(c)
            assert gap is not None
            far = f"a {gap / 1000:.1f} km" if gap <= REACH_M else f"a mais de {REACH_M / 1000:.0f} km"
            print(f"[build] {uf}: radar de {c.source} em {c.lat:.6f},{c.lng:.6f} ({_place(c)}) fica {far} da rodovia que a "
                  f"fonte cita: coordenada errada na fonte, descartado")
            continue
        out.append(c)
    return out


# ── o mesmo radar em duas listas do órgão ──────────────────────────────────────

# O DER-SP publica duas listas (a da Artesp, das concessões, e a do DER), e 421 dos 719 radares ativos da Artesp com rodovia
# e km estão também na do DER, com a mesma rodovia, o mesmo km e o mesmo sentido. A posição quase nunca é igual: 290 saíam em
# dobro, 196 deles a mais de 30 m um do outro (dois alertas para um radar), 41 a mais de 1 km (um dos dois fora do lugar).
TWO_LISTS = ("DER-SP",)
SAME_KM = 0.02       # o mesmo km: o mesmo radar, a qualquer distância
NEAR_KM = 0.15       # km quase igual: o mesmo radar se as posições estão a até NEAR_M
NEAR_M = 300.0
BESIDE_M = 60.0      # as duas posições a até isto da rodovia valem o mesmo: fica a da lista que vem por último (a do DER)


def _same_radar(first: Camera, last: Camera, c: Camera) -> bool:
    """O próximo radar da rodovia, em ordem de km, é o do grupo que vai de `first` a `last`? Pelo km, se é o do último; pelo km
    quase igual e a posição, se está perto do primeiro (só dele: uma fila de radares a cada 100 m não vira um)."""
    assert first.road_km is not None and last.road_km is not None and c.road_km is not None
    km = c.road_km[1]
    return km - last.road_km[1] <= SAME_KM + 1e-9 or (
        km - first.road_km[1] <= NEAR_KM + 1e-9 and haversine_m((first.lat, first.lng), (c.lat, c.lng)) <= NEAR_M)


def _best(group: List[Camera], places: Places) -> Camera:
    """A posição que fica: a que não está fora do lugar; entre posições longe uma da outra, a que casa com mais vizinhos de km;
    depois, a que está ao lado da rodovia; por fim, a da última lista."""
    first = group[0]
    apart = max(haversine_m((first.lat, first.lng), (c.lat, c.lng)) for c in group) > NEAR_M

    def cost(i: int) -> Tuple[bool, int, float, int]:
        c = group[i]
        gap = places.gap(c)
        off = 0.0 if gap is None or gap <= BESIDE_M else gap
        return places.wrong(c), places.km.misfits(c) if apart else 0, off, -i
    return group[min(range(len(group)), key=cost)]


def _joined(side: Optional[str], members: List[Camera], places: Places) -> Camera:
    """Um radar só, na melhor posição, com o limite e o rumo que ela não tenha e outro da lista tenha."""
    best = _best(members, places)
    order = [best, *(c for c in members if c is not best)]
    speed = next((c for c in order if c.limit_kmh is not None), best)
    # o rumo vem da pista em que o ponto está: o de uma posição errada é o de outra rua
    facing = [c.direction_deg for c in order if c.direction_deg is not None and c.heading_hint == side
              and haversine_m((best.lat, best.lng), (c.lat, c.lng)) <= NEAR_M]
    return replace(best, limit_kmh=speed.limit_kmh, heavy_kmh=speed.heavy_kmh, heading_hint=side,
                   direction_deg=facing[0] if side is not None and facing else None)


def join_lists(cams: Iterable[Camera], places: Places, audit: Optional[List[dict]] = None) -> Tuple[List[Camera], int]:
    """(radares, quantos repetidos saíram): o radar ativo que o órgão lista mais de uma vez no mesmo km e sentido vira um só. A
    linha sem sentido (os dois, ou não dito) é o mesmo radar das que o têm: se elas dizem um sentido só, ele sai sem sentido (avisa
    nos dois); se dizem os dois, sai um radar por sentido, e a posição da linha sem sentido vale para qualquer um."""
    cams = list(cams)
    clusters: Dict[Road, List[List[int]]] = {}
    for i, c in sorted(enumerate(cams), key=lambda ic: (ic[1].road_km or (("", 0), 0.0), ic[0])):
        if c.active and c.source in TWO_LISTS and c.road_km is not None:
            there = clusters.setdefault(c.road_km[0], [])
            if there and _same_radar(cams[there[-1][0]], cams[there[-1][-1]], c):
                there[-1].append(i)
            else:
                there.append([i])
    out: List[Optional[Camera]] = list(cams)
    for cluster in (sorted(g) for there in clusters.values() for g in there if len(g) > 1):
        sides: Dict[Optional[str], List[int]] = {}
        for i in cluster:
            sides.setdefault(cams[i].heading_hint, []).append(i)
        either = sides.pop(None, [])
        groups = [(None, cluster, cluster)] if either and len(sides) <= 1 else [
            (side, own, sorted(own + either)) for side, own in sides.items()]
        for i in either:
            out[i] = None
        for side, own, members in groups:
            if len(members) < 2:
                continue
            joined = _joined(side, [cams[i] for i in members], places)
            for i in own:
                out[i] = None
                if audit is not None and (cams[i].lat, cams[i].lng) != (joined.lat, joined.lng):
                    audit.append(_audit_row("same_km", joined, cams[i],
                                            haversine_m((joined.lat, joined.lng), (cams[i].lat, cams[i].lng))))
            out[own[0]] = joined
    kept = [c for c in out if c is not None]
    return kept, len(cams) - len(kept)
