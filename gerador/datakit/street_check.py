"""Coordenada errada na fonte: o ponto que não fica em nenhuma das ruas que a própria fonte cita.

A lista de uma prefeitura é digitada à mão, e a coordenada com um algarismo trocado cai noutro bairro sem sair da cidade: a
caixa do município não percebe. A rua percebe. A fonte que traz o endereço guarda as ruas dele no radar (`Camera.streets`),
e a montagem as procura entre as vias do OSM, na mesma passada do extrato (osm_pbf.load): se a rua do radar existe na
cidade e nem ela nem a que ela cruza passa a até FAR_M do ponto, a coordenada está errada e o ponto fica de fora (build.py).
Rua que o OSM não tem com aquele nome não prova nada: o ponto fica.

Medido em 25/12/2026, com o OSM de novembro: os pontos certos de Santo André ficam a até 37 m de uma rua citada e os 4 errados,
a 237 m ou mais; os de São Luís, a até 126 m, e os de Juiz de Fora, a até 14 m.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Mapping, Optional, Protocol, Sequence, Set, Tuple

from datakit.common.address import same_street, same_word, street_key
from datakit.common.lrs import _proj_seg
from datakit.common.spatial import lat_span_deg, lng_span_deg

FAR_M = 200.0
CITY_M = 10_000.0    # a rua de mesmo nome mais longe que isto é a de outra cidade
NAME_TAGS = ("name", "alt_name", "old_name", "official_name")

Cited = Tuple[float, float, Tuple[str, ...]]   # (lat, lng, chaves das ruas citadas; a primeira é a do radar)

_CELL = 0.05


class Tags(Protocol):
    """As tags de uma via: um dicionário, ou a TagList do pyosmium."""

    def get(self, key: str, /) -> Optional[str]: ...


class StreetCheck:
    """Os pontos a conferir numa leitura do extrato: `way()` a cada via e, no fim, `misplaced()`."""

    def __init__(self, cited: Iterable[Cited]):
        self._points: List[Cited] = sorted({c for c in cited if c[2]})
        n = len(self._points)
        self._any: List[float] = [float("inf")] * n     # até o trecho mais perto de qualquer rua citada
        self._own: List[float] = [float("inf")] * n     # até o trecho mais perto da rua do radar
        self._streets: Dict[str, List[Tuple[int, bool]]] = {}   # rua citada -> [(ponto, é a do radar?)]
        for i, (_, _, streets) in enumerate(self._points):
            for s in streets:
                self._streets.setdefault(s, []).append((i, s == streets[0]))
        self._alike: Dict[str, List[str]] = {}                  # último nome no OSM -> ruas citadas que terminam igual
        self._named: Dict[str, List[Tuple[int, bool]]] = {}     # nome no OSM -> pontos que citam a rua
        self._cells: Set[Tuple[int, int]] = set()
        for lat, lng, _ in self._points:
            dy, dx = lat_span_deg(CITY_M), lng_span_deg(CITY_M, lat)
            for y in range(int((lat - dy) // _CELL), int((lat + dy) // _CELL) + 1):
                for x in range(int((lng - dx) // _CELL), int((lng + dx) // _CELL) + 1):
                    self._cells.add((y, x))

    def _citing(self, name: str) -> List[Tuple[int, bool]]:
        got = self._named.get(name)
        if got is None:
            key = street_key(name)
            last = key.rsplit(" ", 1)[-1]
            alike = self._alike.get(last)
            if alike is None:
                alike = self._alike[last] = [s for s in self._streets if same_word(s.rsplit(" ", 1)[-1], last)]
            got = self._named[name] = [hit for s in alike if same_street(s, key) for hit in self._streets[s]]
        return got

    def way(self, tags: Tags, pts: Sequence[Tuple[float, float]]) -> None:
        if (int(pts[0][0] // _CELL), int(pts[0][1] // _CELL)) not in self._cells:
            return
        names = {n.strip() for tag in NAME_TAGS for n in (tags.get(tag) or "").split(";")}
        for i, own in {hit for name in names if name for hit in self._citing(name)}:
            lat, lng, _ = self._points[i]
            d = min(_proj_seg((lat, lng), a, b)[1] for a, b in zip(pts, pts[1:]))
            self._any[i] = min(self._any[i], d)
            if own:
                self._own[i] = min(self._own[i], d)

    def misplaced(self) -> Dict[Cited, float]:
        """{ponto fora do lugar: distância, em metros, até o trecho mais perto da rua dele}."""
        return {p: own for p, near, own in zip(self._points, self._any, self._own) if near > FAR_M and own <= CITY_M}


def cited(items: Iterable) -> List[Cited]:
    """O que conferir numa lista de radares ou câmeras: os que trazem as ruas do lugar."""
    return [(x.lat, x.lng, x.streets) for x in items if x.streets]


def drop(uf: str, items: list, misplaced: Mapping[Cited, float]) -> list:
    """Os itens sem os que estão fora do lugar, com uma linha no registro para cada um."""
    out = []
    for x in items:
        far = misplaced.get((x.lat, x.lng, x.streets))
        if far is None:
            out.append(x)
        else:
            print(f"[build] {uf}: {x.source} em {x.lat:.6f},{x.lng:.6f} fica a {far:.0f} m da rua que a fonte cita "
                  f"({x.streets[0]}): coordenada errada na fonte, descartado")
    return out
