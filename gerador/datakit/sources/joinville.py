"""JOINVILLE — radares e lombadas eletrônicas de Joinville/SC: os estudos técnicos da Prefeitura, com o Inmetro.

A Prefeitura publica um PDF por local, o levantamento técnico da Resolução Contran 798/2020, todos ligados de uma página
("Estudos Técnicos - Equipamentos de Fiscalização Eletrônica"). De cada um saem o local ("Av. Almirante Jaceguay próx. nº
3261"), a latitude e a longitude (uma, ou uma por sentido: "N/S -26.228581° -48.900091° e S/N ..."), o sentido e a
velocidade (no título, "60km-h", e no texto). Radar, lombada eletrônica e radar semafórico medem velocidade: todos FIXED.
O sentido é só nominal e não vira rumo.

O estudo diz onde o equipamento é instalado, não se ele ainda opera: só entra o ponto que tem no Inmetro um medidor com a
aferição em dia no mesmo endereço (inmetro_places.py), como em Juiz de Fora, e no sentido certo (confirm()). O medidor fica na
coordenada do estudo, sem ser procurado pelo endereço. Faixa em dia com velocidade diferente da do estudo: o radar sai sem
limite (quem pilota não pode ler 60 onde uma faixa multa a 40).

O servidor é lento e são 114 arquivos: o texto de cada um fica guardado em data/raw/joinville/estudos.json, e a geração do dia
pede só a página. Baixa-se (em série, um de cada vez) o estudo novo e, aos poucos, o guardado há mais de REFRESH_DAYS dias
(o arquivo pode ser trocado sem mudar de endereço).
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from datetime import date
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional, Tuple
from urllib.parse import unquote

from datakit import inmetro_places
from datakit.common import Camera, CameraKind, in_bbox
from datakit.common.address import cited_streets
from datakit.context import BuildContext, SourceData
from datakit.sources import _http
from datakit.sources._pdf import pdf_text
from datakit.sources.inmetro import Meter, MeterSpots

CODE = "JOINVILLE"
OPTIONAL = True                        # nunca lida ainda: falha vira aviso (datakit/context.py)
PAGE = ("https://www.joinville.sc.gov.br/publicacoes/"
        "estudos-tecnicos-equipamentos-de-fiscalizacao-eletronica-radares-e-lombadas/")
CITY = "JOINVILLE"                     # como o Inmetro escreve o município
AREA = (-26.50, -49.10, -26.05, -48.70)   # o município, com folga

READ_TIMEOUT_S = 25.0                  # o servidor às vezes leva 20 s para começar a responder
PAUSE_S = 0.5                          # entre um arquivo e outro
BUDGET_S = 600.0                       # o que os downloads podem tomar da geração; o que faltar fica para a próxima
MAX_FAILURES_IN_A_ROW = 5
MAX_MISSING = 5                        # estudos nunca lidos que a fonte tolera antes de falhar (e usar a cópia inteira)
REFRESH_DAYS = 30
REFRESH_PER_RUN = 10
MIN_STUDIES = 50                       # a página liga 114

_LINK = re.compile(r'href="([^"]+/Estudo-Tecnico[^"/]*\.pdf)"', re.I)
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\ufeff●]")
_LOCAL = re.compile(r"Local \(fixo\)\s*:\s*(.+?)\s*(?:2\.2 |Latitude|Sentido do fluxo)")
_FLOW = re.compile(r"Sentido do fluxo fiscalizado\s*:\s*(.+?)\s*(?:2\.3 |Faixas|Classifica)")
_POINT = re.compile(r"(-\s?2\d\.\d{4,})\s*[°º]?\s*[,;]?\s*(-\s?4\d\.\d{4,})")
_TITLE_SPEED = re.compile(r"[-_](\d{2})[-_]?km[-_]?h", re.I)
_TEXT_SPEED = re.compile(r"\(km/h\)\s*:\s*(\d{2})\s*km|\d{2}\s*km/h\s+para\s+(\d{2})\s*km")
_HOUSE = re.compile(r"\([^)]*\)")


@dataclass(frozen=True)
class Study:
    """Um estudo técnico: o local, os pontos (lat, lng, sentido do ponto ou None), o limite e os sentidos fiscalizados."""
    local: str
    points: Tuple[Tuple[float, float, Optional[str]], ...]
    limit_kmh: Optional[int]
    flows: Tuple[str, ...] = ()


def links(page: str) -> List[str]:
    """Os estudos ligados na página (os resumos bienais ficam de fora: não têm coordenada)."""
    return list(dict.fromkeys(html.unescape(u) for u in _LINK.findall(page)))


def clean(text: str) -> str:
    """Sem as marcas invisíveis do PDF e com um espaço só entre as palavras."""
    return " ".join(_INVISIBLE.sub(" ", text).split())


def parse_study(url: str, text: str) -> Optional[Study]:
    """O que o estudo diz do local, ou None sem local ou sem coordenada. `text`: o do PDF, já por clean(). Puro, testado."""
    local = _LOCAL.search(text)
    if not local:
        return None
    points: Dict[Tuple[float, float], Optional[str]] = {}
    end = 0
    for m in _POINT.finditer(text):
        lat, lng = (round(float(v.replace(" ", "")), 6) for v in m.groups())
        before = text[max(end, m.start() - 25):m.start()]
        points.setdefault((lat, lng), inmetro_places.way(before))
        end = m.end()
    if not points:
        return None
    speeds = {int(a or b) for a, b in _TEXT_SPEED.findall(text)}
    title = _TITLE_SPEED.search(unquote(url))
    if title:
        speeds.add(int(title.group(1)))
    limit = speeds.pop() if len(speeds) == 1 else None
    if len(points) == 1:                   # um ponto só: o sentido é o do texto, e pode valer para os dois
        points = dict.fromkeys(points)
    return Study(local.group(1).strip(" .;-"), tuple((lat, lng, w) for (lat, lng), w in points.items()), limit,
                 flow_ways(text))


def flow_ways(text: str) -> Tuple[str, ...]:
    """Os sentidos do campo "Sentido do fluxo fiscalizado" ("Leste/Oeste e Oeste/Leste")."""
    found = _FLOW.search(text)
    if not found:
        return ()
    ways = (inmetro_places.way(part) for part in re.split(r"\s+e\s+|;|,", found.group(1)))
    return tuple(dict.fromkeys(w for w in ways if w))


def confirm(studies: Iterable[Study], meters: Iterable[Meter]) -> Tuple[List[Camera], MeterSpots]:
    """(radares, onde ficam os medidores que os confirmam): um por coordenada de estudo com medidor em dia no mesmo endereço
    e no sentido certo. Estudo com um ponto por sentido exige o do ponto. Estudo de um sentido só exige esse se o Inmetro o
    usa naquele endereço (em dia ou não): o medidor do sentido oposto não responde pelo aparelho do estudo. Se o Inmetro dá
    outro nome ao sentido ali (LESTE/OESTE por NORTE/SUL), vale o endereço."""
    listed = list(meters)
    lanes = inmetro_places.lanes(listed, CITY)
    every = inmetro_places.lanes(listed, CITY, valid=False)
    out: Dict[Tuple[float, float], Camera] = {}
    spots: MeterSpots = {}
    for s in studies:
        local = inmetro_places.without_way(_HOUSE.sub(" ", s.local))
        where = inmetro_places.place(local)
        if where is None:
            continue
        streets = cited_streets(local)
        used = {way for _, place, way, _ in every if inmetro_places.same_place(where, place)}
        only = s.flows[0] if len(s.flows) == 1 and s.flows[0] in used else None
        for lat, lng, direction in s.points:
            if not in_bbox(AREA, lat, lng):
                continue
            direction = direction or only
            seen = [(m, speed) for m, place, way, speed in lanes
                    if (direction is None or way == direction) and inmetro_places.same_place(where, place)]
            if not seen:
                continue
            speeds = {v for _, v in seen if v is not None}
            limit = s.limit_kmh if speeds <= {s.limit_kmh} else None
            out.setdefault((lat, lng), Camera(lat, lng, CameraKind.FIXED, limit, CODE, True, streets=streets))
            for place in dict.fromkeys(m.place for m, _ in seen):
                at = spots.setdefault(place, [])
                if (lat, lng) not in at:
                    at.append((lat, lng))
    return list(out.values()), spots


def _download(url: str) -> bytes:
    """Um pedido só, sem as repetições de _http: um arquivo que falha hoje é pedido de novo na próxima geração."""
    r = _http.session().get(url, headers=_http.UA, timeout=(_http.CONNECT_TIMEOUT, READ_TIMEOUT_S))
    r.raise_for_status()
    return r.content


def _read_cache(path: str) -> Dict[str, Dict[str, str]]:
    try:
        with open(path, encoding="utf-8") as f:
            got = json.load(f)
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def texts(urls: List[str], raw_dir: str, today: Optional[date] = None, fetch: Callable[[str], bytes] = _download,
          clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep) -> Dict[str, str]:
    """{endereço: texto} dos estudos: os guardados, mais os novos e os guardados há muito, baixados em série dentro do tempo
    previsto. Guarda o que baixou mesmo quando a fonte falha, para a próxima geração continuar dali."""
    today = today or date.today()
    path = os.path.join(raw_dir, "joinville", "estudos.json")
    cache = {u: v for u, v in _read_cache(path).items() if u in urls}
    age = {u: (today - date.fromisoformat(v["at"])).days for u, v in cache.items()}
    old = sorted((u for u in cache if age[u] >= REFRESH_DAYS), key=lambda u: (-age[u], u))[:REFRESH_PER_RUN]
    start, failed, in_a_row, done = clock(), [], 0, 0
    for url in [u for u in urls if u not in cache] + old:
        if in_a_row >= MAX_FAILURES_IN_A_ROW or clock() - start >= BUDGET_S:
            break
        if done:
            sleep(PAUSE_S)
        done += 1
        try:
            text = clean(pdf_text(fetch(url)))
        except Exception as e:  # noqa: BLE001 — um arquivo ruim ou fora do ar não derruba os outros
            failed.append(f"{url.rsplit('/', 1)[-1]}: {_http.describe(e)}")
            in_a_row += 1
            continue
        in_a_row = 0
        cache[url] = {"at": today.isoformat(), "text": text}
    if done:
        print(f"[build] {CODE}: {done} arquivos pedidos em {clock() - start:.0f} s, {len(failed)} falharam"
              + (f" ({'; '.join(failed[:3])})" if failed else ""))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        os.replace(path + ".tmp", path)
    missing = len(urls) - len(cache)
    if missing > MAX_MISSING:
        raise RuntimeError(f"{CODE}: {missing} de {len(urls)} estudos ainda não lidos; o que baixou fica guardado")
    return {u: cache[u]["text"] for u in urls if u in cache}


def load(raw_dir: str, meters: Iterable[Meter], bbox: Optional[Tuple[float, float, float, float]] = None
         ) -> Tuple[List[Camera], MeterSpots]:
    urls = links(_http.get_text(PAGE))
    if len(urls) < MIN_STUDIES:
        raise RuntimeError(f"{CODE}: só {len(urls)} estudos ligados em {PAGE} (página mudou?)")
    read = texts(urls, raw_dir)
    studies = [s for s in (parse_study(u, t) for u, t in read.items()) if s is not None]
    cams, spots = confirm(studies, meters)
    cams = [c for c in cams if in_bbox(bbox, c.lat, c.lng)]
    print(f"[build] {CODE}: {len(urls)} estudos, {len(studies)} com coordenada, {len(cams)} radares com medidor do "
          "Inmetro em dia no mesmo endereço")
    if not cams:
        raise RuntimeError(f"{CODE}: nenhum dos {len(studies)} estudos com coordenada tem medidor em dia no Inmetro")
    return cams, spots


def fetch(ctx: BuildContext) -> SourceData:
    """Contrato das fontes (datakit/context.py)."""
    cams, spots = load(ctx.raw_dir, ctx.meters())
    return SourceData(cams, meter_spots=spots)
