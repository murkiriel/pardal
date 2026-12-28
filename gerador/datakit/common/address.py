"""Endereço escrito à mão -> nome de rua comparável, número de porta e cruzamento.

O Inmetro registra o local de cada medidor como texto livre ("AV. CABO BRANCO, Nº 2300",
"AV. T 7 X AV. CASTELO BRANCO", "R. ADALGISA CARNEIRO CAVALCANTI, 110 METRO ANTES DO Nº1431"). Aqui
sai o que dá para procurar num cadastro de endereços (sources/cnefe.py): a chave da rua (sem
acento, abreviaturas expandidas, sem o tipo do logradouro) e o número, ou as duas ruas de um
cruzamento. As duas formas somam 69% dos locais só com endereço (medição em FONTES.md).

As listas das prefeituras escrevem do mesmo jeito, com o sentido no fim ("AV. DOS ESTADOS X RUA SÃO JOSÉ - SENTIDO SANTO
ANDRÉ/SCS"): `cited_streets` tira as ruas do lugar e `same_street` compara dois jeitos de escrever a mesma.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from typing import Collection, List, NamedTuple, Optional, Tuple

# Tipo do logradouro: não entra na chave (o Inmetro escreve "AV.", o cadastro "AVENIDA" num campo à parte).
STREET_TYPES = {"AVENIDA", "RUA", "ALAMEDA", "PRACA", "RODOVIA", "ESTRADA", "TRAVESSA", "VIA", "LARGO",
                "VIADUTO", "TUNEL", "BECO", "VIELA", "LADEIRA", "PARQUE", "CORREDOR"}
ABBREVIATIONS = {
    "AV": "AVENIDA", "AVE": "AVENIDA", "A": "AVENIDA", "R": "RUA", "AL": "ALAMEDA", "PC": "PRACA", "PCA": "PRACA",
    "ROD": "RODOVIA", "EST": "ESTRADA", "ESTR": "ESTRADA", "TV": "TRAVESSA", "TRAV": "TRAVESSA",
    "DR": "DOUTOR", "DRA": "DOUTORA", "PROF": "PROFESSOR", "PROFA": "PROFESSORA", "PRES": "PRESIDENTE",
    "GOV": "GOVERNADOR", "SEN": "SENADOR", "DEP": "DEPUTADO", "ALM": "ALMIRANTE", "GEN": "GENERAL",
    "GAL": "GENERAL", "CEL": "CORONEL", "CAP": "CAPITAO", "MAL": "MARECHAL", "MAR": "MARECHAL",
    "ENG": "ENGENHEIRO", "PE": "PADRE", "D": "DOM", "STA": "SANTA", "STO": "SANTO", "S": "SAO",
    "BRIG": "BRIGADEIRO", "DES": "DESEMBARGADOR", "MIN": "MINISTRO", "VER": "VEREADOR", "PREF": "PREFEITO",
    "CONS": "CONSELHEIRO", "VISC": "VISCONDE", "TEN": "TENENTE", "SGT": "SARGENTO", "MAJ": "MAJOR",
    "CDE": "CONDE", "NS": "NOSSA SENHORA", "SRA": "SENHORA", "N": "NOSSA", "ALBUQ": "ALBUQUERQUE",
}

_TYPE = "(?:" + "|".join(sorted(STREET_TYPES | {k for k, v in ABBREVIATIONS.items() if v in STREET_TYPES and k != "A"},
                                 key=len, reverse=True)) + r")\b\.?"
_NEXT = rf"(?={_TYPE}\s*\w)"      # a seguir vem outra rua

# As expressões abaixo leem o texto já sem acento e em maiúsculas (`_plain`): até 28/12/2026 elas liam o texto cru, e nem
# "NÚMERO 1315" nem "PRÓXIMO AO Nº 2838" eram entendidos.
# Número de porta: depois de vírgula, "N", "Nº", "N.º", "NR" ou "NUMERO"; ou, sem nada disso, de "PRÓX.", "PX", "OPOSTO AO"...
# Não é número de porta a vírgula de um decimal ("A MAIS 24,7 METROS", "KM 9,5") nem uma distância ("2 METROS APÓS A AV. …"):
# medido em São Paulo, esses casos punham o radar a centenas de metros, no número 5 ou 7 da avenida.
_DIGITS = r"(\d{1,3}\.\d{3}|\d{1,5})\b(?![.,]\d)(?!\s*(?:M|MT|MTS|METRO|METROS|KM)\b)"
_N = r"N(?:[º°O.]{1,2}|R\.?)?"
_NUMBER = re.compile(
    rf"(?:(?<!\d),|\b{_N}(?=[\s\d])|\bNUMERO\b|\bNUM\b\.?)\s*(?:EM FRENTE AO?\s*)?(?:{_N}\s*)?{_DIGITS}"
    r"|\b(?:PROX(?:IMO)?\b|PX(?=[\s.\d])|EM FRENTE\b|OPOSTO\b|DEFRONTE\b|ALT(?:URA)?\b)\.?\s*(?:(?:AO?|DO)\s+)?(?=\d\d|\d$)"
    rf"{_DIGITS}(?!\s*(?:DE|BPM|DP)\b)")
# O número logo depois do nome: "AV. PROTÁSIO ALVES 8415", "AV. PADRE CACIQUE - 1800". Com km no texto, é o de uma rodovia
# ("ROD. CASTELO BRANCO - SPA 307/330 - KM 2").
_BARE_NUMBER = re.compile(rf"^(?!.*\bKM)[^,\d]*[A-Z]{{3,}}\.?(?:\s+-)?\s+(?=\d{{3}}){_DIGITS}(?=\s*(?:$|[-,/]))")
# Cruzamento: "X", "ESQUINA COM", "COM" e, antes de outra rua, "CRUZ. C/", "INTERSEÇÃO", "ESQ.", "C/" e "/".
_CORNER = re.compile(
    r"\s+X\s+|\s+ESQUINA COM(?: A)?\s+|\s+COM\s+"
    r"|[\s,-]+(?:(?:CRUZAMENTO|CRUZ(?:\.|(?=\s+C/))|INTERSECAO|ESQ(?:UINA)?\b\.?)\s*(?:COM\s+|C/\s*)?|C/\s*)(?:AS?\s+)?"
    + _NEXT)
_SLASH = re.compile(rf"\s*/\s*{_NEXT}")
_CROSSING = re.compile(f"{_CORNER.pattern}|{_SLASH.pattern}")
_PARENS = re.compile(r"\([^)]*\)")
_AFTER_STREET = re.compile(r"\b(?:EM FRENTE|PROX\w*|PX\d*|ENTRE|OPOSTO|DEFRONTE|ALTURA|ALT|FX|FAIXA)\b.*$")
_LANDMARK = re.compile(rf"^(?:PROX(?:IMO)?|PX)\b\.?\s*(?:(?:AO?|DA)\s+)?{_NEXT}")   # "AV. A X PRÓX. À RUA B": é a rua B
_DIRECTION = re.compile(r"[\s,.:-]*\bSENT(?:IDO)?\b.*$")
_WAY = re.compile(r"\b[BCNSLO]{1,2}\s?/\s?[BCNSLO]{1,2}\b")     # o sentido pelas iniciais: "AV. IPIRANGA L/O X RUA SILVA SÓ"
_COMMENDER = re.compile(rf"^({_TYPE})\s*COM\b\.?\s*(?=\w)")       # "AV. COM. FRANCO": o comendador, não um cruzamento
_LINKS = frozenset(("DE", "DO", "DA", "DOS", "DAS", "E"))   # as ligações do nome não distinguem ruas
_DASHES = str.maketrans("–—¿", "---")                       # "¿": o traço que o arquivo do Inmetro perdeu


class Door(NamedTuple):
    """"AV. LONDRES, 20 - MONTANHÃO": a chave da rua, o número, o tipo escrito ("AVENIDA") e o que vem depois da rua."""
    street: str
    number: int
    kind: str
    about: str


def _plain(text: str) -> str:
    """Maiúsculas, sem acento e com um tipo só de traço ("Nº" continua "Nº"); sem os parênteses nem o sentido pelas iniciais."""
    marks = unicodedata.normalize("NFD", text.translate(_DASHES).upper())
    s = "".join(c for c in marks if not unicodedata.combining(c))
    return _COMMENDER.sub(r"\1 COMENDADOR ", _WAY.sub(" ", _PARENS.sub(" ", s)).strip())


def tokens(text: str) -> List[str]:
    """Palavras em maiúsculas, sem acento nem pontuação, com as abreviaturas expandidas."""
    s = unicodedata.normalize("NFKD", text.upper()).encode("ascii", "ignore").decode()
    return [ABBREVIATIONS.get(t, t) for t in re.sub(r"[^A-Z0-9 ]", " ", s).split()]


def street_key(text: str) -> str:
    """Chave da rua: título e nome, sem o tipo ("AV. PROF. X" e "AVENIDA PROFESSOR X" dão o mesmo)."""
    return " ".join(t for t in " ".join(tokens(text)).split() if t not in STREET_TYPES)


def street_type(text: str) -> str:
    """O tipo do logradouro com que o texto começa ("AV. PROF. X" -> "AVENIDA"); "" se não começa por um."""
    first = tokens(text)[:1]
    return first[0] if first and first[0] in STREET_TYPES else ""


def _street_part(text: str) -> str:
    return _AFTER_STREET.sub("", re.split(r"\s-\s|,", text)[0])


def _until_number(text: str) -> Tuple[str, Optional[int]]:
    """(o texto até o número de porta, o número); (o texto, None) se não há."""
    m = _NUMBER.search(text)
    if m:
        return text[:m.start()], int((m[1] or m[2]).replace(".", ""))
    m = _BARE_NUMBER.search(text)
    return (text[:m.start(1)], int(m[1].replace(".", ""))) if m else (text, None)


def after_street(local: str) -> str:
    """O que vem depois da rua, comparável; é onde o bairro aparece: "R. POSSE, 184, BAIRRO FÁTIMA - SENTIDO CENTRO" dá
    "184 BAIRRO FATIMA". O sentido e os parênteses ficam de fora: "SENTIDO CENTRO" não diz que o lugar é no Centro."""
    parts = re.split(r"\s-\s|,", _DIRECTION.sub("", _plain(local)), maxsplit=1)
    return " ".join(tokens(parts[1])) if len(parts) == 2 else ""


def parse_door(local: str) -> Optional[Door]:
    """A rua e o número de "RUA TAL, Nº 123"; None se o texto não tem número de porta, ou se ele vem depois de um cruzamento
    ("RUA A X RUA B, 123"): não se sabe de qual das duas é. Depois de uma barra é o da segunda: em "RUA ISRAEL, LATERAL DO
    MERCADO / AVENIDA SÃO PEDRO, 1332", o da São Pedro (a 14 m do cruzamento; o da Israel, a 2,8 km)."""
    text = _plain(local)
    before, number = _until_number(text)
    if not number or _CORNER.search(before):
        return None
    start = max((m.end() for m in _SLASH.finditer(before)), default=0)
    key = street_key(_street_part(before[start:]))
    return Door(key, number, street_type(text[start:]), after_street(text[start:])) if key else None


def parse_number(local: str) -> Optional[Tuple[str, int]]:
    """(chave da rua, número) de "RUA TAL, Nº 123" (parse_door)."""
    door = parse_door(local)
    return (door.street, door.number) if door else None


def _corners(local: str) -> List[str]:
    """As ruas de cada lado do cruzamento; uma só se o texto não fala de cruzamento."""
    text = _plain(local)
    parts = _CROSSING.split(_DIRECTION.sub("", text), maxsplit=1)
    if len(parts) == 1:
        parts = _CROSSING.split(text, maxsplit=1)       # "AV. A SENTIDO CENTRO X RUA B"
    return [_street_part(_LANDMARK.sub("", _DIRECTION.sub("", p).strip())) for p in parts]


def parse_crossing(local: str) -> Optional[Tuple[str, str]]:
    """(chave da rua A, chave da rua B) de "RUA A X RUA B" / "RUA A ESQUINA COM RUA B"."""
    parts = _corners(local)
    if len(parts) != 2:
        return None
    a, b = map(street_key, parts)
    return (a, b) if a and b and a != b else None


def crossing_types(local: str) -> Tuple[str, str]:
    """O tipo do logradouro escrito em cada rua do cruzamento ("AV. BRASIL X RUA COLOMBIA" -> "AVENIDA", "RUA")."""
    a, b = (*_corners(local), "")[:2]
    return street_type(a), street_type(b)


def cited_streets(local: str) -> Tuple[str, ...]:
    """Chaves das ruas que o texto dá como o lugar: as duas de um cruzamento, ou uma só. O que vem depois da rua é
    referência, não lugar: "AV. DOS ESTADOS, 90 METROS APÓS RUA TELAVIVE" fica na dos Estados."""
    parts = _CROSSING.split(_DIRECTION.sub("", _plain(local)))
    keys = (street_key(_street_part(_until_number(_LANDMARK.sub("", p.strip()))[0])) for p in parts)
    return tuple(dict.fromkeys(k for k in keys if k))


def same_word(a: str, b: str) -> bool:
    """A mesma palavra, com folga para a grafia. O tamanho descarta quase todos os pares sem comparar letra por letra."""
    if a == b:
        return True
    return 2 * min(len(a), len(b)) >= 0.85 * (len(a) + len(b)) and difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def same_street(a: str, b: str, skip: Collection[str] = ()) -> bool:
    """Duas chaves da mesma rua escrita de dois jeitos: as palavras do nome mais curto aparecem no outro, na ordem, e o
    último nome é o mesmo ("RIO BRANCO" e "BARAO DO RIO BRANCO"), com folga para a grafia ("KUBITSCHECK" e "KUBITSCHEK") e
    para a inicial ("GIOVANNI B PIRELLI" e "GIOVANNI BATTISTA PIRELLI"). `skip`: palavras que não contam."""
    short, long = sorted(([w for w in k.split() if w not in _LINKS and w not in skip] for k in (a, b)), key=len)
    if not short or not same_word(short[-1], long[-1]):
        return False
    rest = iter(long)
    return all(any(same_word(x, y) or (1 in (len(x), len(y)) and x[0] == y[0]) for y in rest) for x in short)
