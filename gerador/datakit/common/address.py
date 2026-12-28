"""Endereço escrito à mão -> nome de rua comparável, número de porta e cruzamento.

O Inmetro registra o local de cada medidor como texto livre ("AV. CABO BRANCO, Nº 2300",
"AV. T 7 X AV. CASTELO BRANCO", "R. ADALGISA CARNEIRO CAVALCANTI, 110 METRO ANTES DO Nº1431"). Aqui
sai o que dá para procurar num cadastro de endereços (sources/cnefe.py): a chave da rua (sem
acento, abreviaturas expandidas, sem o tipo do logradouro) e o número, ou as duas ruas de um
cruzamento. As duas formas somam 66% dos locais só com endereço (medição em FONTES.md).

As listas das prefeituras escrevem do mesmo jeito, com o sentido no fim ("AV. DOS ESTADOS X RUA SÃO JOSÉ - SENTIDO SANTO
ANDRÉ/SCS"): `cited_streets` tira as ruas do lugar e `same_street` compara dois jeitos de escrever a mesma.
"""
from __future__ import annotations

import difflib
import re
import unicodedata
from typing import Collection, List, Optional, Tuple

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

# Número de porta: depois de vírgula, "N", "Nº", "NUMERO". Não é número de porta a vírgula de um
# decimal ("A MAIS 24,7 METROS", "KM 9,5") nem uma distância ("2 METROS APÓS A AV. …"): medido em São
# Paulo, esses casos punham o radar a centenas de metros, no número 5 ou 7 da avenida.
_NUMBER = re.compile(
    r"(?:(?<!\d),|\bN[º°o.]?(?=[\s\d])|\bNUMERO\b|\bNUM\b\.?)\s*(?:EM FRENTE AO?\s*)?(?:N[º°o.]?\s*)?"
    r"(\d{1,3}\.\d{3}|\d{1,5})\b(?![.,]\d)(?!\s*(?:M|MT|MTS|METRO|METROS|KM)\b)",
    re.I)
_CROSSING = re.compile(r"\s+X\s+|\s+ESQUINA COM(?: A)?\s+|\s+COM\s+", re.I)
_PARENS = re.compile(r"\([^)]*\)")
_AFTER_STREET = re.compile(r"\b(EM FRENTE|PROX\w*|ENTRE|OPOSTO|ALTURA|ALT)\b.*$", re.I)
_DIRECTION = re.compile(r"[\s,.:-]*\bSENT(?:IDO)?\b.*$", re.I)
_DOOR = re.compile(r"[\s.]+N[º°o.]*\s*\d.*$", re.I)
_LINKS = frozenset(("DE", "DO", "DA", "DOS", "DAS", "E"))   # as ligações do nome não distinguem ruas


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


def after_street(local: str) -> str:
    """O que vem depois da rua, comparável; é onde o bairro aparece: "R. POSSE, 184, BAIRRO FÁTIMA - SENTIDO CENTRO" dá
    "184 BAIRRO FATIMA". O sentido e os parênteses ficam de fora: "SENTIDO CENTRO" não diz que o lugar é no Centro."""
    parts = re.split(r"\s-\s|,", _DIRECTION.sub("", _PARENS.sub(" ", local)), maxsplit=1)
    return " ".join(tokens(parts[1])) if len(parts) == 2 else ""


def parse_number(local: str) -> Optional[Tuple[str, int]]:
    """(chave da rua, número) de "RUA TAL, Nº 123"; None se o texto não tem número de porta."""
    s = _PARENS.sub(" ", local)
    m = _NUMBER.search(s)
    if not m:
        return None
    number = int(m.group(1).replace(".", ""))
    key = street_key(_street_part(s[:m.start()]))
    return (key, number) if key and number > 0 else None


def _corners(local: str) -> List[str]:
    """Os pedaços do texto de cada lado do cruzamento; um só se ele não fala de cruzamento."""
    return [p.strip() for p in _CROSSING.split(_PARENS.sub(" ", local), maxsplit=1)]


def parse_crossing(local: str) -> Optional[Tuple[str, str]]:
    """(chave da rua A, chave da rua B) de "RUA A X RUA B" / "RUA A ESQUINA COM RUA B"."""
    parts = _corners(local)
    if len(parts) != 2:
        return None
    a, b = (street_key(re.split(r"\s-\s|,", p)[0]) for p in parts)
    return (a, b) if a and b and a != b else None


def crossing_types(local: str) -> Tuple[str, str]:
    """O tipo do logradouro escrito em cada rua do cruzamento ("AV. BRASIL X RUA COLOMBIA" -> "AVENIDA", "RUA")."""
    a, b = (*_corners(local), "")[:2]
    return street_type(a), street_type(b)


def cited_streets(local: str) -> Tuple[str, ...]:
    """Chaves das ruas que o texto dá como o lugar: as duas de um cruzamento, ou uma só. O que vem depois da rua é
    referência, não lugar: "AV. DOS ESTADOS, 90 METROS APÓS RUA TELAVIVE" fica na dos Estados."""
    text = _DIRECTION.sub("", _PARENS.sub(" ", local))
    keys = (street_key(_DOOR.sub("", _street_part(part))) for part in _CROSSING.split(text))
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
