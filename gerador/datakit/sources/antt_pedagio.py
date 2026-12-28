"""ANTT — dataset "Praça de Pedágio" (concessões federais) -> praças de pedágio.

CSV com latitude/longitude prontos, delimitado por ';', encoding latin-1. Só as 'Ativo' com ponto no Brasil. O nome da
praça vai junto ("P2 GOIANÁPOLIS"); a que tem "free flow" no nome é pórtico eletrônico (paga sem parar) e vira
FREE_FLOW, as outras PLAZA. Até 28/12/2026 só valia escrito em duas palavras, e "P9 FREEFLOW VITORINO", "P8 FREEFLOW AMPERE" e
os dois "FREEFLOW SANTA LUCIA" saíam como praça com cabine. Os "Validador" de Rolândia são pórticos do mesmo sistema (dizem quem
só cruzou o trecho urbano, que não paga). Sem preço: as tabelas de tarifa da ANTT por concessionária estão desatualizadas.
"""
from __future__ import annotations

import csv
import io
import re
from typing import List

from datakit.common import Toll
from datakit.sources._http import ckan_resources, get_bytes, in_br, newest, to_float

CKAN = "https://dados.antt.gov.br/api/3/action/package_show?id=praca-de-pedagio"
_FREE_FLOW = re.compile(r"free\s*-?\s*flow|^validador\b", re.I)


def decode(raw: bytes) -> str:
    return raw.decode("latin-1")


def toll(lat: float, lng: float, name: str) -> Toll:
    name = name.strip(" _")          # "Free Flow Marialva_"
    return Toll(lat, lng, "FREE_FLOW" if _FREE_FLOW.search(name) else "PLAZA", name, "ANTT")


def parse(text: str) -> List[Toll]:
    out: List[Toll] = []
    for row in csv.DictReader(io.StringIO(text), delimiter=";"):
        if (row.get("situacao") or "").strip().lower() != "ativo":
            continue
        lat, lng = to_float(row.get("latitude")), to_float(row.get("longitude"))
        if lat is None or lng is None or not in_br(lat, lng):
            continue
        out.append(toll(lat, lng, row.get("praca_de_pedagio") or ""))
    return out


def load() -> List[Toll]:
    """As praças ativas do CSV mais novo do dataset."""
    res = newest(ckan_resources(CKAN), "CSV", "dados dos pra")
    return parse(decode(get_bytes(res["url"])))
