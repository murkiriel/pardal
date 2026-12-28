"""Linha de radar / linha de limite + merge/dedupe.

Mescla por coordenada: arredonda a
~1 m (5 casas decimais) e fica com a linha ativa, a de velocidade e a que tem limite, nesta ordem.

`direction_deg` (radar e limite): rumo, em graus a partir do norte, do trânsito que o radar
fiscaliza ou a que a placa se aplica. Vazio = os dois sentidos ou sentido desconhecido.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Iterable, List, Optional, Tuple

# `source_ref` (radar, ponte/túnel, lombada, ponto de atenção, pedágio, câmera sem velocidade): (fonte, id) do registro
# na fonte que o publicou, quando o leitor da fonte o tem: o elemento do OSM ("node/123", "way/45") ou o código do órgão
# ("SE001R" no DER-SE, "MA301R" no Detran-MA, o "CÓDIGO LOCAL" da CET). Não entra na comparação (as mesclas seguem
# iguais) nem no CSV: vai só para o SQLite (colunas source_id e source_id_from) e é a base do id estável
# (datakit/build_sqlite.py). Numa mescla fica o do registro que sobra.


class CameraKind(str, Enum):
    FIXED = "FIXED"
    SECTION = "SECTION"
    RED_LIGHT = "RED_LIGHT"


@dataclass(frozen=True)
class Camera:
    lat: float
    lng: float
    kind: CameraKind = CameraKind.FIXED
    limit_kmh: Optional[int] = None
    source: str = "OSM"
    active: bool = True
    end_lat: Optional[float] = None   # só SECTION
    end_lng: Optional[float] = None
    direction_deg: Optional[int] = None
    # Sentido nominal da rodovia ("N", "S", "L", "O"), para as fontes que dão só isso (SP).
    # Vira direction_deg com a geometria do OSM (common/direction.py); não vai para o CSV.
    heading_hint: Optional[str] = field(default=None, compare=False)
    # ((sigla, número), km) do cadastro da própria fonte (DNIT, DER-SP), o mesmo do Inmetro: casa com o
    # medidor sem passar pela geometria do SNV, que erra o km em até ~2 km (inmetro_status.py), e vale
    # também em rodovia estadual, que o SNV não tem. Não vai para o CSV.
    road_km: Optional[Tuple[Tuple[str, int], float]] = field(default=None, compare=False)
    source_ref: Optional[Tuple[str, str]] = field(default=None, compare=False)   # (fonte, id): ver o topo do módulo
    # As ruas que a fonte cita como o lugar do radar (chaves de common/address.py; a primeira é a do radar). A montagem
    # confere a coordenada com elas (street_check.py). Não vai para o CSV.
    streets: Tuple[str, ...] = field(default=(), compare=False)
    # O limite do veículo pesado no mesmo radar, na fonte que dá os dois (DER-SP e ANTT; `limit_kmh` é o do leve). Só para
    # comparar com o medidor do Inmetro, que às vezes traz o do pesado (inmetro_status.py). Não vai para o CSV.
    heavy_kmh: Optional[int] = field(default=None, compare=False)
    # A fonte diz que o radar fiscaliza os dois sentidos: `direction_deg` vazio sozinho também é sentido desconhecido, e aí
    # vale o de outra fonte. Com isto ligado, o sentido de outra linha no mesmo ponto não cala um dos lados. Não vai para o CSV.
    both_ways: bool = field(default=False, compare=False)

    HEADER = ("lat", "lng", "kind", "limit_kmh", "source", "active", "end_lat", "end_lng", "direction_deg")

    def row(self) -> List[str]:
        return [
            f"{self.lat:.6f}", f"{self.lng:.6f}", self.kind.value,
            "" if self.limit_kmh is None else str(self.limit_kmh),
            self.source, "1" if self.active else "0",
            "" if self.end_lat is None else f"{self.end_lat:.6f}",
            "" if self.end_lng is None else f"{self.end_lng:.6f}",
            _dir(self.direction_deg),
        ]

    @staticmethod
    def from_row(r: Dict[str, str]) -> "Camera":
        """Da linha do radares.csv; row() devolve a mesma."""
        limit, end_lat, end_lng = ((r.get(k) or "").strip() for k in ("limit_kmh", "end_lat", "end_lng"))
        return Camera(float(r["lat"]), float(r["lng"]), CameraKind(r["kind"]), int(limit) if limit else None,
                      r.get("source") or "", r.get("active", "1") != "0", float(end_lat) if end_lat else None,
                      float(end_lng) if end_lng else None, parse_dir(r.get("direction_deg")))


def plate_kmh(kmh: Optional[int]) -> Optional[int]:
    """O limite, se é um número de placa (de 10 em 10, de 20 a 130); senão None. Limite errado é pior que nenhum: sem ele,
    o radar ainda toma o do medidor do Inmetro ou o do OSM."""
    return kmh if kmh is not None and 20 <= kmh <= 130 and kmh % 10 == 0 else None


@dataclass(frozen=True)
class Limit:
    """Ponto de limite. `estimated`: não é valor sinalizado, e sim estimado pela classe da via
    ou pela zona (ver common/infer.py); `low_kmh` é a estimativa pela tabela do lado baixo."""
    lat: float
    lng: float
    limit_kmh: int
    source: str = "OSM"
    estimated: bool = False
    low_kmh: Optional[int] = None
    direction_deg: Optional[int] = None

    HEADER = ("lat", "lng", "limit_kmh", "source", "estimated", "limit_low_kmh", "direction_deg")

    def row(self) -> List[str]:
        return [f"{self.lat:.6f}", f"{self.lng:.6f}", str(self.limit_kmh), self.source,
                "1" if self.estimated else "0", "" if self.low_kmh is None else str(self.low_kmh),
                _dir(self.direction_deg)]

    @staticmethod
    def from_row(r: Dict[str, str]) -> "Limit":
        low = r.get("limit_low_kmh") or ""
        return Limit(float(r["lat"]), float(r["lng"]), int(r["limit_kmh"]), r.get("source") or "OSM",
                     r.get("estimated") == "1", int(low) if low else None,
                     parse_dir(r.get("direction_deg")))


@dataclass(frozen=True)
class LimitLine:
    """Limite como trecho de via: a linha (WKT `LINESTRING(lng lat, ...)`, como as zonas do radar portátil) com o valor
    que vale ao longo dela. Complementa os pontos do `limites.csv`: o app encaixa a posição na via mais perto, de
    direção compatível, em vez de adivinhar a via pelo ponto.

    `points` (lat, lng): quando o limite vale para um sentido só, ou a via é de mão única, a linha vem desenhada no
    sentido do trânsito; fora disso o sentido do desenho não quer dizer nada. `direction_deg` só vem preenchido
    quando o limite vale para um sentido só (rumo médio do trecho, 0-359; para casar com a via use o rumo do próprio
    segmento da linha); vazio = vale para os dois sentidos. `highway`: classe da via no OSM (`primary`,
    `residential`...), vazia na fonte oficial que não a informa; `oneway`: True/False pelo OSM (mão única; a linha
    segue o trânsito), None quando a fonte não diz."""
    points: Tuple[Tuple[float, float], ...]
    limit_kmh: int
    source: str = "OSM"
    estimated: bool = False
    low_kmh: Optional[int] = None
    direction_deg: Optional[int] = None
    highway: str = ""
    oneway: Optional[bool] = None

    HEADER = ("limit_kmh", "source", "estimated", "limit_low_kmh", "direction_deg", "highway", "oneway", "wkt")

    @property
    def lat(self) -> float:
        """Um ponto da linha (o vértice do meio), para quem trata linha como ponto."""
        return self.points[len(self.points) // 2][0]

    @property
    def lng(self) -> float:
        return self.points[len(self.points) // 2][1]

    def wkt(self) -> str:
        return "LINESTRING(" + ", ".join(f"{lng:.5f} {lat:.5f}" for lat, lng in self.points) + ")"

    def row(self) -> List[str]:
        return [str(self.limit_kmh), self.source, "1" if self.estimated else "0",
                "" if self.low_kmh is None else str(self.low_kmh), _dir(self.direction_deg), self.highway,
                "" if self.oneway is None else ("1" if self.oneway else "0"), self.wkt()]


def _dir(d: Optional[int]) -> str:
    return "" if d is None else str(int(d) % 360)


def parse_dir(v: Optional[str]) -> Optional[int]:
    v = (v or "").strip()
    return int(float(v)) % 360 if v else None


def to_dir(bearing: Optional[float]) -> Optional[int]:
    """Rumo em graus (float) -> inteiro 0-359 para a coluna direction_deg."""
    return None if bearing is None else int(round(bearing)) % 360


@dataclass(frozen=True)
class Struct:
    """Trecho de ponte/viaduto ou túnel/subpassagem (aviso de estrutura na via)."""
    lat1: float
    lng1: float
    lat2: float
    lng2: float
    kind: str  # BRIDGE | TUNNEL
    source_ref: Optional[Tuple[str, str]] = field(default=None, compare=False)

    HEADER = ("lat1", "lng1", "lat2", "lng2", "kind")

    def row(self) -> List[str]:
        return [f"{self.lat1:.6f}", f"{self.lng1:.6f}", f"{self.lat2:.6f}", f"{self.lng2:.6f}", self.kind]


@dataclass(frozen=True)
class Bump:
    """Lombada, quebra-molas, faixa elevada ou sonorizador (traffic_calming do OSM): o que faz a moto pular."""
    lat: float
    lng: float
    kind: str  # BUMP | HUMP | TABLE | CUSHION | RUMBLE_STRIP | UNSPECIFIED
    source_ref: Optional[Tuple[str, str]] = field(default=None, compare=False)

    HEADER = ("lat", "lng", "kind")

    def row(self) -> List[str]:
        return [f"{self.lat:.6f}", f"{self.lng:.6f}", self.kind]


@dataclass(frozen=True)
class Hazard:
    """Ponto de atenção na via, do OSM: passagem de nível, travessia de animais, curva perigosa, cruzamento
    perigoso, área escolar, queda de barreira, painel de velocidade ou outro perigo sinalizado (hazard=*)."""
    lat: float
    lng: float
    kind: str  # LEVEL_CROSSING | ANIMAL_CROSSING | CURVE | DANGEROUS_JUNCTION | SCHOOL_ZONE | FALLING_ROCKS
    #            | SPEED_DISPLAY | HAZARD
    source_ref: Optional[Tuple[str, str]] = field(default=None, compare=False)

    HEADER = ("lat", "lng", "kind")

    def row(self) -> List[str]:
        return [f"{self.lat:.6f}", f"{self.lng:.6f}", self.kind]


@dataclass(frozen=True)
class EnforcementCamera:
    """Local de câmera de fiscalização que NÃO mede velocidade nem pega avanço de sinal (esses vão para o radares.csv):
    faixa exclusiva, conversão proibida, rodízio, parada sobre a faixa de pedestres, restrição de caminhão... Um local
    que fiscaliza várias infrações vira uma linha por infração. `active`: só entram locais em operação, então hoje é
    sempre True (a coluna fica para fontes que informem desativados)."""
    lat: float
    lng: float
    kind: str    # BUS_LANE | NO_TURN | NO_U_TURN | MANDATORY_TURN | STOP_ON_CROSSWALK | ROAD_ROTATION
    #              | TRUCK_RESTRICTION | CHARTER_RESTRICTION | MOTORCYCLE_RESTRICTION | OTHER
    source: str  # CET-SP:CAM | BHTRANS:CAM | CURITIBA:CAM (código próprio, nunca o do radar da mesma fonte)
    active: bool = True
    source_ref: Optional[Tuple[str, str]] = field(default=None, compare=False)
    streets: Tuple[str, ...] = field(default=(), compare=False)   # como em Camera

    HEADER = ("lat", "lng", "kind", "source", "active")

    def row(self) -> List[str]:
        return [f"{self.lat:.6f}", f"{self.lng:.6f}", self.kind, self.source, "1" if self.active else "0"]


@dataclass(frozen=True)
class RadarStretch:
    """Trecho apto à fiscalização de velocidade com radar portátil (PRF, Res. Contran 798/2020): BR + km."""
    uf: str
    br: int
    km_from: float
    km_to: float


@dataclass(frozen=True)
class RadarZone:
    """Pedaço de trecho apto ao radar portátil (PRF) com a geometria da BR pelo SNV (radar_zones.py). Diz onde a
    fiscalização PODE acontecer, não a posição de um radar. A linha vai como WKT (LINESTRING, lng lat). `speed_fines`:
    multas de velocidade da PRF nos km do trecho nos 12 meses mais novos publicados (sources/prf_fines); None quando a
    fonte faltou (a coluna vai vazia), 0 quando não houve multa."""
    road: str  # "BR-060"
    km_from: float
    km_to: float
    valid_from: str  # AAAA-MM-DD: o início da validade da lista da PRF
    points: Tuple[Tuple[float, float], ...]  # (lat, lng)
    speed_fines: Optional[int] = None

    HEADER = ("road", "km_from", "km_to", "valid_from", "wkt", "speed_fines_12m")

    def row(self) -> List[str]:
        line = ", ".join(f"{lng:.5f} {lat:.5f}" for lat, lng in self.points)
        fines = "" if self.speed_fines is None else str(self.speed_fines)
        return [self.road, f"{self.km_from:.1f}", f"{self.km_to:.1f}", self.valid_from, f"LINESTRING({line})", fines]


@dataclass(frozen=True)
class RoughKm:
    """Km de rodovia federal com panela (buraco) ruim ou péssima no ICM do DNIT, ou um trecho deles juntados."""
    uf: str
    br: int
    km_from: float
    km_to: float
    decreasing: bool   # avaliado no sentido decrescente do km
    level: str         # BAD (ruim) | VERY_BAD (péssimo)


@dataclass(frozen=True)
class AccidentZone:
    """Trecho de rodovia federal com muitos acidentes com moto nos 12 meses mais novos da PRF (accident_spots.py), com
    a linha da BR pelo SNV. A linha vai como WKT (LINESTRING, lng lat)."""
    road: str          # "BR-153"
    km_from: float
    km_to: float
    accidents: int     # acidentes com moto no trecho
    rider_deaths: int  # motociclistas mortos neles
    months: str        # AAAA-MM/AAAA-MM: a janela de 12 meses
    points: Tuple[Tuple[float, float], ...]  # (lat, lng)

    HEADER = ("road", "km_from", "km_to", "accidents", "rider_deaths", "months", "wkt")

    def row(self) -> List[str]:
        line = ", ".join(f"{lng:.5f} {lat:.5f}" for lat, lng in self.points)
        return [self.road, f"{self.km_from:.1f}", f"{self.km_to:.1f}", str(self.accidents), str(self.rider_deaths),
                self.months, f"LINESTRING({line})"]


@dataclass(frozen=True)
class PotholeZone:
    """Trecho de rodovia federal com buracos (ICM do DNIT, potholes.py), com a linha da BR pelo SNV, desenhada no
    sentido do tráfego avaliado. A linha vai como WKT (LINESTRING, lng lat)."""
    road: str          # "BR-060"
    km_from: float
    km_to: float
    direction: str     # INCREASING | DECREASING (o sentido do km avaliado)
    level: str         # BAD | VERY_BAD
    month: str         # AAAA-MM do levantamento
    points: Tuple[Tuple[float, float], ...]  # (lat, lng)

    HEADER = ("road", "km_from", "km_to", "direction", "level", "month", "wkt")

    def row(self) -> List[str]:
        line = ", ".join(f"{lng:.5f} {lat:.5f}" for lat, lng in self.points)
        return [self.road, f"{self.km_from:.1f}", f"{self.km_to:.1f}", self.direction, self.level, self.month,
                f"LINESTRING({line})"]


@dataclass(frozen=True)
class Toll:
    """Praça de pedágio (PLAZA, cabine) ou pórtico de free flow (FREE_FLOW, paga sem parar). Sem preço."""
    lat: float
    lng: float
    kind: str  # PLAZA | FREE_FLOW
    name: str
    source: str  # ANTT | OSM | ANTT+OSM (o nome da ANTT na posição do OSM)
    source_ref: Optional[Tuple[str, str]] = field(default=None, compare=False)

    HEADER = ("lat", "lng", "kind", "name", "source")

    def row(self) -> List[str]:
        return [f"{self.lat:.6f}", f"{self.lng:.6f}", self.kind, self.name, self.source]


TOLL_SAME_M = 300.0  # a cabine do OSM a até isso de uma praça da ANTT é a mesma praça (pistas dos dois sentidos)


def merge_tolls(antt: List[Toll], osm: List[Toll]) -> List[Toll]:
    """As praças da ANTT, e as do OSM que não ficam a até TOLL_SAME_M de nenhuma delas; o OSM sozinho também se junta
    (as cabines de uma praça, uma por pista): uma por TOLL_SAME_M."""
    from datakit.common.geo import haversine_m
    kept: List[Toll] = [_unrounded(t, osm) for t in antt]
    for t in osm:
        if all(haversine_m((t.lat, t.lng), (k.lat, k.lng)) > TOLL_SAME_M for k in kept):
            kept.append(t)
    return kept


def _unrounded(t: Toll, osm: List[Toll]) -> Toll:
    """A praça da ANTT na posição do OSM, se a dela foi arredondada: 34 das 289 têm só duas casas decimais, e 25 dessas caem a
    mais de 100 m da rodovia, onde o app não avisa. A prova de que é a mesma praça é a posição do OSM, arredondada do mesmo
    jeito, dar exatamente o ponto da ANTT: vale para 31 das 34 (a até 637 m; medido em 28/12/2026). As outras ficam como estão."""
    from dataclasses import replace
    from datakit.common.geo import haversine_m
    here = (t.lat, t.lng)
    if (round(t.lat, 2), round(t.lng, 2)) != here:
        return t
    same = [o for o in osm if (round(o.lat, 2), round(o.lng, 2)) == here]
    if not same:
        return t
    at = min(same, key=lambda o: haversine_m(here, (o.lat, o.lng)))
    return replace(t, lat=at.lat, lng=at.lng, source=join_sources(t.source, at.source))


# No mesmo ponto, o radar de velocidade ganha do avanço de sinal: quem lê avisa do limite, e o motorista que respeita o
# limite não perde nada. O contrário (até 27/12/2026) apagava o radar: a CET-Rio lista um equipamento por função, com o
# mesmo endereço, e lugares do Rio com radar de 50 a 80 km/h saíam só como avanço de sinal, sem limite: 85 na leitura de
# 08/11/2026 e 31 na edição de 27/12, que tinha menos endereços localizados.
_KIND_WEIGHT = {CameraKind.SECTION: 3, CameraKind.FIXED: 2, CameraKind.RED_LIGHT: 1}


def _key(lat: float, lng: float) -> Tuple[float, float]:
    return (round(lat, 5), round(lng, 5))


def merge_cameras(*groups: Iterable[Camera]) -> List[Camera]:
    """Colapsa radares a <= ~1 m entre si. Preferência: ativo > de velocidade > tem limite. Ordem dos
    grupos desempata por último (passe os oficiais antes do OSM para o oficial ganhar). A mesma fonte com dois limites
    no ponto (um por sentido ou por pista): o menor. Sentido: o que alguma fonte souber vale; se uma delas disser que o
    radar é dos dois, ou se apontarem sentidos opostos no mesmo ponto, é um equipamento nos dois sentidos (vazio)."""
    from dataclasses import replace
    from datakit.common.geo import angle_diff

    best: Dict[Tuple[float, float], Camera] = {}
    dirs: Dict[Tuple[float, float], List[int]] = {}
    both = set()
    for g in groups:
        for c in g:
            k = _key(c.lat, c.lng)
            cur = best.get(k)
            if cur is None or _better_cam(c, cur):
                best[k] = c
            elif (_rank(c), c.source) == (_rank(cur), cur.source) and (c.limit_kmh or 0) < (cur.limit_kmh or 0):
                best[k] = replace(cur, limit_kmh=c.limit_kmh, heavy_kmh=c.heavy_kmh)
            if c.direction_deg is not None:
                dirs.setdefault(k, []).append(c.direction_deg)
            if c.both_ways:
                both.add(k)
    out = []
    for k, c in best.items():
        ds = dirs.get(k, [])
        if k in both or any(angle_diff(d, ds[0]) > 90 for d in ds):
            c = replace(c, direction_deg=None, both_ways=True)
        elif ds and c.direction_deg is None:
            c = replace(c, direction_deg=ds[0])
        out.append(c)
    return sorted(out, key=lambda c: (c.lat, c.lng))


def _rank(c: Camera) -> Tuple[bool, int, bool]:
    return c.active, _KIND_WEIGHT[c.kind], c.limit_kmh is not None


def _better_cam(new: Camera, cur: Camera) -> bool:
    return _rank(new) > _rank(cur)


def source_parts(source: str) -> List[str]:
    """'DNIT+OSM' -> ['DNIT', 'OSM']: a coluna source junta com '+' as fontes do mesmo radar."""
    return [p for p in (source or "").split("+") if p]


def join_sources(*sources: str) -> str:
    """Junta fontes sem repetir, oficiais antes do OSM: ('DNIT', 'OSM') -> 'DNIT+OSM'."""
    parts: List[str] = []
    for s in sources:
        for p in source_parts(s):
            if p not in parts:
                parts.append(p)
    return "+".join(sorted(parts, key=lambda p: (p == "OSM", parts.index(p))))


def _grid(cams: List[Camera], radius_m: float):
    """Índice dos radares por posição (item = posição na lista)."""
    from datakit.common.spatial import Grid
    return Grid(radius_m, ((c.lat, c.lng, i) for i, c in enumerate(cams)))


def _near(g, c: Camera):
    """Índices dos radares nas células que cobrem o raio em volta de c (quem chama mede)."""
    for _, _, i in g.candidates(c.lat, c.lng):
        yield i


def _fold(keep: Camera, other: Camera, source: str) -> Camera:
    """keep absorve other: herda o limite e o sentido que faltem e o fim do trecho (se other é de trecho). Se um dos dois é
    dos dois sentidos, o resultado também é."""
    from dataclasses import replace
    section = other.kind == CameraKind.SECTION and keep.kind == CameraKind.FIXED and other.end_lat is not None
    both = keep.both_ways or other.both_ways
    return replace(
        keep,
        source=source,
        limit_kmh=keep.limit_kmh if keep.limit_kmh is not None else other.limit_kmh,
        heavy_kmh=keep.heavy_kmh if keep.limit_kmh is not None else other.heavy_kmh,
        kind=CameraKind.SECTION if section else keep.kind,
        end_lat=other.end_lat if section else keep.end_lat,
        end_lng=other.end_lng if section else keep.end_lng,
        direction_deg=None if both else keep.direction_deg if keep.direction_deg is not None else other.direction_deg,
        both_ways=both,
        road_km=keep.road_km if keep.road_km is not None else other.road_km,
    )


# Dois órgãos publicando o mesmo radar (ex. Detran-DF e DNIT numa BR dentro do DF): a até 30 m e
# compatíveis, vira um só. Medido: 11 pares. Radares do mesmo órgão nunca se juntam (o órgão lista
# cada equipamento: um por pista, por faixa ou por aproximação de cruzamento).
def _audit_row(rule: str, a: Camera, b: Camera, dist: float) -> dict:
    """Uma junção, para a auditoria (data/audit/juncoes_<UF>.csv; não é publicada)."""
    return {"rule": rule, "source_a": a.source, "source_b": b.source, "dist_m": round(dist, 1),
            "kind_a": a.kind.value, "kind_b": b.kind.value,
            "limit_a": "" if a.limit_kmh is None else a.limit_kmh, "limit_b": "" if b.limit_kmh is None else b.limit_kmh,
            "direction_a": "" if a.direction_deg is None else a.direction_deg,
            "direction_b": "" if b.direction_deg is None else b.direction_deg,
            "active_a": int(a.active), "active_b": int(b.active), "lat": a.lat, "lng": a.lng}


AUDIT_HEADER = ("rule", "source_a", "source_b", "dist_m", "kind_a", "kind_b", "limit_a", "limit_b",
                "direction_a", "direction_b", "active_a", "active_b", "lat", "lng")


def merge_cross_agency(official: List[Camera], radius_m: float = 30.0,
                       audit: Optional[List[dict]] = None) -> Tuple[List[Camera], int]:
    """Fica a posição de quem tem sentido (senão, a do primeiro); fontes juntadas com '+';
    ativo se algum dos dois disser que está ativo (na dúvida, avisa)."""
    from dataclasses import replace
    from datakit.common.geo import haversine_m

    cams = list(official)
    g = _grid(cams, radius_m)
    gone = set()
    n = 0
    for i, c in enumerate(cams):
        if i in gone:
            continue
        for j in _near(g, c):
            o = cams[j]
            if j <= i or j in gone or set(source_parts(c.source)) & set(source_parts(o.source)):
                continue
            dist = haversine_m((c.lat, c.lng), (o.lat, o.lng))
            if not _absorbs(c, o) or dist > radius_m:
                continue
            if audit is not None:
                audit.append(_audit_row("cross_agency", c, o, dist))
            keep, other = (o, c) if (c.direction_deg is None and o.direction_deg is not None) else (c, o)
            c = replace(_fold(keep, other, join_sources(c.source, o.source)), active=c.active or o.active)
            cams[i] = c
            gone.add(j)
            n += 1
    return [c for k, c in enumerate(cams) if k not in gone], n


# Dois radares do OSM a até isto são o mesmo ponto de fiscalização (faixas lado a lado do mesmo
# pórtico, ou o mesmo radar marcado duas vezes). Medido: 278 pares a < 8 m; de 8 a 30 m (~1.550)
# são quase sempre um equipamento por pista ou por aproximação de cruzamento, e ficam.
OSM_SAME_POINT_M = 8.0


def collapse_osm(osm: List[Camera], radius_m: float = OSM_SAME_POINT_M,
                 audit: Optional[List[dict]] = None) -> Tuple[List[Camera], int]:
    """Junta radares do OSM a até radius_m (avanço de sinal nunca com radar de velocidade); fica o
    de tipo mais específico/com limite (mesma preferência de merge_cameras)."""
    from datakit.common.geo import haversine_m

    cams = list(osm)
    g = _grid(cams, radius_m)
    gone = set()
    n = 0
    for i, c in enumerate(cams):
        if i in gone:
            continue
        for j in _near(g, c):
            o = cams[j]
            if j <= i or j in gone or not _absorbs(c, o):
                continue
            dist = haversine_m((c.lat, c.lng), (o.lat, o.lng))
            if dist > radius_m:
                continue
            if audit is not None:
                audit.append(_audit_row("osm_osm", c, o, dist))
            keep, other = (o, c) if _better_cam(o, c) else (c, o)
            c = _fold(keep, other, c.source)
            cams[i] = c
            gone.add(j)
            n += 1
    return [c for k, c in enumerate(cams) if k not in gone], n


# Radar do OSM a até isto de um oficial compatível é o mesmo equipamento mapeado de novo (as
# coordenadas das fontes oficiais e do OSM costumam diferir em 5-20 m). Medido: 2.502 dos 10.420
# radares do OSM ficavam a <= 30 m de um oficial e saíam em dobro nos arquivos (dois alertas no GPS).
ABSORB_M = 30.0


def _absorbs(off: Camera, osm: Camera) -> bool:
    """O oficial pode ser o mesmo equipamento do radar do OSM? Avanço de sinal só com avanço de
    sinal (ao lado de um radar de velocidade é outro equipamento); sentidos conhecidos opostos, não."""
    from datakit.common.geo import angle_diff

    if (off.kind == CameraKind.RED_LIGHT) != (osm.kind == CameraKind.RED_LIGHT):
        return False
    if off.direction_deg is not None and osm.direction_deg is not None:
        return angle_diff(off.direction_deg, osm.direction_deg) <= 90
    return True


def absorb_osm(official: List[Camera], osm: List[Camera], radius_m: float = ABSORB_M,
               audit: Optional[List[dict]] = None) -> Tuple[List[Camera], List[Camera], int]:
    """Junta cada radar do OSM ao oficial compatível mais perto (a até radius_m, ativo antes de
    inativo). Fica o oficial: posição, sentido e situação (medido: a posição oficial acerta mais o
    lado da pista, ver FONTES.md); do OSM ele herda o limite quando não tem e o fim do trecho
    quando o OSM sabe que é radar de trecho, e a fonte vira '<oficial>+OSM' (confirmado por duas
    fontes). Oficiais não se juntam aqui (ver merge_cross_agency). Devolve (oficiais, OSM que
    sobraram, quantos juntados)."""
    from dataclasses import replace
    from datakit.common.geo import haversine_m

    official = list(official)
    grid = _grid(official, radius_m)
    rest: List[Camera] = []
    joined = 0
    for c in osm:
        best = None
        for i in _near(grid, c):
            o = official[i]
            if not _absorbs(o, c):
                continue
            d = haversine_m((c.lat, c.lng), (o.lat, o.lng))
            if d <= radius_m and (best is None or (not o.active, d) < best[0]):
                best = ((not o.active, d), i)
        if best is None:
            rest.append(c)
            continue
        i = best[1]
        o = official[i]
        if audit is not None:
            audit.append(_audit_row("osm_official", o, c, best[0][1]))
        official[i] = replace(_fold(o, replace(c, direction_deg=None), join_sources(o.source, "OSM")),
                              direction_deg=o.direction_deg)
        joined += 1
    return official, rest, joined


def deactivate_near(cams: List[Camera], dead: List[Tuple[float, float]], alive: List[Camera],
                    dead_m: float = 20.0, alive_m: float = ABSORB_M) -> Tuple[List[Camera], int]:
    """Marca inativo o radar que está num local que o órgão desativou (a até dead_m) e não tem
    nenhum radar oficial ativo por perto (a até alive_m): o mapeamento ficou velho."""
    from dataclasses import replace
    from datakit.common.spatial import Grid

    if not dead:
        return cams, 0

    gd = Grid(dead_m, ((lat, lng, None) for lat, lng in dead))
    ga = Grid(alive_m, ((a.lat, a.lng, None) for a in alive if a.active))
    out, n = [], 0
    for c in cams:
        if c.active and any(gd.within(c.lat, c.lng)) and not any(ga.within(c.lat, c.lng)):
            c = replace(c, active=False)
            n += 1
        out.append(c)
    return out, n


def merge_limits(*groups: Iterable[Limit]) -> List[Limit]:
    """Último vence (grupos em ordem de prioridade), mas um valor sinalizado nunca é trocado
    por um estimado no mesmo ponto. Pontos de sentidos diferentes no mesmo lugar são
    pontos diferentes (placa de cada lado da pista)."""
    best: Dict[Tuple[float, float, Optional[int]], Limit] = {}
    for g in groups:
        for lim in g:
            k = (*_key(lim.lat, lim.lng), lim.direction_deg)
            cur = best.get(k)
            if cur is not None and not cur.estimated and lim.estimated:
                continue
            best[k] = lim
    return sorted(best.values(), key=lambda x: (x.lat, x.lng))


def override_limits(official: List[Limit], osm: List[Limit], radius_m: float = 50.0) -> List[Limit]:
    """Limites oficiais (placas ANTT, trechos da prefeitura) + os do OSM que não estiverem a
    menos de radius_m de nenhum oficial. Quem lê os pontos em sequência ao longo da via veria
    o valor alternar entre as duas fontes no mesmo trecho.

    Um oficial com sentido só cobre aquele sentido: o ponto do OSM sai quando há ali um oficial
    sem sentido, ou oficiais dos dois sentidos; com placa de um sentido só, o OSM fica para o
    outro."""
    from datakit.common.geo import angle_diff
    from datakit.common.spatial import Grid

    grid = Grid(radius_m, ((o.lat, o.lng, o) for o in official))

    def near(p: Limit) -> bool:
        seen: List[int] = []
        for _, o in grid.within(p.lat, p.lng):
            if o.direction_deg is None:
                return True
            if any(angle_diff(o.direction_deg, d) > 90 for d in seen):
                return True
            seen.append(o.direction_deg)
        return False

    return list(official) + [p for p in osm if not near(p)]
