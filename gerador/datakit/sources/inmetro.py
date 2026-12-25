"""Inmetro — PSIE, medidores de velocidade aferidos (todo o país, todos os órgãos).

`https://servicos.rbmlq.gov.br/dados-abertos/{UF}/medidores.json`, mensal, Creative Commons
(metadados em dados-abertos/metadados_medidores_velocidade.pdf). Sem coordenada: o local é
texto ("GO-469, KM 027+244M" ou um endereço). Aqui só vira `Meter`; quem casa com os
radares conhecidos é `datakit.inmetro_status`.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Optional, Tuple

from datakit.common.lrs import parse_km, parse_road
from datakit.common.ufs import UF_BBOX
from datakit.sources._http import describe, get_bytes

URL = "https://servicos.rbmlq.gov.br/dados-abertos/{uf}/medidores.json"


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


def load(raw_dir: str, today: Optional[date] = None) -> List[Meter]:
    """Todas as UFs. A que falha no download usa a cópia guardada (aviso) ou, sem cópia, fica de fora (falha).

    A cópia é julgada na data dela, e não na de hoje: a aferição vale um ano e é renovada o tempo todo, mas a cópia
    parada não vê a renovação. Com a data de hoje os medidores dela venceriam aos poucos, e o inmetro_status daria por
    desligados radares que ninguém desligou (FONTES.md, "Inmetro fora do ar")."""
    today = today or date.today()
    folder = os.path.join(raw_dir, "inmetro")
    os.makedirs(folder, exist_ok=True)
    meters: List[Meter] = []
    for uf in sorted(UF_BBOX):
        if uf == "DF":
            continue  # não há arquivo do DF (404 sempre): os medidores de Brasília estão no de GO
        path = os.path.join(folder, f"{uf}.json")
        as_of = today
        try:
            data = get_bytes(URL.format(uf=uf))
            with open(path, "wb") as f:
                f.write(data)
        except Exception as e:  # noqa: BLE001
            from datakit import failures
            if not os.path.exists(path):
                failures.record(f"Inmetro {uf}", e)
                continue
            as_of = min(today, date.fromtimestamp(os.path.getmtime(path)))
            when = as_of.isoformat()
            failures.warn(f"Inmetro {uf}", f"download falhou ({describe(e)}); usada a cópia de {when}",
                          copy_date=when, reason=f"download falhou ({describe(e)})")
        try:
            with open(path, encoding="utf-8-sig") as f:
                records = json.load(f)
        except ValueError:
            continue  # cópia corrompida/não-JSON: melhor sem esta UF do que parar o build
        meters.extend(parse(records, uf, as_of))
    return meters
