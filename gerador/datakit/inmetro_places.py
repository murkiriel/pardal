"""O medidor do Inmetro pelo endereço, para a lista de prefeitura que não traz a série (Juiz de Fora, Joinville).

A prefeitura e o Inmetro escrevem o local quase do mesmo jeito ("Av. Almirante Jaceguay próx. nº 3261" e "AV. ALMIRANTE
JACEGUAY, PRÓX. AO N° 3261"): o mesmo lugar é a mesma rua (common/address.py) com o número de porta a até NUMBER_SLACK, ou o
mesmo cruzamento. O sentido é o par de pontos ("Bairro - Centro", "NORTE / SUL", "N/S"), e não vira rumo.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Collection, List, Optional, Tuple

from datakit.common.address import parse_crossing, parse_number, same_street
from datakit.sources.inmetro import Meter

# Número de porta de um e do outro podem diferir um pouco (4001 no cadastro, 4000 no Inmetro). Radares diferentes da mesma
# avenida, no mesmo sentido, estão bem mais longe (4395 e 4466).
NUMBER_SLACK = 10

_POINTS = {"N": "NORTE", "S": "SUL", "L": "LESTE", "O": "OESTE", "NE": "NORDESTE", "NO": "NOROESTE", "SE": "SUDESTE",
           "SO": "SUDOESTE"}
_WORDS = "BAIRRO|CENTRO|NORDESTE|NOROESTE|SUDESTE|SUDOESTE|NORTE|SUL|LESTE|OESTE"
_WAY = re.compile(rf"\b({_WORDS}|NE|NO|SE|SO|N|S|L|O)\s*[-/]\s*({_WORDS}|NE|NO|SE|SO|N|S|L|O)\b", re.I)
# "próx. a Rua Sombrio": a segunda rua é a referência que distingue o lugar, como num cruzamento
_NEAR_STREET = re.compile(r"^(?P<street>[^,]+?)\s*,?\s*\bPROX(?:IMO|\.)?\s+(?:A|DA|AO)?\s*(?P<other>(?:RUA|R\.|AV\.?|AVENIDA)\s.+)$", re.I)


# "próx. 1754": o número sem o "nº"
_NEAR_NUMBER = re.compile(r"^(?P<street>[^,]+?)\s*,?\s*\bPROX(?:IMO|\.)?\s+(?:AO?\s+)?(?P<number>\d{1,2}\.?\d{3}|\d{1,3})$", re.I)
_FIFTEEN = re.compile(r"\bQUINZE DE NOVEMBRO\b", re.I)


@dataclass(frozen=True)
class Place:
    """Onde o radar fica: a rua (chave de common/address.py) e o número de porta, ou a rua que ela cruza."""
    street: str
    number: Optional[int] = None
    crossing: Optional[str] = None


Lane = Tuple[Meter, Place, Optional[str], Optional[int]]   # (medidor, lugar, sentido, velocidade)


def plain(text: str) -> str:
    """Sem acento, sem as marcas de direção invisíveis, com um tipo só de traço e "XV de Novembro" de um jeito só."""
    text = text.replace("–", "-").replace("—", "-").replace("¿", "-").replace("º", "o").replace("°", "o")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()   # "¿": o traço que o Inmetro perdeu
    return _FIFTEEN.sub("XV de Novembro", text)


def way(text: str) -> Optional[str]:
    """"NORTE/SUL", "BAIRRO/CENTRO"... do texto, ou None. As letras soltas viram o ponto inteiro."""
    m = _WAY.search(plain(text))
    if not m:
        return None
    a, b = (_POINTS.get(x.upper(), x.upper()) for x in m.groups())
    return f"{a}/{b}"


def without_way(text: str) -> str:
    """O endereço sem o sentido escrito junto ("... - NORTE/SUL")."""
    return _WAY.sub(" ", plain(text)).strip(" -")


def place(text: str) -> Optional[Place]:
    text = plain(text).strip()
    numbered = parse_number(text)
    if numbered:
        return Place(numbered[0], number=numbered[1])
    bare = _NEAR_NUMBER.match(text)
    if bare:
        numbered = parse_number(f"{bare['street']}, {bare['number']}")
        if numbered:
            return Place(numbered[0], number=numbered[1])
    near = _NEAR_STREET.match(text)
    crossing = parse_crossing(f"{near['street']} X {near['other']}" if near else text)
    return Place(crossing[0], crossing=crossing[1]) if crossing else None


def same_place(a: Place, b: Place, skip: Collection[str] = ()) -> bool:
    """`skip`: palavras que não distinguem ruas (same_street)."""
    if a.number is not None and b.number is not None:
        return abs(a.number - b.number) <= NUMBER_SLACK and same_street(a.street, b.street, skip)
    if a.crossing and b.crossing:
        return any(same_street(a.street, x, skip) and same_street(a.crossing, y, skip)
                   for x, y in ((b.street, b.crossing), (b.crossing, b.street)))
    return False


def lanes(meters: List[Meter], city: str, valid: bool = True) -> List[Lane]:
    """As faixas dos medidores fixos da cidade, só os em dia (`valid`) ou todos os que o Inmetro lista. O lugar é o do medidor, salvo quando a faixa traz o dela
    ("AV. BARÃO DO RIO BRANCO, 1192 - BAIRRO/CENTRO")."""
    out: List[Lane] = []
    for m in meters:
        if not (m.fixed and m.city == city and (m.valid or not valid)):
            continue
        whole = place(m.local)
        for text, speed in m.lanes:
            direction = way(text)
            where = place(without_way(text)) or whole
            if where:
                out.append((m, where, direction, speed))
    return out
