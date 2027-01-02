#!/usr/bin/env python3
"""Radares ativos perto de um ponto, da release mais recente do Pardal.

    python3 radares_perto.py UF LAT LNG [KM]
    python3 radares_perto.py GO -16.6800 -49.2550 1.5

Baixa o pardal-<UF>.zip, confere o sha256 e lê o radares.csv de dentro dele, sem gravar nada no disco.
Só a biblioteca padrão. Dados ODbL 1.0, © colaboradores do OpenStreetMap e as fontes do README.
"""
import csv
import hashlib
import io
import math
import sys
import urllib.request
import zipfile

BASE = "https://github.com/Murkiriel/pardal/releases/latest/download"


def metres(lat1, lng1, lat2, lng2):
    """Distância em metros (haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2)
    return 12_742_000 * math.asin(math.sqrt(a))


def check(data, sums, name):
    """Levanta erro se o sha256 de `data` não é o que o SHA256SUMS.txt diz para `name`."""
    expected = {line.split()[1]: line.split()[0] for line in sums.splitlines() if line.strip()}.get(name)
    if hashlib.sha256(data).hexdigest() != expected:
        raise SystemExit(f"{name}: o sha256 não confere; baixe de novo")


def near(rows, lat, lng, km):
    """[(metros, linha)] dos radares ativos a até `km`, do mais perto ao mais longe."""
    found = [(metres(lat, lng, float(r["lat"]), float(r["lng"])), r) for r in rows if r["active"] != "0"]
    return sorted((x for x in found if x[0] <= km * 1000), key=lambda x: x[0])


def download(name):
    with urllib.request.urlopen(f"{BASE}/{name}", timeout=60) as response:
        return response.read()


def main(argv):
    if len(argv) not in (3, 4):
        raise SystemExit(__doc__)
    uf, lat, lng = argv[0].upper(), float(argv[1]), float(argv[2])
    km = float(argv[3]) if len(argv) == 4 else 2.0
    name = f"pardal-{uf}.zip"
    data = download(name)
    check(data, download("SHA256SUMS.txt").decode(), name)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        rows = list(csv.DictReader(io.StringIO(z.read(f"{uf}/radares.csv").decode("utf-8"))))
    found = near(rows, lat, lng, km)
    for distance, r in found:
        limit = f"{r['limit_kmh']} km/h" if r["limit_kmh"] else "sem limite informado"
        kind = "avanço de sinal" if r["kind"] == "RED_LIGHT" else "radar"
        print(f"{distance:6.0f} m  {kind}, {limit}  ({r['source']})  {r['lat']},{r['lng']}")
    print(f"{len(found)} radares ativos a até {km:g} km")


if __name__ == "__main__":
    main(sys.argv[1:])
