"""Extrato regional do OSM (Geofabrik) -> radares + limites.

Extrato inteiro da região baixado de uma vez e filtrado localmente com pyosmium (dispensa o
binário `osmium`). PBF do OSM entra, linhas mescláveis saem.

    from datakit.sources import osm_pbf
    pbf = osm_pbf.ensure_extract("centro-oeste", "data/raw")
    cams, lims = osm_pbf.load(pbf.path, bbox=uf_bbox("GO"))

O que captura:
  * nós  highway=speed_camera  ou  enforcement=*      -> Camera (FIXED/RED_LIGHT)
  * ways com maxspeed                                 -> Limit (geometria amostrada + RDP)
  * relações type=enforcement (wiki do OSM, Relation:enforcement): o radar fica no `device`, o
    aparelho; `from` é a placa de aviso, antes dele, e `to`, onde a fiscalização acaba:
      enforcement=maxspeed         -> FIXED, com o limite da relação se o nó não trouxer
      enforcement=traffic_signals  -> RED_LIGHT (avanço de sinal), se o aparelho não medir velocidade
      enforcement=average_speed    -> SECTION (radar de trecho), do from ao to
    Os membros costumam ser marcadores sem tag -> resolvidos numa 2ª passada por id.
"""
from __future__ import annotations

import functools
import hashlib
import os
import re
from dataclasses import dataclass, replace
from typing import Callable, Container, Dict, FrozenSet, Iterable, List, Optional, Sequence, Tuple, TypeVar
from urllib.error import HTTPError
from urllib.request import urlopen, Request

import osmium
import osmium.filter

from datakit.common.geo import angle_diff, bearing_deg
from datakit.common.infer import class_limit, is_yes, zone_limit
from datakit.common.lrs import _proj_seg
from datakit.common.model import to_dir
from datakit import limit_lines
from datakit.limit_lines import Piece, from_points, make_key
from datakit.common.direction import orient_to_hint
from datakit.common.spatial import lat_span_deg, lng_span_deg
from datakit.road_check import RoadCheck
from datakit.sources._http import HTTP_TIMEOUT, UA, get_text, with_retries
from datakit.street_check import Frontage, StreetCheck
from datakit.common import (
    Bump, Camera, CameraKind, Hazard, Limit, Struct, Toll,
    parse_maxspeed, in_bbox, haversine_m, rdp, sample_polyline,
)

T = TypeVar("T")

GEOFABRIK_BASE = "https://download.geofabrik.de/south-america/brazil"
# Desde 20/11/2026 os extratos regionais ficam em subpastas: <BASE>/<região>/<região>-latest.osm.pbf
# (o endereço antigo, <BASE>/<região>-latest.osm.pbf, responde 301 para o novo) e a listagem de
# cada região é <BASE>/<região>/. A listagem de <BASE>/ só traz o brazil-AAMMDD.
# Contorno do -latest (ver _with_dated_fallback): a listagem e o arquivo datado são pedidos com
# mais paciência que o resto (30 s, 60 s, 90 s entre as tentativas). Em 01/10/2026 a listagem
# da Geofabrik respondeu com erro por até 45 s, duas vezes no mesmo build, e as tentativas
# comuns (5 s e 10 s de espera) não bastaram.
FALLBACK_ATTEMPTS = 4
FALLBACK_WAIT_S = 30.0
# Quantos datados, do mais novo ao mais velho, o plano B tenta. Em 22/11/2026 o datado do dia
# aparecia na listagem mas respondia 404 o dia todo; o do dia anterior abria normal.
DATED_TRIES = 3
# Resposta definitiva: repetir não muda nada, então passa direto ao próximo arquivo.
GONE_CODES = (404, 410)
_LISTINGS: Dict[str, str] = {}   # listagem da pasta de cada região, lida uma vez por execução
SAMPLE_M = 0           # legado (sem reamostragem fixa; ver _limit_points). Mantido p/ index.sample_m
RDP_EPSILON_M = 15.0    # simplifica a geometria do way (Douglas-Peucker)
LIMIT_MAX_GAP_M = 1500.0  # só preenche vértices do RDP se ficarem mais longe que isso

# Limite estimado (estimated=1) para vias sem maxspeed — ver common/infer.py. Só a rede
# principal (autoestrada até terciária). `unclassified` (estrada rural, quase sempre de terra)
# ficou de fora: em Goiás eram 75% dos pontos estimados (135 mil km) e é onde 40/60 km/h mais
# se parece com chute. Ruas residenciais, de serviço e living_street também não entram.
_INFER_CLASSES = {
    "motorway", "motorway_link", "trunk", "trunk_link", "primary", "primary_link",
    "secondary", "secondary_link", "tertiary", "tertiary_link",
}
_MAIN_ROADS = {"trunk", "primary", "secondary"}
_URBAN_WEIGHT = {"residential": 2, "living_street": 2, "tertiary": 2, "tertiary_link": 2, "service": 1}
ESTIMATE_STEP_M = 500.0
URBAN_CELL_DEG = 0.002
URBAN_THRESHOLD = 8

# Sentido dos radares que só têm o sentido nominal (heading_hint) ou nenhum ("*"): pela posição
# do radar sobre uma pista de mão única do OSM (ver resolve_probes).
PROBE_M = 40.0
_PROBE_CELL = 0.002
CONFLICT_M = 6.0
# True: só publica o sentido confirmado pela posição (radar claramente sobre pista de mão única).
# O sentido nominal de SP erra em ~13% dos casos que a posição consegue conferir, e em via de
# mão dupla nada confere; sentido errado faz o radar sumir para quem passa, sentido vazio só
# avisa nos dois sentidos. False volta a aceitar o nominal em via de mão dupla.
POSITION_CONFIRMS = True

# O `direction` dos radares do OSM NÃO entra no Pardal: medido nas BRs (radar a > 15 m do eixo
# do SNV), o lado da pista confirma o sentido em só 38% dos 88 casos (DNIT 97%, ANTT 89%), e a
# menos de 40 m de um radar oficial com sentido, 1 em cada 3 aponta o contrário. Muitos
# mapeadores marcam para onde a câmera olha, não o sentido do trânsito. Ver FONTES.md.
USE_OSM_DIRECTION = False

# Limite SINALIZADO: qualquer via drivable com maxspeed explícito é dado real, incluindo
# rua local. O estimado por classe fica só na rede principal (_INFER_CLASSES, acima).
_LIMIT_CLASSES = {
    "motorway", "motorway_link", "trunk", "trunk_link",
    "primary", "primary_link", "secondary", "secondary_link",
    "tertiary", "tertiary_link",
    "unclassified", "residential", "living_street", "service", "road",
}


@dataclass(frozen=True)
class Extract:
    path: str
    region: str
    file_date: str   # Last-Modified da Geofabrik
    sha256: str
    bytes: int


def ensure_extract(region: str, raw_dir: str, refresh: bool = True) -> Extract:
    """<region>-latest.osm.pbf em raw_dir, na versão atual da Geofabrik: com refresh, pergunta
    a data da versão publicada (HEAD) e baixa de novo se for mais nova que a guardada. Sem
    refresh (build --osm-local), usa o arquivo guardado se existir. Se a consulta ou o download
    da versão nova falharem, usa o guardado e avisa (failures.warn, com a data dele): fica como
    estava. Consulta e download caem para os arquivos datados quando o -latest falha (ver
    _with_dated_fallback). Sem arquivo guardado, a falha do download sobe. O nome do arquivo
    guardado e o do .last-modified não dependem da pasta da Geofabrik: o cache do Actions os
    reconhece pelo nome."""
    os.makedirs(raw_dir, exist_ok=True)
    path = os.path.join(raw_dir, f"{region}-latest.osm.pbf")
    stamp = os.path.join(raw_dir, f"{region}.last-modified")
    url = f"{GEOFABRIK_BASE}/{region}/{region}-latest.osm.pbf"
    download = not os.path.exists(path)
    if not download and refresh:
        try:
            remote, url = _with_dated_fallback(region, url, _remote_last_modified)
            download = needs_update(_read_or(stamp, ""), remote)
            if not download:
                print(f"[osm_pbf] {region}: versão guardada é a atual ({remote})")
        except Exception as e:  # noqa: BLE001
            from datakit import failures
            failures.warn(f"OSM {region}", f"conferir a versão falhou ({type(e).__name__}); "
                                           f"usado o arquivo guardado ({_read_or(stamp, 'sem data')})",
                          copy_date=_stamp_day(_read_or(stamp, "")), reason=f"conferir a versão falhou ({type(e).__name__})")
    if download:
        print(f"[osm_pbf] baixando {url}")
        try:
            last_mod, _ = _with_dated_fallback(region, url, lambda u: _download(u, path))
        except Exception as e:  # noqa: BLE001
            if not os.path.exists(path):
                raise
            from datakit import failures
            failures.warn(f"OSM {region}", f"baixar a versão nova falhou ({type(e).__name__}); "
                                           f"usado o arquivo guardado ({_read_or(stamp, 'sem data')})",
                          copy_date=_stamp_day(_read_or(stamp, "")), reason=f"baixar a versão nova falhou ({type(e).__name__})")
        else:
            with open(stamp, "w") as m:
                m.write(last_mod)
    last_mod = _read_or(stamp, "")
    return Extract(
        path=path, region=region, file_date=last_mod,
        sha256=_sha256(path), bytes=os.path.getsize(path),
    )


def _status(e: BaseException) -> Optional[int]:
    """Código HTTP do erro, venha ele do requests (HEAD, listagem) ou do urllib (download)."""
    if isinstance(e, HTTPError):
        return e.code
    response = getattr(e, "response", None)
    return getattr(response, "status_code", None)


class _Gone(Exception):
    """404/410: resposta definitiva. Fora de OSError de propósito, para o with_retries não
    esperar por ela."""

    def __init__(self, original: BaseException):
        super().__init__(str(original))
        self.original = original


def _patient(fn: Callable[[], T], url: str, **kw) -> T:
    """with_retries que não gasta espera com 404/410 (urllib relata HTTPError como OSError, que
    o with_retries tem por transitório). O erro que sobe é o original."""
    def once() -> T:
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            if _status(e) in GONE_CODES:
                raise _Gone(e) from e
            raise
    try:
        return with_retries(once, url, **kw)
    except _Gone as g:
        raise g.original from None


def _with_dated_fallback(region: str, url: str, fn: Callable[[str], T]) -> Tuple[T, str]:
    """fn(url) e a URL que respondeu. O <region>-latest.osm.pbf é só um redirecionamento para o
    <region>-AAMMDD.osm.pbf do dia, e já ficou em laço (301 para si mesmo, só no sudeste, em
    setembro de 2026); em 22/11/2026, com os extratos já em subpastas, o datado do dia ficou em
    404 enquanto o do dia anterior abria. Se o -latest falhar, tenta os datados da listagem da
    região, do mais novo ao mais velho, no máximo DATED_TRIES, e para no primeiro que responder:
    é o mesmo arquivo, com um dia a menos, então vira aviso e não falha. 404/410 passa ao
    próximo sem esperar; erro de conexão, 5xx e tempo esgotado repetem com paciência. Sem
    listagem, sobe o erro do -latest; se todos os datados falharem, o do mais novo."""
    try:
        return _patient(lambda: fn(url), url), url
    except Exception as e:  # noqa: BLE001 — decide abaixo se há por onde contornar
        if not url.endswith("-latest.osm.pbf"):
            raise
        try:
            candidates = _dated_urls(region)[:DATED_TRIES]
        except Exception as listing_error:  # noqa: BLE001
            print(f"[osm_pbf] {region}: listagem da Geofabrik também falhou ({type(listing_error).__name__})")
            raise e from listing_error
        skipped: List[str] = []
        first_error: Optional[Exception] = None
        for dated in candidates:
            name = dated.rsplit("/", 1)[-1]
            try:
                result = _patient(functools.partial(fn, dated), dated, attempts=FALLBACK_ATTEMPTS, wait_s=FALLBACK_WAIT_S)
            except Exception as dated_error:  # noqa: BLE001
                print(f"[osm_pbf] {region}: {name} falhou ({type(dated_error).__name__}"
                      f"{'' if _status(dated_error) is None else f' {_status(dated_error)}'})")
                first_error = first_error or dated_error
                skipped.append(name)
                continue
            from datakit import failures
            note = f"; pulado {', '.join(skipped)}" if skipped else ""
            failures.warn(f"OSM {region}", f"-latest falhou ({type(e).__name__}); usado {name}{note}")
            return result, dated
        if first_error is None:
            raise e
        raise first_error from e


def _listing(region: str) -> str:
    """Listagem da pasta da região na Geofabrik. Uma leitura boa por região serve ao build inteiro
    (a consulta e o download da mesma região usam a mesma)."""
    if region not in _LISTINGS:
        url = f"{GEOFABRIK_BASE}/{region}/"
        _LISTINGS[region] = with_retries(lambda: get_text(url), url,
                                         attempts=FALLBACK_ATTEMPTS, wait_s=FALLBACK_WAIT_S)
    return _LISTINGS[region]


def _dated_urls(region: str) -> List[str]:
    """URLs dos <region>-AAMMDD.osm.pbf da listagem da pasta da região, do mais novo ao mais
    velho."""
    listing = _listing(region)
    dates = sorted(set(re.findall(rf"(?<![\w-]){re.escape(region)}-(\d{{6}})\.osm\.pbf(?![\w.])", listing)),
                   reverse=True)
    if not dates:
        raise RuntimeError(f"nenhum {region}-AAMMDD.osm.pbf na listagem da Geofabrik")
    return [f"{GEOFABRIK_BASE}/{region}/{region}-{d}.osm.pbf" for d in dates]


# traffic_calming do OSM que faz a moto pular -> tipo no lombadas.csv. chicane, choker, island, painted_table e o resto
# estreitam ou desviam a via, sem degrau: ficam de fora. "yes" (sem tipo) entra, quase sempre é lombada.
BUMP_KINDS = {
    "bump": "BUMP",                 # lombada curta (quebra-molas)
    "hump": "HUMP",                 # lombada longa
    "table": "TABLE",               # faixa elevada / plataforma
    "cushion": "CUSHION",           # almofada (lombada com vãos)
    "rumble_strip": "RUMBLE_STRIP", # sonorizador
    "yes": "UNSPECIFIED",
}


def load_tolls(pbf_path: str, bbox: Optional[Tuple[float, float, float, float]] = None) -> List[Toll]:
    """Pedágios do extrato: nós barrier=toll_booth (cabine, PLAZA) e highway=toll_gantry (pórtico, FREE_FLOW), com o
    nome quando há. `bbox` = (lat mín., lng mín., lat máx., lng máx.)."""
    tolls: List[Toll] = []
    fp = (osmium.FileProcessor(pbf_path)
          .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
          .with_filter(osmium.filter.TagFilter(("barrier", "toll_booth"), ("highway", "toll_gantry"))))
    for o in fp:
        loc = o.location
        if not loc.valid() or (bbox is not None and not in_bbox(bbox, loc.lat, loc.lon)):
            continue
        kind = "FREE_FLOW" if o.tags.get("highway") == "toll_gantry" else "PLAZA"
        tolls.append(Toll(loc.lat, loc.lon, kind, (o.tags.get("name") or "").strip(), "OSM",
                          source_ref=("OSM", f"node/{o.id}")))
    return tolls


def load_bumps(pbf_path: str, bbox: Optional[Tuple[float, float, float, float]] = None) -> List[Bump]:
    """Lombadas e quebra-molas do extrato (uma passada só com traffic_calming). Nó vira o ponto; via (a faixa
    elevada desenhada como linha) vira o seu nó do meio. `bbox` = (lat mín., lng mín., lat máx., lng máx.)."""
    bumps: List[Bump] = []
    fp = (osmium.FileProcessor(pbf_path)
          .with_locations()
          .with_filter(osmium.filter.KeyFilter("traffic_calming")))
    for o in fp:
        kind = BUMP_KINDS.get(o.tags.get("traffic_calming") or "")
        if kind is None:
            continue
        if o.is_node():
            loc, ref = o.location, f"node/{o.id}"
        elif o.is_way() and len(o.nodes) > 0:
            loc, ref = o.nodes[len(o.nodes) // 2].location, f"way/{o.id}"
        else:
            continue
        if not loc.valid():
            continue
        if bbox is not None and not in_bbox(bbox, loc.lat, loc.lon):
            continue
        bumps.append(Bump(loc.lat, loc.lon, kind, source_ref=("OSM", ref)))
    return bumps


# hazard=* do OSM -> tipo no pontos_atencao.csv (os valores da wiki e as variantes usadas no Brasil). O que não está
# aqui e não é "no" vira HAZARD (perigo sinalizado sem tipo próprio: pista escorregadia, neblina, alagamento...).
HAZARD_KINDS = {
    "animal_crossing": "ANIMAL_CROSSING", "cattle": "ANIMAL_CROSSING", "deer": "ANIMAL_CROSSING",
    "horses": "ANIMAL_CROSSING", "horse": "ANIMAL_CROSSING", "frog_crossing": "ANIMAL_CROSSING",
    "curve": "CURVE", "curves": "CURVE", "dangerous_curve": "CURVE", "turn": "CURVE", "turns": "CURVE",
    "dangerous_junction": "DANGEROUS_JUNCTION", "junction": "DANGEROUS_JUNCTION", "intersection": "DANGEROUS_JUNCTION",
    "school_zone": "SCHOOL_ZONE", "school": "SCHOOL_ZONE", "children": "SCHOOL_ZONE",
    "falling_rocks": "FALLING_ROCKS", "landslide": "FALLING_ROCKS", "landslides": "FALLING_ROCKS",
    "rockfall": "FALLING_ROCKS",
}
_NOT_A_HAZARD = {"no", "none", "0"}


def hazard_kind(tags) -> Optional[str]:
    """Tipo do ponto de atenção pelas etiquetas do OSM, ou None. Passagem de nível (railway=level_crossing: rua
    cruzando trilho), painel de velocidade (highway=speed_display) e hazard=* (HAZARD_KINDS)."""
    if tags.get("railway") == "level_crossing":
        return "LEVEL_CROSSING"
    if tags.get("highway") == "speed_display":
        return "SPEED_DISPLAY"
    value = (tags.get("hazard") or "").strip().lower()
    if not value or value in _NOT_A_HAZARD:
        return None
    first = value.split(";")[0].strip()
    return HAZARD_KINDS.get(first, "HAZARD")


def load_hazards(pbf_path: str, bbox: Optional[Tuple[float, float, float, float]] = None) -> List[Hazard]:
    """Pontos de atenção do extrato (hazard_kind). Nó vira o ponto; via com hazard=* (um trecho de curvas, uma
    área escolar desenhada como linha) vira o seu nó do meio, como nas lombadas. `bbox` = (lat mín., lng mín.,
    lat máx., lng máx.)."""
    out: List[Hazard] = []

    def keep(kind: Optional[str], loc, ref: str) -> None:
        if kind is not None and loc.valid() and (bbox is None or in_bbox(bbox, loc.lat, loc.lon)):
            out.append(Hazard(loc.lat, loc.lon, kind, source_ref=("OSM", ref)))

    # nós: uma passada sem índice de posições (o nó já traz a dele)
    nodes = (osmium.FileProcessor(pbf_path)
             .with_filter(osmium.filter.EntityFilter(osmium.osm.NODE))
             .with_filter(osmium.filter.KeyFilter("hazard", "railway", "highway")))
    for o in nodes:
        keep(hazard_kind(o.tags), o.location, f"node/{o.id}")
    # vias com hazard=*: o nó do meio, com o índice de posições
    ways = (osmium.FileProcessor(pbf_path)
            .with_locations()
            .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
            .with_filter(osmium.filter.KeyFilter("hazard")))
    for o in ways:
        if len(o.nodes) > 0:
            keep(hazard_kind(o.tags), o.nodes[len(o.nodes) // 2].location, f"way/{o.id}")
    return out


def load(pbf_path: str, bbox: Optional[Tuple[float, float, float, float]] = None,
         probes: Optional[List[Camera]] = None, probe_out: Optional[Dict] = None,
         lines_out: Optional[List[Piece]] = None, streets: Optional[StreetCheck] = None,
         roads: Optional[RoadCheck] = None, doors: Optional[Frontage] = None
         ) -> Tuple[List[Camera], List[Limit], List[Struct]]:
    """probes: radares de outras fontes com heading_hint; para cada um que casar com uma via,
    probe_out[(lat, lng, hint)] = rumo do trânsito (graus). lines_out: recebe uma `Piece` por via com limite
    (sinalizado ou estimado), na mesma passada dos pontos (line_specs); quem chama junta e corta os trechos
    (datakit/limit_lines.py). streets, roads e doors: veem cada via, para achar os pontos longe da rua, ou da rodovia, que a
    fonte cita, e o lugar da rua em frente a cada casa."""
    probe_grid = _probe_grid(probes or [])
    probe_found: Dict[Tuple[float, float, str], List[Tuple[float, float, bool]]] = {}
    fb: Dict[int, Tuple[int, bool]] = {}   # nid do radar 'forward'/'backward' -> (índice, forward?)
    cams: List[Camera] = []
    lims: List[Limit] = []
    structs: List[Struct] = []
    node_pt: dict = {}            # nid -> (lat,lng) de todo nó tagueado (resolve membros de relação)
    cam_idx_by_nid: dict = {}     # nid -> índice em cams (o aparelho da relação que já saiu como nó)
    enf_rels: List[_Enforcement] = []
    wanted: set = set()           # nids de from/to/device p/ resolver coords na 2ª passada
    urban: dict = {}              # célula da grade -> peso das ruas em volta (ver _is_urban)
    pending_main: list = []       # (highway, verts, pts) de tronco/primária/secundária sem lit
    pending_lines: list = []      # (highway, pts, via) das linhas que esperam a estimativa urbana/rural

    fp = (osmium.FileProcessor(pbf_path)
          .with_locations()
          .with_filter(osmium.filter.KeyFilter("highway", "enforcement", "maxspeed")))

    for o in fp:
        tags = o.tags
        if o.is_node():
            if not (tags.get("highway") == "speed_camera" or "enforcement" in tags):
                continue
            loc = o.location
            if not loc.valid():
                continue
            lat, lng = loc.lat, loc.lon
            node_pt[o.id] = (lat, lng)
            if not in_bbox(bbox, lat, lng):
                continue
            kind = _kind(tags)
            if kind is None:
                continue
            cam_idx_by_nid[o.id] = len(cams)
            dv = (tags.get("direction") or "").strip().lower()
            if USE_OSM_DIRECTION and dv in ("forward", "backward"):
                fb[o.id] = (len(cams), dv == "forward")
            cams.append(Camera(
                lat=lat, lng=lng, kind=kind, limit_kmh=_cam_limit(tags),
                source="OSM", active=tags.get("disused") != "yes" and tags.get("abandoned") != "yes",
                direction_deg=_cam_direction(tags) if USE_OSM_DIRECTION else None,
                source_ref=("OSM", f"node/{o.id}"),
            ))
        elif o.is_way():
            hw = tags.get("highway")
            if hw not in _LIMIT_CLASSES:
                continue
            if fb:
                _apply_way_direction(o, fb, cams)
            pts = [(n.location.lat, n.location.lon) for n in o.nodes if n.location.valid()]
            if len(pts) < 2:
                continue
            if streets is not None:
                streets.way(tags, pts)
            if roads is not None:
                roads.way(tags, pts)
            if doors is not None:
                doors.way(tags, pts)
            if probe_grid and hw in _INFER_CLASSES:
                ow = tags.get("oneway", "")
                if ow == "-1":
                    _probe_way(probe_grid, pts[::-1], True, probe_found)
                else:
                    _probe_way(probe_grid, pts, ow in ("yes", "true", "1"), probe_found)
            verts = rdp(pts, RDP_EPSILON_M)

            # ponte / túnel (aviso de viaduto/subpassagem, agora offline)
            struct_kind = _struct_kind(tags)
            if struct_kind is not None:
                a, b = pts[0], pts[-1]
                if in_bbox(bbox, a[0], a[1]) or in_bbox(bbox, b[0], b[1]):
                    structs.append(Struct(a[0], a[1], b[0], b[1], struct_kind, source_ref=("OSM", f"way/{o.id}")))

            w = _URBAN_WEIGHT.get(hw)
            if w:
                for cell in {_cell(lat, lng) for lat, lng in pts}:
                    urban[cell] = urban.get(cell, 0) + w

            if lines_out is not None:
                way_line = _way_line(o, tags, hw, bbox)
                if way_line is not None:
                    est = _line_estimate(tags, hw, way_line, lines_out)
                    if est is _PENDING:
                        pending_lines.append((hw, pts, way_line))

            lim = parse_maxspeed(tags.get("maxspeed")) if "maxspeed" in tags else None
            fw, bw = _side_limit(tags, "forward", lim), _side_limit(tags, "backward", lim)
            if fw != bw:
                # limite diferente em cada sentido (maxspeed:forward/backward): um ponto por
                # sentido, com o rumo do trânsito. Com um sentido só sinalizado e sem maxspeed,
                # o outro fica com a estimativa de sempre (abaixo).
                for kmh, reverse in ((fw, False), (bw, True)):
                    if kmh is not None:
                        _emit_directed(lims, verts, bbox, kmh, reverse)
                if fw is not None and bw is not None:
                    continue
            elif fw is not None:
                _emit(lims, verts, bbox, Limit(0, 0, fw, "OSM"))
                continue
            zone = _zone_limit(tags)
            if zone is not None:
                _emit(lims, verts, bbox, Limit(0, 0, zone[0], "OSM:zone", True, zone[1]))
            elif hw in _INFER_CLASSES:
                if hw in _MAIN_ROADS and not tags.get("lit"):
                    pending_main.append((hw, verts, pts))   # urbano ou rural: decide no fim
                else:
                    est = class_limit(hw, is_yes(tags.get("lit")))
                    if est is not None:
                        _emit(lims, verts, bbox, Limit(0, 0, est[0], "OSM:class", True, est[1]))
        elif o.is_relation():
            if tags.get("type") != "enforcement":
                continue
            what = _values(tags.get("enforcement"))
            if not what & (_SPEED | _RED_LIGHT | _SECTION):
                continue
            nodes: Dict[str, List[int]] = {}
            for m in o.members:
                if m.type == "n":
                    nodes.setdefault(m.role, []).append(m.ref)
            rel = _Enforcement(what, tuple(nodes.get("device", ())), next(iter(nodes.get("from", ())), None),
                               next(iter(nodes.get("to", ())), None), _cam_limit(tags))
            wanted.update(n for n in (*rel.devices, rel.start, rel.end) if n is not None)
            enf_rels.append(rel)

    # 2ª passada: os nós from/to costumam ser marcadores sem tag -> não passaram no
    # KeyFilter. Resolve as coordenadas que faltam por id.
    for hw, verts, pts in pending_main:
        est = class_limit(hw, _is_urban(pts, urban))
        if est is not None:
            _emit(lims, verts, bbox, Limit(0, 0, est[0], "OSM:class", True, est[1]))

    if lines_out is not None:
        for hw, pts, way_line in pending_lines:
            _add_lines(lines_out, way_line, class_limit(hw, _is_urban(pts, urban)), "OSM:class")

    missing = wanted - node_pt.keys()
    if missing:
        idf = osmium.filter.IdFilter(missing)
        idf.enable_for(osmium.osm.osm_entity_bits.NODE)
        for o in osmium.FileProcessor(pbf_path).with_filter(idf):
            if o.is_node() and o.location.valid() and not _retired(o.tags):
                node_pt[o.id] = (o.location.lat, o.location.lon)

    _apply_enforcement_relations(enf_rels, node_pt, cam_idx_by_nid, cams, bbox)
    if probe_out is not None:
        probe_out.update(resolve_probes(probe_found))
    return cams, lims, structs


def _probe_grid(probes: List[Camera]) -> Dict[Tuple[int, int], List[Tuple[float, float, str]]]:
    grid: Dict[Tuple[int, int], List[Tuple[float, float, str]]] = {}
    for c in probes:
        if c.heading_hint:
            grid.setdefault((int(c.lat // _PROBE_CELL), int(c.lng // _PROBE_CELL)), []).append(
                (c.lat, c.lng, c.heading_hint))
    return grid


def _probe_way(grid, pts, oneway: bool, found) -> None:
    """Guarda, para cada radar-sonda, os trechos de via a até PROBE_M:
    found[(lat, lng, hint)] += (distância, rumo do trecho, mão única?)."""
    my = lat_span_deg(PROBE_M)
    for a, b in zip(pts, pts[1:]):
        mx = lng_span_deg(PROBE_M, max(abs(a[0]), abs(b[0])))
        y0, y1 = int((min(a[0], b[0]) - my) // _PROBE_CELL), int((max(a[0], b[0]) + my) // _PROBE_CELL)
        x0, x1 = int((min(a[1], b[1]) - mx) // _PROBE_CELL), int((max(a[1], b[1]) + mx) // _PROBE_CELL)
        brg = None
        for cy in range(y0, y1 + 1):
            for cx in range(x0, x1 + 1):
                for lat, lng, hint in grid.get((cy, cx), ()):
                    _, d = _proj_seg((lat, lng), a, b)
                    if d > PROBE_M:
                        continue
                    if brg is None:
                        brg = bearing_deg(a, b)
                    found.setdefault((lat, lng, hint), []).append((d, brg, oneway))


def resolve_probes(found, position_confirms: bool = POSITION_CONFIRMS) -> Dict[Tuple[float, float, str], float]:
    """Rumo de cada sonda.

    Radar claramente sobre uma pista de mão única (a mais perto é de mão única e a do sentido
    oposto fica CONFLICT_M ou mais longe): o sentido é o da pista. Com sentido nominal, só se
    não contrariar; se contrariar, fica sem sentido (não dá para saber se erra a posição ou o
    nominal). Com hint "*" (fonte sem sentido, ex. CET com par de lugares), vale a pista.
    Medido em SP: 87% (DER-SP/Artesp) e 93% (CET) dos radares sobre pista de mão única
    inequívoca concordavam com o nominal.

    Em via de mão dupla ou com as duas pistas coladas, só com position_confirms=False: a
    orientação da via mais perto que combine com o nominal."""
    out = {}
    for key, segs in found.items():
        hint = key[2]
        segs = sorted(segs)
        d0, b0, ow0 = segs[0]
        if ow0:
            opposite = [s for s in segs[1:] if s[2] and angle_diff(s[1], b0) > 120]
            if not opposite or opposite[0][0] - d0 >= CONFLICT_M:
                if hint == "*" or orient_to_hint(b0, True, hint) is not None:
                    out[key] = b0
                continue
        if hint == "*" or position_confirms:
            continue
        for _d, b, ow in segs:
            oriented = orient_to_hint(b, ow, hint)
            if oriented is not None:
                out[key] = oriented
                break
    return out


def _apply_way_direction(way, fb, cams) -> None:
    """Radar com direction=forward/backward num nó do way: o rumo do way naquele nó."""
    nodes = list(way.nodes)
    for i, n in enumerate(nodes):
        hit = fb.get(n.ref)
        if hit is None:
            continue
        a, b = nodes[max(0, i - 1)], nodes[min(len(nodes) - 1, i + 1)]
        if a is b or not (a.location.valid() and b.location.valid()):
            continue
        brg = bearing_deg((a.location.lat, a.location.lon), (b.location.lat, b.location.lon))
        idx, forward = hit
        cams[idx] = replace(cams[idx], direction_deg=int(round(brg if forward else brg + 180.0)) % 360)
        del fb[n.ref]


def _emit(lims, verts, bbox, proto: Limit) -> None:
    """Pontos de limite ao longo do way, com o valor/fonte/flag de proto. Estimado não muda
    ao longo do way, então vai um ponto a cada ESTIMATE_STEP_M em vez de um por vértice
    (estrada de terra sinuosa geraria dez vezes mais pontos para o mesmo valor)."""
    pts = sample_polyline(verts, ESTIMATE_STEP_M) if proto.estimated else _limit_points(verts, LIMIT_MAX_GAP_M)
    for lat, lng in pts:
        if in_bbox(bbox, lat, lng):
            lims.append(Limit(lat, lng, proto.limit_kmh, proto.source, proto.estimated, proto.low_kmh))


def _side_limit(tags, side: str, default: Optional[int]) -> Optional[int]:
    """maxspeed:<side> (forward = sentido do desenho do way); sem a tag, o maxspeed da via."""
    v = parse_maxspeed(tags.get(f"maxspeed:{side}")) if f"maxspeed:{side}" in tags else None
    return v if v is not None else default


def _emit_directed(lims, verts, bbox, kmh: int, reverse: bool) -> None:
    """Pontos de limite de um sentido só (placa de um lado da via): direction_deg = rumo de cada
    trecho do way (o contrário, se reverse). Mesmos pontos de _limit_points."""
    for i, (a, b) in enumerate(zip(verts, verts[1:])):
        d = to_dir(bearing_deg(a, b) + (180.0 if reverse else 0.0))
        pts = _limit_points([a, b], LIMIT_MAX_GAP_M)
        for lat, lng in (pts if i == 0 else pts[1:]):   # o vértice a já saiu no trecho anterior
            if in_bbox(bbox, lat, lng):
                lims.append(Limit(lat, lng, kmh, "OSM", direction_deg=d))


# ── limites como trechos (limites_trechos.csv) ───────────────────────────────

_PENDING = object()   # a estimativa da via depende de a região em volta ser urbana (decide no fim da leitura)


def oneway_of(tags) -> int:
    """Mão única em relação ao desenho da via: 1 (o trânsito segue o desenho), -1 (contra o desenho), 0 (mão dupla).
    Além de oneway=*, o OSM sobreentende mão única na autoestrada e na rotatória."""
    v = (tags.get("oneway") or "").strip().lower()
    if v in ("yes", "true", "1"):
        return 1
    if v in ("-1", "reverse"):
        return -1
    if v in ("no", "false", "0"):
        return 0
    if tags.get("highway") == "motorway" or (tags.get("junction") or "") in ("roundabout", "circular"):
        return 1
    return 0


@dataclass
class _WayLine:
    """Uma via do OSM a caminho do limites_trechos.csv: pontas, geometria simplificada e o que falta decidir."""
    first: int
    last: int
    points: List[Tuple[float, float]]
    highway: str
    oneway: int
    signed: List[Tuple[int, bool, bool]]     # (km/h, contra o desenho?, vale a um sentido só?)
    missing: List[Tuple[bool, bool]]         # sentidos sem limite sinalizado, a estimar: (contra o desenho?, um sentido?)


def line_specs(tags, ow: int) -> Tuple[List[Tuple[int, bool, bool]], List[Tuple[bool, bool]]]:
    """(limites sinalizados, sentidos sem limite) de uma via, cada um como (km/h, contra o desenho?, um sentido só?).

    Mão única: só o sentido do trânsito conta (maxspeed:forward numa via oneway=-1 não vale a ninguém). Mão dupla:
    maxspeed:forward/backward iguais ou ausentes viram um limite para os dois sentidos; diferentes, um limite por
    sentido, e o sentido sem valor fica a estimar (também com um sentido só). Os pontos do limites.csv fazem o mesmo
    por sentido, mas sem o corte da mão única."""
    lim = parse_maxspeed(tags.get("maxspeed")) if "maxspeed" in tags else None
    fw, bw = _side_limit(tags, "forward", lim), _side_limit(tags, "backward", lim)
    if ow != 0:
        v = fw if ow == 1 else bw
        reverse = ow == -1
        return ([(v, reverse, False)], []) if v is not None else ([], [(reverse, False)])
    if fw == bw:
        return ([(fw, False, False)], []) if fw is not None else ([], [(False, False)])
    signed = [(v, reverse, True) for v, reverse in ((fw, False), (bw, True)) if v is not None]
    missing = [(reverse, True) for v, reverse in ((fw, False), (bw, True)) if v is None]
    return signed, missing


def _way_line(o, tags, hw: str, bbox) -> Optional[_WayLine]:
    nodes = [n for n in o.nodes if n.location.valid()]
    if len(nodes) < 2:
        return None
    pts = [(n.location.lat, n.location.lon) for n in nodes]
    if bbox is not None and not any(in_bbox(bbox, lat, lng) for lat, lng in pts):
        return None
    ow = oneway_of(tags)
    signed, missing = line_specs(tags, ow)
    if not signed and not missing:
        return None
    return _WayLine(nodes[0].ref, nodes[-1].ref, limit_lines.simplified(pts), hw, ow, signed, missing)


def _line_estimate(tags, hw: str, way: _WayLine, out: List[Piece]):
    """Põe a via em `out`: os limites sinalizados e, nos sentidos sem valor, a estimativa (zona marcada sem número,
    senão a classe da via, a mesma regra dos pontos). Via de tronco/primária/secundária sem `lit` espera o fim da
    leitura (_PENDING)."""
    _add_lines(out, way, None, "")
    if not way.missing:
        return None
    zone = _zone_limit(tags)
    if zone is not None:
        _add_lines(out, way, zone, "OSM:zone")
        return None
    if hw not in _INFER_CLASSES:
        return None
    if hw in _MAIN_ROADS and not tags.get("lit"):
        return _PENDING
    _add_lines(out, way, class_limit(hw, is_yes(tags.get("lit"))), "OSM:class")
    return None


def _add_lines(out: List[Piece], way: _WayLine, estimate: Optional[Tuple[int, int]], source: str) -> None:
    """Sem `estimate`: os limites sinalizados da via. Com ele: os sentidos sem limite, com (típico, lado baixo)."""
    if estimate is None and source:
        return   # estimativa que não existe para a classe
    oneway = way.oneway != 0
    todo = ([(kmh, rev, one, False, None, "OSM") for kmh, rev, one in way.signed] if estimate is None else
            [(estimate[0], rev, one, True, estimate[1], source) for rev, one in way.missing])
    for kmh, reverse, directional, estimated, low, src in todo:
        pts = way.points[::-1] if reverse else way.points
        start, end = (way.last, way.first) if reverse else (way.first, way.last)
        piece = from_points(pts, make_key(kmh, src, estimated, low, directional, way.highway, oneway), start, end,
                            epsilon_m=0)
        if piece is not None:
            out.append(piece)


def _cell(lat: float, lng: float) -> int:
    return int((lat + 90) // URBAN_CELL_DEG) * 1_000_003 + int((lng + 180) // URBAN_CELL_DEG)


def _is_urban(pts, urban: dict) -> bool:
    """Tronco/primária/secundária sem `lit` passando no meio de ruas = avenida (urbana).
    Ruas residenciais/terciárias em volta pesam 2 e as de serviço 1, numa
    grade mais grossa para caber o país inteiro na memória: soma das células vizinhas (3x3) de
    qualquer nó do way >= URBAN_THRESHOLD. Cada way conta uma vez por célula que toca."""
    for lat, lng in pts:
        cy, cx = int((lat + 90) // URBAN_CELL_DEG), int((lng + 180) // URBAN_CELL_DEG)
        total = 0
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                total += urban.get((cy + dy) * 1_000_003 + (cx + dx), 0)
        if total >= URBAN_THRESHOLD:
            return True
    return False


def _limit_points(verts, max_gap):
    """Emite os vértices do RDP; só insere pontos entre dois vértices se o vão for maior
    que max_gap (garante uma âncora a cada ~1,5 km numa reta longa, sem reamostrar tudo)."""
    if len(verts) < 2:
        return list(verts)
    out = [verts[0]]
    for a, b in zip(verts, verts[1:]):
        d = haversine_m(a, b)
        if d > max_gap:
            n = int(d // max_gap)
            for k in range(1, n + 1):
                t = k / (n + 1)
                out.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
        out.append(b)
    return out


@dataclass(frozen=True)
class _Enforcement:
    """Uma relação type=enforcement: o que ela fiscaliza e os ids dos nós dela."""
    what: FrozenSet[str]
    devices: Tuple[int, ...]    # os aparelhos (`device`)
    start: Optional[int]        # `from`: a placa de aviso; no radar de trecho, a primeira medição
    end: Optional[int]          # `to`: onde a fiscalização acaba; no radar de trecho, a segunda medição
    limit_kmh: Optional[int]


# Os valores de enforcement=* que viram radar; os outros (access, maxweight, maxheight, toll...) não medem velocidade
# nem avanço de sinal. "red_light" e "red_light_camera" não são da documentação, mas aparecem nos nós do Brasil.
_SPEED = frozenset(("maxspeed",))
_RED_LIGHT = frozenset(("traffic_signals", "red_light", "red_light_camera"))
_SECTION = frozenset(("average_speed",))


def _values(text: Optional[str]) -> FrozenSet[str]:
    """Os valores de uma tag com vários, separados por ponto e vírgula."""
    return frozenset(v.strip() for v in (text or "").split(";") if v.strip())


def _retired(tags) -> bool:
    """O nó diz que o radar dali saiu (disused:highway=speed_camera e parecidos)."""
    return any(t.k.endswith(":highway") and t.v == "speed_camera" for t in tags)


def _radar_nodes(r: _Enforcement, cameras: Container[int]) -> Sequence[int]:
    """Os nós onde fica o radar da relação: os aparelhos. Se nenhum deles está marcado como radar e uma das pontas está, é
    ela; sem aparelho, a ponta onde a fiscalização acaba (ou, sem essa, a placa)."""
    ends = [n for n in (r.end, r.start) if n is not None]
    if not any(n in cameras for n in r.devices):
        marked = [n for n in ends if n in cameras]
        if marked:
            return marked[:1]
    return r.devices or ends[:1]


def _apply_enforcement_relations(rels: Iterable[_Enforcement], node_pt, cam_idx_by_nid, cams, bbox) -> None:
    """Põe em `cams` o que as relações dizem: um radar por aparelho, na posição dele. O mesmo aparelho costuma estar em
    duas relações (velocidade e avanço de sinal, ou uma por sentido), e o que mede velocidade é FIXED mesmo que também
    pegue o avanço.

    Até 27/12/2026 o radar saía no `from`, como SECTION: eram 445 "radares de trecho" de 1 a 693 m, e em 176 deles o
    aparelho já estava no arquivo, então o mesmo radar avisava duas vezes. Nenhuma relação do Brasil é average_speed."""
    found: Dict[int, Tuple[bool, Optional[int]]] = {}    # nó do radar -> (mede velocidade?, limite)
    for r in rels:
        if r.what & _SECTION:
            _add_section(r, node_pt, cam_idx_by_nid, cams, bbox)
            continue
        for nid in _radar_nodes(r, cam_idx_by_nid):
            speed, limit = found.get(nid, (False, None))
            found[nid] = (speed or bool(r.what & _SPEED), r.limit_kmh if limit is None else limit)
    for nid, (speed, limit) in found.items():
        at = node_pt.get(nid)
        if at is None or not in_bbox(bbox, at[0], at[1]):
            continue
        i = cam_idx_by_nid.get(nid)
        if i is None:
            cams.append(Camera(lat=at[0], lng=at[1], kind=CameraKind.FIXED if speed else CameraKind.RED_LIGHT,
                               limit_kmh=limit if speed else None, source="OSM", source_ref=("OSM", f"node/{nid}")))
        elif speed:
            cams[i] = replace(cams[i], kind=CameraKind.FIXED, limit_kmh=cams[i].limit_kmh or limit)
        elif cams[i].limit_kmh is None:      # só avanço de sinal, e o nó também não diz que mede velocidade
            cams[i] = replace(cams[i], kind=CameraKind.RED_LIGHT)


def _add_section(r: _Enforcement, node_pt, cam_idx_by_nid, cams, bbox) -> None:
    """O radar de trecho, da primeira medição à segunda; sem as duas pontas marcadas, fica o que os nós já dizem."""
    first = r.start if r.start is not None else next(iter(r.devices), None)
    last = r.end if r.end is not None else next(iter(r.devices[1:]), None)
    a, b = node_pt.get(first), node_pt.get(last)
    if a is None or b is None or not in_bbox(bbox, a[0], a[1]):
        return
    i = cam_idx_by_nid.get(first)
    if i is None:
        cams.append(Camera(lat=a[0], lng=a[1], kind=CameraKind.SECTION, limit_kmh=r.limit_kmh, source="OSM",
                           end_lat=b[0], end_lng=b[1], source_ref=("OSM", f"node/{first}")))
    else:
        cams[i] = replace(cams[i], kind=CameraKind.SECTION, limit_kmh=cams[i].limit_kmh or r.limit_kmh,
                          end_lat=b[0], end_lng=b[1])


def _kind(tags) -> Optional[CameraKind]:
    """O tipo do nó de radar; None se ele fiscaliza outra coisa (altura, peso, acesso). Sem `enforcement`, o
    highway=speed_camera é FIXED. Com avanço de sinal e um limite no mesmo nó, mede velocidade também: FIXED."""
    what = _values(tags.get("enforcement"))
    camera = tags.get("highway") == "speed_camera"
    if what & _SECTION:
        return CameraKind.SECTION
    if what & _RED_LIGHT and not what & _SPEED and not (camera and _cam_limit(tags) is not None):
        return CameraKind.RED_LIGHT
    return CameraKind.FIXED if camera or what & (_SPEED | _RED_LIGHT) else None


def _zone_limit(tags) -> Optional[Tuple[int, int]]:
    """(típico, lado baixo) pela ZONA marcada sem número (zone:maxspeed / maxspeed:type /
    source:maxspeed). Estimado: é a regra geral do CTB para aquele tipo
    de via, não um número sinalizado."""
    for k in ("zone:maxspeed", "maxspeed:type", "source:maxspeed", "zone:traffic"):
        pair = zone_limit(tags.get(k))
        if pair is not None:
            return pair
    return None


def _struct_kind(tags) -> Optional[str]:
    b, t = tags.get("bridge"), tags.get("tunnel")
    if t and t not in ("no", "false"):
        return "TUNNEL"
    if b and b not in ("no", "false"):
        return "BRIDGE"
    return None


_COMPASS = ("N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
            "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW")


def _cam_direction(tags) -> Optional[int]:
    """`direction` do radar: graus (0-360) ou ponto cardeal. 'forward'/'backward' dependem do
    sentido da via e ficam vazios, como 'both' e valores inválidos."""
    v = (tags.get("direction") or "").strip().upper()
    if not v:
        return None
    try:
        deg = float(v)
        return int(round(deg)) % 360 if 0.0 <= deg <= 360.0 else None
    except ValueError:
        pass
    return int(_COMPASS.index(v) * 22.5) if v in _COMPASS else None


def _cam_limit(tags) -> Optional[int]:
    for k in ("maxspeed", "maxspeed:enforced", "enforcement:maxspeed"):
        v = parse_maxspeed(tags.get(k))
        if v is not None:
            return v
    return None


def needs_update(stored: str, remote: str) -> bool:
    """Last-Modified guardado x o da Geofabrik: baixa de novo se o remoto for mais novo, ou se
    não der para comparar (sem data guardada ou data ilegível)."""
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(remote) > parsedate_to_datetime(stored)
    except (TypeError, ValueError, IndexError):
        return True


def _stamp_day(stamp: str) -> Optional[str]:
    """Last-Modified (`Sun, 22 Nov 2026 08:25:23 GMT`) -> AAAA-MM-DD; None se não der para ler."""
    from email.utils import parsedate_to_datetime
    try:
        return parsedate_to_datetime(stamp).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return None


def _remote_last_modified(url: str) -> str:
    from datakit.sources._http import session
    r = session().head(url, headers=UA, timeout=HTTP_TIMEOUT, allow_redirects=True)
    r.raise_for_status()
    return r.headers.get("Last-Modified", "")


def _download(url: str, path: str) -> str:
    """Baixa para path (via .part, para um download interrompido não parecer completo);
    devolve o Last-Modified. A conexão que cai no meio não é erro para o urllib (a leitura só acaba): quem diz que faltou
    é o tamanho anunciado, e aí vale tentar de novo."""
    tmp = path + ".part"
    with urlopen(Request(url, headers=UA), timeout=HTTP_TIMEOUT) as r, open(tmp, "wb") as f:
        last_mod = r.headers.get("Last-Modified", "")
        size = int(r.headers.get("Content-Length") or 0)
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
        got = f.tell()
    if got < size:
        raise ConnectionError(f"download incompleto: {got} de {size} bytes de {url}")
    os.replace(tmp, path)
    return last_mod


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _read_or(path: str, default: str) -> str:
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return default
