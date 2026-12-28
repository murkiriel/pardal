"""DER-SE — localização dos radares e lombadas eletrônicas das rodovias estaduais de Sergipe.

A página "Localização de Radares Fixos" do DER-SE embute uma planilha do Google publicada na web (o quadro de título
"radares"; o de "cameras" é de monitoramento). Em dezembro de 2026 o órgão a refez: um RESUMO e as abas RADAR e LOMBADA, com o
código do equipamento (SE001R radar, SE348L lombada), o tipo, o município, "SE-100 Km 115 + 600 m" e o lugar, que é um link
curto do Google Maps por trás do texto "Abrir no Google Maps". O link só existe no HTML da aba (o CSV traz o texto), e o
redirecionamento dele leva ao link de lugar com a coordenada (`!3d<lat>!4d<lng>`). Medido em 2026-12-28: 149 equipamentos
(129 e 20), todos com lugar; pela posição, 45 não estavam na lista de novembro e 26 dela saíram. Tudo FIXED (a lombada
eletrônica mede velocidade). Sem sentido publicado.

O limite não está mais na lista. O radar que segue a até SAME_M de um da lista de 08/11/2026, a última que lemos com a
velocidade, fica com o dela (der_se_limites.csv); os outros saem sem limite, e a rodovia e o km os casam com o medidor do
Inmetro.

O site do DER-SE recusa os servidores da VPN por onde o Actions sai (desde 2026-12-10), e a planilha, que é do Google, abre
de qualquer lugar. Com a página recusada, vale o último endereço visto nela (SHEET). Se o órgão trocar de planilha, a página
diz qual é a nova quando voltar a abrir, e o SHEET se troca à mão.
"""
from __future__ import annotations

import csv
import html as htmllib
import os
import re
from typing import Callable, Dict, List, Optional, Tuple

import requests

from datakit.context import SourceData, BuildContext
from datakit.common import Camera, CameraKind, Limit, in_bbox
from datakit.common.geo import haversine_m
from datakit.sources._http import HTTP_TIMEOUT, UA, describe, get_bytes, in_br, session, to_float

PAGE = "https://der.se.gov.br/localizacao-de-radares-fixos/"
# A planilha "radares" da página, vista em 2026-12-28.
SHEET = ("https://docs.google.com/spreadsheets/d/e/"
         "2PACX-1vQX08dW0Rsn4Lvolmfr9rGKQVfmFEAEmn064bCH_Uj6qhs3IirlqEHsC9NJyEJrlg/pubhtml")
TABS = ("RADAR", "LOMBADA")
SAME_M = 60.0
OLD_LIMITS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "der_se_limites.csv")

_IFRAME = re.compile(r"<iframe[^>]*\btitle=\"radares\"[^>]*\bsrc=\"([^\"]+)\"", re.I)
_TAB = re.compile(r"items\.push\(\{name: \"([^\"]+)\".*?gid: \"(\d+)\"")
_ROW = re.compile(r"<tr\b.*?</tr>", re.S)
_CODE = re.compile(r">\s*(SE\d{3}[A-Z])\s*<")
_SHORT = re.compile(r"https://maps\.app\.goo\.gl/\w+")
_ROAD = re.compile(r">\s*SE\s*-?\s*(\d{3})\s*Km\s*(\d{1,3})(?:\s*\+\s*(\d{1,3})\s*m)?\s*<", re.I)
_PLACE = re.compile(r"!3d(-?\d{1,2}\.\d+)!4d(-?\d{2,3}\.\d+)")
# O link sem o lugar marcado traz só o centro da tela, que o Google desloca do lugar, para oeste, sempre deste tanto no zoom 17.
# É o caso de um dos 149 (SE301R): somado, dá a coordenada que a lista de novembro escrevia, com as seis casas.
_CENTER = re.compile(r"/@(-?\d{1,2}\.\d+),(-?\d{2,3}\.\d+),17z")
_CENTER_WEST = 0.002575


def sheet_url(page_html: str) -> str:
    """A planilha "radares" da página."""
    m = _IFRAME.search(page_html)
    if not m:
        raise RuntimeError("DER-SE: a página não tem mais a planilha \"radares\"")
    return htmllib.unescape(m.group(1)).split("?")[0]


def current_sheet() -> str:
    """O endereço da planilha: o que a página diz ou, se o site não responde, o último visto. A página que abre sem a planilha
    é outra coisa (o formato mudou) e continua sendo erro."""
    try:
        page = get_bytes(PAGE)
    except (requests.RequestException, OSError) as e:
        print(f"[der_se] a página não abriu ({describe(e)}): lendo a planilha pelo último endereço visto nela")
        return SHEET
    return sheet_url(page.decode("utf-8", "replace"))


def tabs(sheet_html: str) -> Dict[str, str]:
    """{aba: gid} das abas da lista. Sem uma delas, erro: a metade da lista não passa por lista inteira."""
    found = {name.strip().upper(): gid for name, gid in _TAB.findall(sheet_html)}
    missing = [t for t in TABS if t not in found]
    if missing:
        raise RuntimeError(f"DER-SE: a planilha não tem mais a aba {', '.join(missing)} (tem {', '.join(sorted(found)) or 'nenhuma'})")
    return {t: found[t] for t in TABS}


def point(link: str) -> Optional[Tuple[float, float]]:
    """A coordenada do link de lugar do Google Maps."""
    place, center = _PLACE.search(link), _CENTER.search(link)
    m = place or center
    if m is None:
        return None
    lat, lng = to_float(m.group(1)), to_float(m.group(2))
    if lat is None or lng is None:
        return None
    return (lat, lng) if place else (lat, round(lng + _CENTER_WEST, 6))


def resolve_short(url: str) -> Optional[str]:
    """Para onde o link curto do Google Maps redireciona (sem seguir; None se não redirecionar)."""
    r = session().get(url, headers=UA, timeout=HTTP_TIMEOUT, allow_redirects=False)
    return r.headers.get("Location")


def parse(tab_html: str, resolve: Callable[[str], Optional[str]], bbox=None) -> List[Camera]:
    """O HTML de uma aba -> radares, sem o limite. Fica de fora a linha sem código (título, cabeçalho) e a sem lugar."""
    out: List[Camera] = []
    for row in _ROW.findall(tab_html):
        code, short = _CODE.search(row), _SHORT.search(row)
        if code is None or short is None:
            continue
        try:
            p = point(resolve(short.group(0)) or "")
        except (requests.RequestException, OSError):   # um link que falha só tira aquele radar
            p = None
        if p is None or not in_br(*p) or not in_bbox(bbox, *p):
            print(f"[der_se] {code.group(1)}: o link não deu a coordenada")
            continue
        road = _ROAD.search(row)
        road_km = (("SE", int(road.group(1))), int(road.group(2)) + int(road.group(3) or 0) / 1000) if road else None
        out.append(Camera(round(p[0], 6), round(p[1], 6), CameraKind.FIXED, None, "DER-SE", True,
                          source_ref=("DER-SE", code.group(1)), road_km=road_km))
    return out


def with_old_limits(cams: List[Camera], old: List[Tuple[float, float, int]]) -> List[Camera]:
    """O limite da lista de novembro no radar que segue no lugar (a até SAME_M); com dois limites diferentes a essa
    distância, nenhum."""
    from dataclasses import replace
    out = []
    for c in cams:
        near = {kmh for lat, lng, kmh in old if haversine_m((c.lat, c.lng), (lat, lng)) <= SAME_M}
        out.append(replace(c, limit_kmh=near.pop()) if len(near) == 1 else c)
    return out


def old_limits() -> List[Tuple[float, float, int]]:
    with open(OLD_LIMITS, newline="", encoding="utf-8") as f:
        return [(float(r["lat"]), float(r["lng"]), int(r["limit_kmh"])) for r in csv.DictReader(f)]


def load(raw_dir: str, bbox: Optional[Tuple[float, float, float, float]] = None
         ) -> Tuple[List[Camera], List[Limit]]:
    sheet = current_sheet()
    cams: List[Camera] = []
    seen = set()
    for tab, gid in tabs(get_bytes(sheet).decode("utf-8", "replace")).items():
        read = parse(get_bytes(f"{sheet}/sheet?headers=false&gid={gid}").decode("utf-8", "replace"), resolve_short, bbox)
        if not read:
            raise RuntimeError(f"DER-SE: nenhum radar lido da aba {tab} de {sheet} (formato mudou?)")
        for c in read:
            if (c.lat, c.lng) not in seen:
                seen.add((c.lat, c.lng))
                cams.append(c)
    return with_old_limits(cams, old_limits()), []


def fetch(ctx: BuildContext) -> SourceData:
    """Contrato das fontes (datakit/context.py)."""
    return SourceData(*load(ctx.raw_dir))
