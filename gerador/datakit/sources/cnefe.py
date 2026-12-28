"""IBGE — CNEFE do Censo 2022: cadastro de endereços com coordenada, usado como geocodificador.

`ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/Censo_Demografico_2022/
Arquivos_CNEFE/CSV/Municipio/<cod>_<UF>/<cod7>_<NOME>.zip`: um CSV por município (`;`), com tipo,
título e nome do logradouro, número, bairro, LATITUDE, LONGITUDE e NV_GEO_COORD (1 e 2 = coordenada
do próprio endereço; 3 a 6 = estimada, da face de quadra, da localidade ou do setor: não usadas).
É o retrato do Censo, não muda: o arquivo baixado uma vez serve para sempre (data/raw/cnefe/).

Aqui: achar o arquivo do município, ler só as ruas que interessam e resolver "rua + número" e
"cruzamento de duas ruas" num ponto. Quem decide o que procurar é datakit/inmetro_addresses.py.
Medição da precisão em FONTES.md (mediana de 23 m e 89% a até 100 m, em cinco capitais).
"""
from __future__ import annotations

import csv
import difflib
import io
import os
import re
import statistics
import urllib.parse
import zipfile
from collections import Counter
from typing import Dict, Iterable, List, NamedTuple, Optional, Tuple

from datakit.common.address import street_key, tokens
from datakit.common.spatial import Grid
from datakit.common.ufpoly import IBGE_UF
from datakit.sources._http import get_bytes, get_text

BASE = ("https://ftp.ibge.gov.br/Cadastro_Nacional_de_Enderecos_para_Fins_Estatisticos/"
        "Censo_Demografico_2022/Arquivos_CNEFE/CSV/Municipio")
FOLDER = "cnefe"
UF_CODE = {uf: code for code, uf in IBGE_UF.items()}

# Nome parecido só vale com o mesmo último nome ("MINISTRO JOSE AMERCO DE ALMEIDA" ~ "… AMERICO DE
# ALMEIDA"); sem isso, ruas vizinhas de nome parecido se confundem.
NAME_CUTOFF = 0.86
# Só aceita o número se o cadastro tiver, na mesma rua, um endereço a até esta diferença de número:
# longe disso a interpolação vira chute (medido: 86% a até 100 m com o filtro, 75% sem ele).
MAX_NUMBER_GAP = 20
# Endereços da mesma rua com número parecido ficam a até isto um do outro. Mais longe, são duas ruas de mesmo nome no
# município, ou um endereço com a coordenada errada: o ponto sai de um dos lugares, nunca do meio dos dois.
SAME_STREET_M = 200.0
# Duas ruas "se cruzam" se têm endereços a até isto um do outro.
MAX_CROSSING_GAP_M = 80.0


class Point(NamedTuple):
    """Endereço do cadastro: número, posição, tipo do logradouro ("AVENIDA") e bairro, os dois já comparáveis."""
    number: int
    lat: float
    lng: float
    kind: str = ""
    hood: str = ""


def _name_key(name: str) -> str:
    """Nome de município comparável: maiúsculas, sem acento, só letras e números."""
    import unicodedata
    return re.sub(r"[^A-Z0-9]", "", unicodedata.normalize("NFKD", name.upper()).encode("ascii", "ignore").decode())


def municipality_files(uf: str, raw_dir: Optional[str] = None) -> Dict[str, str]:
    """{nome do município sem acento nem espaço: nome do arquivo .zip} da pasta da UF no IBGE. Se a
    pasta não responder e `raw_dir` tiver arquivos já baixados da UF, usa esses (aviso): o cadastro é
    do Censo 2022 e não muda, então os guardados valem tanto quanto os do servidor."""
    try:
        html = get_text(f"{BASE}/{UF_CODE[uf]}_{uf}/")
    except Exception as e:  # noqa: BLE001 — decide abaixo se há arquivos guardados
        stored = _stored_files(uf, raw_dir) if raw_dir else {}
        if not stored:
            raise
        from datakit import failures
        failures.warn(f"CNEFE {uf}", f"pasta do IBGE falhou ({type(e).__name__}); usados os "
                                     f"{len(stored)} municípios já baixados")
        return stored
    out: Dict[str, str] = {}
    for href in re.findall(r'href="(\d{7}_[^"]+\.zip)"', html):
        name = urllib.parse.unquote(href)[8:-4].replace("_", " ")
        out[_name_key(name)] = href
    return out


def _stored_files(uf: str, raw_dir: str) -> Dict[str, str]:
    """Os .zip da UF já baixados em data/raw/cnefe/ (o código do município começa pelo da UF)."""
    folder = os.path.join(raw_dir, FOLDER)
    if not os.path.isdir(folder):
        return {}
    code = str(UF_CODE[uf])
    return {_name_key(n[8:-4].replace("_", " ")): urllib.parse.quote(n)
            for n in os.listdir(folder) if re.fullmatch(code + r"\d{5}_.+\.zip", n)}


# Municípios que mudaram de nome ou de grafia depois do nome usado nos arquivos do cadastro.
_OLD_NAMES = {"EMBUDASARTES": "EMBU", "MOGIMIRIM": "MOJIMIRIM"}


def file_for(municipality: str, files: Dict[str, str]) -> Optional[str]:
    key = _name_key(municipality)
    return files.get(key) or files.get(_OLD_NAMES.get(key, ""))


def ensure(uf: str, href: str, raw_dir: str) -> str:
    """Caminho do .zip do município em data/raw/cnefe/, baixando se ainda não estiver lá."""
    folder = os.path.join(raw_dir, FOLDER)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, urllib.parse.unquote(href))
    if not os.path.exists(path):
        data = get_bytes(f"{BASE}/{UF_CODE[uf]}_{uf}/{href}", timeout=600)
        tmp = path + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    return path


def read_streets(zip_path: str, wanted: Iterable[str]) -> Dict[str, List[Point]]:
    """{chave da rua: endereços em ordem de número} das ruas do arquivo que podem ser alguma das
    procuradas: as que terminam no mesmo último nome (é o que match_street exige). Uma capital tem
    milhões de endereços; guardar só essas mantém a memória pequena."""
    last = {w.split()[-1] for w in wanted if w}
    streets: Dict[str, List[Point]] = {}
    keys: Dict[Tuple[str, str], str] = {}      # (título, nome) como no arquivo -> chave
    plain: Dict[str, str] = {}                 # tipo ou bairro como no arquivo -> comparável
    with zipfile.ZipFile(zip_path) as z:
        with z.open(z.namelist()[0]) as raw:
            rows = csv.reader(io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline=""), delimiter=";")
            header = next(rows)
            col = {name: i for i, name in enumerate(header)}
            i_title, i_name, i_num = col["NOM_TITULO_SEGLOGR"], col["NOM_SEGLOGR"], col["NUM_ENDERECO"]
            i_kind, i_hood = col["NOM_TIPO_SEGLOGR"], col["DSC_LOCALIDADE"]
            i_lat, i_lng, i_level = col["LATITUDE"], col["LONGITUDE"], col["NV_GEO_COORD"]
            for r in rows:
                if len(r) <= i_level or r[i_level] not in ("1", "2"):
                    continue
                raw_key = (r[i_title], r[i_name])
                key = keys.get(raw_key)
                if key is None:
                    key = keys[raw_key] = street_key(f"{r[i_title]} {r[i_name]}")
                if not key or key.rsplit(" ", 1)[-1] not in last:
                    continue
                try:
                    number = int(r[i_num])
                    lat, lng = float(r[i_lat]), float(r[i_lng])
                except ValueError:
                    continue
                if number > 0:
                    for text in (r[i_kind], r[i_hood]):
                        if text not in plain:
                            plain[text] = " ".join(tokens(text))
                    streets.setdefault(key, []).append(Point(number, lat, lng, plain[r[i_kind]], plain[r[i_hood]]))
    for pts in streets.values():
        pts.sort()
    return streets


def match_street(key: str, streets: Dict[str, List[Point]]) -> Optional[str]:
    """A rua do cadastro com esta chave: igual, ou a mais parecida com o mesmo último nome."""
    if key in streets:
        return key
    last = key.split()[-1]
    close = [c for c in difflib.get_close_matches(key, list(streets), n=5, cutoff=NAME_CUTOFF)
             if c.split()[-1] == last]
    return close[0] if close else None


def _places(points: Iterable[Point]) -> List[List[Point]]:
    """Os endereços separados por lugar: num grupo, cada um tem outro a até SAME_STREET_M; entre grupos, ninguém."""
    count = Counter(points)                    # um prédio repete o mesmo endereço centenas de vezes
    unique = sorted(count)
    grid = Grid(SAME_STREET_M, ((p.lat, p.lng, i) for i, p in enumerate(unique)))
    seen = [False] * len(unique)
    out = []
    for start in range(len(unique)):
        if seen[start]:
            continue
        seen[start] = True
        group = [start]
        for i in group:                        # cresce enquanto acha vizinho
            for _, j in grid.within(unique[i].lat, unique[i].lng):
                if not seen[j]:
                    seen[j] = True
                    group.append(j)
        out.append([unique[i] for i in sorted(group) for _ in range(count[unique[i]])])
    return out


def _choose(places: List[List[Point]], number: int, kind: str, about: str) -> Optional[List[Point]]:
    """Entre lugares com a rua desse nome, o de que o texto fala: o do tipo escrito ("AV." não é a rua), o do bairro
    citado, o que tem o número exato ou, se nenhum tem, o que tem números dos dois lados do procurado. None se ainda
    sobra mais de um: sem prova, nenhum ponto."""
    for proof in (lambda p: p.kind == kind,
                  lambda p: p.hood and f" {p.hood} " in f" {about} ",
                  lambda p: p.number == number):
        proven = [g for g in places if any(map(proof, g))]
        if len(proven) == 1:
            return proven[0]
        places = proven or places
    if not proven:
        places = [g for g in places if g[0].number < number < g[-1].number]
    return places[0] if len(places) == 1 else None


def locate_number(points: Iterable[Point], number: int, kind: str = "", about: str = "",
                  ) -> Optional[Tuple[float, float]]:
    """(lat, lng) do número na rua: a mediana dos endereços com esse número; sem ele, entre o
    menor e o maior mais próximos (interpolado), ou o do mais próximo. None se o cadastro não tem
    endereço a até MAX_NUMBER_GAP do número, ou se tem em mais de um lugar do município e nada diz
    qual é: `kind` é o tipo do logradouro escrito no local ("AVENIDA") e `about`, o resto do texto."""
    places = _places(p for p in points if abs(p.number - number) <= MAX_NUMBER_GAP)
    place = _choose(places, number, kind, about) if len(places) > 1 else places[0] if places else None
    if place is None:
        return None
    same = [p for p in place if p.number == number]
    if same:
        return statistics.median(p.lat for p in same), statistics.median(p.lng for p in same)
    lower = [p for p in place if p.number < number]
    upper = [p for p in place if p.number > number]
    if lower and upper:
        a, b = lower[-1], upper[0]
        t = (number - a.number) / (b.number - a.number)
        return a.lat + t * (b.lat - a.lat), a.lng + t * (b.lng - a.lng)
    nearest = lower[-1] if lower else upper[0]
    return nearest.lat, nearest.lng


def crossing_point(a: List[Point], b: List[Point], kinds: Tuple[str, str] = ("", "")) -> Optional[Tuple[float, float]]:
    """(lat, lng) do cruzamento: o meio do par de endereços mais próximos entre as duas ruas; None
    se nenhum par fica a até MAX_CROSSING_GAP_M (as ruas não se cruzam, ou não há endereço perto).
    `kinds`: os tipos escritos no local; valem antes das ruas de mesmo nome e outro tipo, que em São
    Paulo punham o cruzamento da Avenida Brasil com a Rua Colômbia a 12 km de lá."""
    typed = [[p for p in street if p.kind == kind] or street for street, kind in zip((a, b), kinds)]
    if len(typed[0]) + len(typed[1]) < len(a) + len(b):
        point = crossing_point(typed[0], typed[1])
        if point:
            return point
    import numpy as np

    pa = np.array([(p[1], p[2]) for p in a])
    pb = np.array([(p[1], p[2]) for p in b])
    m_lat = 111_195.0
    m_lng = m_lat * float(np.cos(np.radians(pa[0, 0])))
    best: Optional[Tuple[float, Tuple[float, float]]] = None
    for start in range(0, len(pa), 2000):          # em blocos: a matriz inteira de uma avenida longa não cabe
        chunk = pa[start:start + 2000]
        d = np.hypot((chunk[:, None, 0] - pb[None, :, 0]) * m_lat, (chunk[:, None, 1] - pb[None, :, 1]) * m_lng)
        i, j = np.unravel_index(int(d.argmin()), d.shape)
        if best is None or d[i, j] < best[0]:
            best = (float(d[i, j]), ((chunk[i, 0] + pb[j, 0]) / 2, (chunk[i, 1] + pb[j, 1]) / 2))
    if best is None or best[0] > MAX_CROSSING_GAP_M:
        return None
    return float(best[1][0]), float(best[1][1])
