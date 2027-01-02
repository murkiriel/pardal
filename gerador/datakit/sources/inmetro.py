"""Inmetro — PSIE, medidores de velocidade aferidos (todo o país, todos os órgãos).

`https://servicos.rbmlq.gov.br/dados-abertos/{UF}/medidores.json`, mensal, Creative Commons
(metadados em dados-abertos/metadados_medidores_velocidade.pdf). Sem coordenada: o local é
texto ("GO-469, KM 027+244M" ou um endereço). Aqui só vira `Meter`; quem casa com os
radares conhecidos é `datakit.inmetro_status`.

Quando esse endereço falha, o mesmo dado é pedido em XML ao PSIE, outro servidor do Inmetro (`_Reserve`).
"""
from __future__ import annotations

import json
import os
import re
import time
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple
from xml.etree import ElementTree

from datakit.common.lrs import parse_km, parse_road
from datakit.common.ufs import UF_BBOX
from datakit.sources._http import describe, get_bytes

URL = "https://servicos.rbmlq.gov.br/dados-abertos/{uf}/medidores.json"
RESERVE_URL = "https://psie.inmetro.gov.br/dados-abertos/{uf}/medidores.xml"
XML_ROOT, XML_ITEM = "ArrayOfDadosAbertosMedidoresVelocidade", "DadosAbertosMedidoresVelocidade"
# A reserva só é tentada com a cópia desta idade ou sem cópia: falha de um ou dois dias se resolve sozinha.
RESERVE_AFTER_DAYS = 3
RESERVE_WAIT_S = 120.0     # entre um pedido e outro à reserva


@dataclass(frozen=True)
class Meter:
    uf: str
    municipality: str
    local: str
    fixed: bool
    valid: bool                    # aferição dentro da validade e último resultado "Aprovado"
    road: Optional[Tuple[str, int]]  # ("BR", 60) / ("GO", 469)
    km: Optional[float]
    limit_kmh: Optional[int]       # menor velocidade nominal entre as faixas
    # (sentido como veio, velocidade nominal) de cada faixa; às vezes o sentido traz junto o endereço da faixa
    lanes: Tuple[Tuple[str, Optional[int]], ...] = ()
    serials: Tuple[str, ...] = ()  # as séries do fabricante, pela serial_key

    @property
    def city(self) -> str:
        """O município sem acento, em maiúsculas."""
        return unicodedata.normalize("NFKD", self.municipality.upper()).encode("ascii", "ignore").decode().strip()

    @property
    def state(self) -> str:
        """A UF do lugar, a do km da rodovia. Brasília não tem arquivo no Inmetro: os medidores dela vêm no de Goiás."""
        return "DF" if (self.uf, self.city) == ("GO", "BRASILIA") else self.uf

    @property
    def place(self) -> "MeterPlace":
        """O local como o Inmetro escreve: continua o mesmo quando a aferição é renovada."""
        return (self.uf, self.municipality, self.local)


MeterPlace = Tuple[str, str, str]                            # (UF, município, local)
MeterSpots = Dict[MeterPlace, List[Tuple[float, float]]]     # onde a lista de um órgão põe os medidores do local


def serial_key(serial: str) -> str:
    """Só as letras e os números da série, sem os zeros à esquerda: "000369", "369" e " 369" são a mesma."""
    return re.sub(r"[^A-Z0-9]", "", serial.upper()).lstrip("0")


def parse(records: list, uf: str, today: date) -> List[Meter]:
    out: List[Meter] = []
    for r in records:
        local = str(r.get("LocalVerificacao") or "")
        try:
            valid_until = datetime.strptime(str(r.get("DataValidade") or ""), "%d/%m/%Y").date()
        except ValueError:
            valid_until = None
        valid = valid_until is not None and valid_until >= today and r.get("UltimoResultado") == "Aprovado"
        lanes: List[Tuple[str, Optional[int]]] = []
        for f in r.get("Faixas") or []:
            v = str(f.get("VelocidadeNominal") or "").strip()
            lanes.append((str(f.get("Sentido") or "").strip(), int(v) if v.isdigit() and 20 <= int(v) <= 130 else None))
        speeds = [speed for _, speed in lanes if speed is not None]
        serials = dict.fromkeys(serial_key(str(f.get("NumeroSerie") or "")) for f in r.get("Faixas") or [])
        road = parse_road(local)
        km = parse_km(local) if road else None
        out.append(Meter(
            uf=str(r.get("SiglaUf") or uf).upper(), municipality=str(r.get("Municipio") or ""),
            local=local, fixed=r.get("TipoMedidor") == "Fixo", valid=valid,
            road=road, km=km, limit_kmh=min(speeds) if speeds else None, lanes=tuple(lanes),
            serials=tuple(s for s in serials if s),
        ))
    return out


def _records(data: bytes) -> list:
    """Os registros do arquivo, ou ValueError se ele não é uma lista JSON de registros."""
    records = json.loads(data.decode("utf-8-sig"))
    if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
        raise ValueError("a resposta não é uma lista de medidores")
    return records


def _stored(path: str) -> Optional[list]:
    """Os registros da cópia guardada, ou None sem cópia que se leia."""
    try:
        with open(path, "rb") as f:
            return _records(f.read())
    except (OSError, ValueError):
        return None


def _check(records: list, stored: Optional[list]) -> None:
    """Vale a resposta com medidor e com pelo menos metade dos registros da cópia."""
    least = max(1, len(stored or []) // 2)
    meters = sum(1 for r in records if r.get("LocalVerificacao"))
    if meters < least:
        raise RuntimeError(f"a resposta tem {meters} medidores, menos que o mínimo de {least}")


def _save(path: str, data: bytes) -> None:
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def _download(uf: str, path: str, stored: Optional[list]) -> list:
    """Baixa o arquivo da UF e só então troca a cópia guardada: um 200 com página de bloqueio, lista vazia ou arquivo pela
    metade não a apaga (_check)."""
    data = get_bytes(URL.format(uf=uf))
    records = _records(data)
    _check(records, stored)
    _save(path, data)
    return records


def _from_xml(data: bytes) -> list:
    """Os mesmos registros, do XML da reserva: um elemento por medidor, com as faixas em Faixas/Faixa. ValueError se a
    resposta é outra coisa (a página de erro vem com código 200)."""
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as e:
        raise ValueError(f"a resposta não é XML ({e})") from e
    if root.tag != XML_ROOT:
        raise ValueError("a resposta não é uma lista de medidores")
    records = []
    for item in root.findall(XML_ITEM):
        record: dict = {child.tag: (child.text or "").strip() for child in item if not len(child)}
        record["Faixas"] = [{c.tag: (c.text or "").strip() for c in lane} for lane in item.findall("Faixas/Faixa")]
        records.append(record)
    return records


def _newest(records: list, today: date) -> Optional[date]:
    """O dia da verificação mais nova do arquivo: até onde os dados dele vão. Data no futuro é erro de digitação."""
    newest = None
    for r in records:
        try:
            day = datetime.strptime(str(r.get("DataUltimaVerificacao") or ""), "%d/%m/%Y").date()
        except ValueError:
            continue
        if day <= today and (newest is None or day > newest):
            newest = day
    return newest


class _Reserve:
    """A reserva numa geração. O primeiro pedido, o de SP (o maior, com verificação todo dia), diz se vale perguntar: se
    falha ou não traz nada mais novo que a cópia, não há mais pedidos. Assim um servidor fora do ar, ou parado numa data
    velha, custa um pedido por dia."""

    def __init__(self) -> None:
        self.asked = 0
        self.closed = False

    def get(self, uf: str, path: str, stored: Optional[list], today: date) -> Optional[Tuple[list, date]]:
        """(registros, dia até onde eles vão), já guardados como a cópia da UF; None se a reserva não serve."""
        if self.closed:
            return None
        if stored is not None and (today - date.fromtimestamp(os.path.getmtime(path))).days < RESERVE_AFTER_DAYS:
            return None
        if self.asked:
            time.sleep(RESERVE_WAIT_S)
        self.asked += 1
        try:
            records = _from_xml(get_bytes(RESERVE_URL.format(uf=uf)))
            _check(records, stored)
            until, had = _newest(records, today), _newest(stored or [], today)
            if until is None or (had is not None and until <= had):
                raise RuntimeError("nada mais novo que a cópia guardada")
        except Exception as e:  # noqa: BLE001 — a reserva nunca muda o que aconteceria sem ela
            print(f"[inmetro] {uf}: a reserva não serviu ({describe(e)})")
            self.closed = self.closed or self.asked == 1
            return None
        _save(path, json.dumps(records, ensure_ascii=False).encode("utf-8"))
        # a cópia fica com a data dos dados, e não com a de hoje: é por ela que as próximas gerações julgam as aferições
        stamp = datetime(until.year, until.month, until.day, 12).timestamp()
        os.utime(path, (stamp, stamp))
        return records, until


def load(raw_dir: str, today: Optional[date] = None) -> List[Meter]:
    """Todas as UFs. A que falha no download, ou responde o que não presta (_check), tenta a reserva (_Reserve); sem ela,
    usa a cópia guardada (aviso) ou, sem cópia que se leia, fica de fora (falha).

    A cópia é julgada na data dela, e não na de hoje: a aferição vale um ano e é renovada o tempo todo, mas a cópia
    parada não vê a renovação. Com a data de hoje os medidores dela venceriam aos poucos, e o inmetro_status daria por
    desligados radares que ninguém desligou (FONTES.md, "Inmetro fora do ar")."""
    today = today or date.today()
    folder = os.path.join(raw_dir, "inmetro")
    os.makedirs(folder, exist_ok=True)
    reserve = _Reserve()
    found: Dict[str, List[Meter]] = {}
    ufs = [uf for uf in sorted(UF_BBOX) if uf != "DF"]  # não há arquivo do DF (404 sempre): Brasília vem no de GO
    for uf in sorted(ufs, key=lambda u: u != "SP"):     # SP primeiro, pela reserva
        path = os.path.join(folder, f"{uf}.json")
        as_of = today
        stored = _stored(path)
        try:
            records = _download(uf, path, stored)
        except Exception as e:  # noqa: BLE001
            from datakit import failures
            said = f"download falhou ({describe(e)})"
            other = reserve.get(uf, path, stored, today)
            if other is not None:
                records, as_of = other
                failures.warn(f"Inmetro {uf}", f"{said}; lido do PSIE, com verificações até {as_of.isoformat()}",
                              copy_date=as_of.isoformat(), reason=said)
            elif stored is None:
                failures.record(f"Inmetro {uf}", e)
                continue
            else:
                as_of = min(today, date.fromtimestamp(os.path.getmtime(path)))
                when = as_of.isoformat()
                failures.warn(f"Inmetro {uf}", f"{said}; usada a cópia de {when}", copy_date=when, reason=said)
                records = stored
        found[uf] = parse(records, uf, as_of)
    return [m for uf in ufs for m in found.get(uf, [])]
