"""ANTT — placas de velocidade máxima das rodovias federais concedidas (dataset "sinalizacao").

~14,7 mil placas: rodovia, UF, sentido (Crescente/Decrescente), lat/lng, velocidade para leves e
pesados, situação. CC-BY. O arquivo muda de formato: até 08/12/2026 era um KMZ, que sumiu do
conjunto; em outras edições a ANTT publicou CSV e JSON, os dois do dicionário de dados dela. Lê o
que houver. A placa vira limite ao longo da rodovia: projetada na
rota do SNV da própria BR, vale até a próxima placa do mesmo sentido (no máximo CAP_KM), e o
trecho é amostrado a cada STEP_KM. O km impresso na placa é o da concessão (PNV antigo, até
~7 km do SNV atual) — por isso a posição sai da coordenada, não do km. A rota do SNV é uma só para
a pista principal e a marginal: a placa da marginal confirma o limite, e onde o contradiz não sai
limite da ANTT (ver _intervals).

Onde os dois sentidos têm o mesmo limite, sai um ponto sem sentido. Onde diferem, ou só um
sentido tem placa, sai um ponto por sentido com direction_deg (rumo do trânsito, pela
geometria do SNV; ver common/direction.py).
"""
from __future__ import annotations

import bisect
import csv
import io
import json
import math
import re
import zipfile
from dataclasses import dataclass
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from datakit import limit_lines
from datakit.common.lrs import SnvRoutes
from datakit.common.model import Limit
from datakit.common.direction import direction_on
from datakit.sources._http import ckan_resources, get_bytes, in_br, newest, to_float

CKAN = "https://dados.antt.gov.br/api/3/action/package_show?id=sinalizacao"
CAP_KM = 10.0
STEP_KM = 0.2
SNAP_M = 150.0
# Placa de 40 ou menos não é o limite da pista: nos 54 radares da ANTT em que ela mandava (sul e sudeste), acertou 4, e o OSM, 40.
# São 26% das placas "Principal", e cada uma valia até a próxima, por até 10 km. A leitura guarda todas; quem tira é o
# context.national, também da cópia antiga (FONTES.md, "Placas da ANTT").
MIN_KMH = 50


@dataclass(frozen=True)
class Sign:
    br: int
    uf: str
    increasing: bool
    lat: float
    lng: float
    kmh: int
    side: bool = False      # da pista marginal


_CELL = re.compile(r"<td>([^<]*)</td>\s*<td>([^<]*)</td>")
# A velocidade do veículo leve: no KMZ e, no CSV e no JSON, pelo dicionário de dados da ANTT.
_SPEED = ("velocidade", "velocidade_regulamentada_veiculos_leves")


def parse_kml(kml: str) -> List[Sign]:
    return parse_rows({k.strip().lower(): v for k, v in _CELL.findall(pm)}
                      for pm in re.findall(r"<Placemark.*?</Placemark>", kml, re.S))


def parse_csv(text: str) -> List[Sign]:
    reader = csv.reader(io.StringIO(text), delimiter=";")
    header = [h.strip().lower() for h in next(reader, [])]
    return parse_rows(dict(zip(header, row)) for row in reader)


def parse_json(data: bytes) -> List[Sign]:
    """{"velocidade_maxima": [{campo: valor}, ...]}, com os nomes de campo do CSV."""
    doc = json.loads(data)
    lists = [doc] if isinstance(doc, list) else [v for v in doc.values() if isinstance(v, list)]
    return parse_rows({str(k).lower(): str(v) for k, v in row.items()} for rows in lists for row in rows)


def parse_rows(rows: Iterable[Mapping[str, str]]) -> List[Sign]:
    """Uma placa por linha, dos nomes de campo da ANTT; só as ativas, com posição, sentido e velocidade. Puro, testado."""
    out: List[Sign] = []
    for row in rows:
        f = {k: v.strip() for k, v in row.items()}
        if f.get("situacao", "").lower() != "ativo":
            continue
        m = re.search(r"(\d{2,3})", f.get("rodovia", ""))
        lat, lng = to_float(f.get("latitude")), to_float(f.get("longitude"))
        kmh = re.sub(r"\D", "", next((f[k] for k in _SPEED if f.get(k)), ""))
        direction_text = f.get("sentido", "").lower()
        if not m or lat is None or lng is None or not kmh or not in_br(lat, lng):
            continue
        if not (20 <= int(kmh) <= 130) or direction_text not in ("crescente", "decrescente"):
            continue
        side = any("pista" in k and "marginal" in v.lower() for k, v in f.items())
        out.append(Sign(int(m.group(1)), f.get("uf", "").upper(), direction_text == "crescente", lat, lng, int(kmh), side))
    return out


def pick(resources: List[dict]) -> Tuple[str, str]:
    """(formato, endereço) do arquivo das placas de velocidade: o KMZ, senão o CSV, senão o JSON. O nome separa das de
    proibido ultrapassar, que estão no mesmo conjunto. Sem nenhum, o erro diz o que o conjunto tem. Puro, testado."""
    for fmt in ("KMZ", "CSV", "JSON"):
        try:
            return fmt, newest(resources, fmt, "velocidade")["url"]
        except RuntimeError:
            continue
    has = ", ".join(f"{r.get('format') or '?'} «{r.get('name') or '?'}»" for r in resources)
    raise RuntimeError(f"conjunto sem as placas de velocidade; tem: {has or 'nada'}")


def load_signs(raw_dir: str) -> List[Sign]:
    fmt, url = pick(ckan_resources(CKAN))
    data = get_bytes(url)
    if fmt == "KMZ":
        z = zipfile.ZipFile(io.BytesIO(data))
        inside = [n for n in z.namelist() if n.lower().endswith(".kml")]
        signs = parse_kml(z.read(inside[0]).decode("utf-8", "replace")) if inside else []
    else:
        signs = parse_csv(data.decode("latin-1")) if fmt == "CSV" else parse_json(data)
    if not signs:
        raise RuntimeError(f"nenhuma placa de velocidade lida do {fmt} ({url})")
    print(f"[build] placas da ANTT: {len(signs)} no {fmt}, {sum(s.side for s in signs)} da pista marginal")
    return signs


def _intervals(placed: List[Tuple[float, int, bool]], increasing: bool) -> List[Tuple[float, float, int]]:
    """Placas de um sentido, (km, limite, da marginal?) -> trechos (km_ini, km_fim, limite) onde cada uma vale: até a
    próxima, no máximo CAP_KM. A da marginal com o mesmo limite da última da principal não muda nada; com outro, corta o
    trecho até a próxima placa, porque a rota não diz de qual das pistas é, e a ANTT às vezes troca as duas (na Dutra,
    230 das 453 placas "Principal" são de 40 km/h, e 33 das 83 "Marginal", de 90). Puro, testado."""
    way = 1 if increasing else -1
    s = sorted(placed, key=lambda p: (way * p[0], p[2], way * p[1]))    # na ordem em que o trânsito passa por elas
    out: List[Tuple[float, float, int]] = []
    main: Optional[Tuple[float, int]] = None         # a última da pista principal
    for i, (k, v, side) in enumerate(s):
        if not side:
            main = (k, v)
        if main is None or main[1] != v:
            continue
        if increasing:
            end = min(main[0] + CAP_KM, s[i + 1][0] if i + 1 < len(s) else math.inf)
            if end >= k:
                out.append((k, end, v))
        else:
            start = max(main[0] - CAP_KM, s[i + 1][0] if i + 1 < len(s) else -math.inf)
            if start <= k:
                out.append((start, k, v))
    return out


def _value_at(ivs: List[Tuple[float, float, int]], starts: List[float], km: float) -> Optional[int]:
    """Limite do trecho que contém km (trechos de um sentido não se sobrepõem)."""
    i = bisect.bisect_right(starts, km + 1e-9) - 1
    if i >= 0 and km <= ivs[i][1] + 1e-9:
        return ivs[i][2]
    return None


def limits_from_signs(signs: List[Sign], snv: SnvRoutes) -> List[Limit]:
    per_line: Dict[int, dict] = {}
    for s in signs:
        hit = snv.nearest(s.br, s.uf, (s.lat, s.lng), SNAP_M)
        if hit is None:
            continue
        line, km, _ = hit
        slot = per_line.setdefault(id(line), {"line": line, True: [], False: []})
        slot[s.increasing].append((km, s.kmh, s.side))

    out: List[Limit] = []
    for slot in per_line.values():
        line = slot["line"]
        up, down = _intervals(slot[True], True), _intervals(slot[False], False)
        up.sort(), down.sort()
        up_s, down_s = [a for a, _, _ in up], [a for a, _, _ in down]
        spans = [(a, b) for a, b, _ in up + down]
        if not spans:                                # só placas da marginal
            continue
        lo, hi = max(line.m_min, min(a for a, _ in spans)), min(line.m_max, max(b for _, b in spans))
        k = lo
        while k <= hi + 1e-9:
            vu, vd = _value_at(up, up_s, k), _value_at(down, down_s, k)
            p = line.at(k)
            if p is not None and (vu is not None or vd is not None):
                lat, lng = round(p[0], 6), round(p[1], 6)
                if vu is not None and vu == vd:
                    out.append(Limit(lat, lng, vu, "ANTT"))
                else:
                    for v, increasing in ((vu, True), (vd, False)):
                        if v is None:
                            continue
                        d = direction_on(line, k, increasing)
                        if d is not None:
                            out.append(Limit(lat, lng, v, "ANTT", direction_deg=d))
            k += STEP_KM
    return out


def lines_from_signs(signs: List[Sign], snv: SnvRoutes) -> List[limit_lines.Piece]:
    """As mesmas placas como trechos (limites_trechos.csv): cada placa vale da posição dela até a próxima do mesmo
    sentido (no máximo CAP_KM), pela geometria da rota do SNV. A rota é cortada onde algum trecho de qualquer sentido
    começa ou termina; em cada pedaço, valor igual nos dois sentidos dá uma linha sem sentido, valor diferente (ou só um
    sentido com placa) dá uma linha por sentido, desenhada no sentido do trânsito. Pedaços seguidos de mesmo valor
    são juntados."""
    per_line: Dict[int, dict] = {}
    for s in signs:
        hit = snv.nearest(s.br, s.uf, (s.lat, s.lng), SNAP_M)
        if hit is None:
            continue
        line, km, _ = hit
        slot = per_line.setdefault(id(line), {"line": line, True: [], False: []})
        slot[s.increasing].append((km, s.kmh, s.side))

    out: List[limit_lines.Piece] = []
    for slot in per_line.values():
        line = slot["line"]
        up, down = sorted(_intervals(slot[True], True)), sorted(_intervals(slot[False], False))
        up_s, down_s = [a for a, _, _ in up], [a for a, _, _ in down]
        cuts = sorted({max(line.m_min, min(line.m_max, k)) for a, b, _ in up + down for k in (a, b)})
        for k0, k1 in zip(cuts, cuts[1:]):
            if k1 - k0 < 1e-6:
                continue
            mid = (k0 + k1) / 2
            vu, vd = _value_at(up, up_s, mid), _value_at(down, down_s, mid)
            if vu is None and vd is None:
                continue
            pts = line.slice(k0, k1)
            if len(pts) < 2:
                continue
            pieces: List[Tuple[int, list, bool]] = []
            if vu is not None and vu == vd:
                pieces.append((vu, pts, False))
            else:
                if vu is not None:
                    pieces.append((vu, pts, True))
                if vd is not None:
                    pieces.append((vd, pts[::-1], True))
            for kmh, geometry, directional in pieces:
                piece = limit_lines.from_points(geometry, limit_lines.Key(kmh, "ANTT", False, None, directional, "", None))
                if piece is not None:
                    out.append(piece)
    return limit_lines.join(out)


def load(raw_dir: str, snv: SnvRoutes) -> List[Limit]:
    return limits_from_signs(load_signs(raw_dir), snv)


def load_lines(raw_dir: str, snv: SnvRoutes) -> List[limit_lines.Piece]:
    return lines_from_signs(load_signs(raw_dir), snv)
