"""O medidor do Inmetro de cada radar, pela série do fabricante que a lista da prefeitura traz.

Santo André publica a série de cada equipamento, e o Inmetro registra a mesma: o par sai sem procurar o endereço em cadastro
nenhum. Medido com o Inmetro de 08/11/2026: os 42 pontos de velocidade da lista de Santo André acham, todos, um medidor na
mesma rua. O "registro do Inmetro" que a lista também traz não serve: em parte das linhas é outro número.

A lista diz que o equipamento está instalado; o medidor, se ele pode multar, porque a aferição vale um ano:
  * algum medidor em dia                      -> entra
  * só medidor vencido, reparado ou reprovado -> fica de fora, como em Juiz de Fora, e não com active=0: inativo, ele
    apagaria o radar do OSM a até 30 m, e em Santo André 5 dos 10 vencidos estão a até 16 m de um. Aprovado, volta sozinho
  * série que o Inmetro não tem, ou que ele registra noutra rua (o equipamento mudou de lugar) -> como a lista diz
Limite da lista que não é o de nenhuma faixa do medidor em dia: o radar sai sem limite. São dois cadastros oficiais em
desacordo, e um limite errado é pior que nenhum.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Collection, Dict, Iterable, List, Tuple

from datakit.common.address import cited_streets, same_street
from datakit.common.model import Camera
from datakit.sources.inmetro import Meter, MeterSpots, serial_key


def check(listed: Iterable[Tuple[Camera, Iterable[str]]], meters: Iterable[Meter], uf: str, cities: Collection[str]
          ) -> Tuple[List[Camera], MeterSpots]:
    """(radares, onde ficam os medidores em dia) de uma lista de (radar, séries dos medidores dele). O radar traz as ruas
    que a lista cita (`Camera.streets`). `cities`: os municípios em que o Inmetro registra os medidores da lista
    (`Meter.city`). Os radares saem na ordem em que vieram, sem os que só têm medidor fora do prazo."""
    by_serial: Dict[str, List[Meter]] = defaultdict(list)
    for m in meters:
        if m.fixed and m.uf == uf and m.city in cities:
            for s in m.serials:
                by_serial[s].append(m)
    out: List[Camera] = []
    spots: MeterSpots = {}
    for c, serials in listed:
        found = [m for s in dict.fromkeys(map(serial_key, serials)) for m in by_serial.get(s, ())
                 if any(same_street(a, b) for a in cited_streets(m.local) for b in c.streets)]
        if found:
            valid = [m for m in found if m.valid]
            if not valid:
                continue
            speeds = {v for m in valid for _, v in m.lanes if v is not None}
            limit = c.limit_kmh
            if limit is not None and speeds and limit not in speeds:
                print(f"[build] {uf}: radar de {c.source} em {c.lat:.6f},{c.lng:.6f} ({valid[0].local}): a lista diz {limit} km/h e "
                      f"o medidor do Inmetro, {'/'.join(map(str, sorted(speeds)))}; sai sem limite")
                limit = None
            c = replace(c, limit_kmh=limit)
            for place in dict.fromkeys(m.place for m in valid):
                at = spots.setdefault(place, [])
                if (c.lat, c.lng) not in at:
                    at.append((c.lat, c.lng))
        out.append(c)
    return out, spots
