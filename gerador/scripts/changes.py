"""O que mudou nos radares desde a release anterior: o anexo mudancas.csv e o resumo na nota.

    python scripts/changes.py antes.zip depois.csv      # aceita radares.csv ou o pardal-brasil-radares.zip

O radares.csv não tem um id que sobreviva a uma mudança de posição, então a comparação é pela posição, em três passos:
    1. linha igual nas duas edições: não mudou;
    2. a até SAME_M, do mesmo tipo ou com uma fonte em comum: é o mesmo radar. Se mudou o tipo, o limite, a situação ou o
       sentido, sai como CHANGED; se mudaram só a fonte ou alguns metros, não é mudança para quem dirige;
    3. do mesmo tipo e com uma fonte em comum, a até MOVED_M: o mesmo radar mudou de lugar (MOVED).
O que sobra da edição nova é NEW, e o que sobra da anterior, REMOVED.
"""
from __future__ import annotations

import csv
import io
import json
import os
import sys
import zipfile
from collections import Counter
from typing import Dict, List, Optional, Sequence, Tuple

GENERATOR_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, GENERATOR_DIR)
from datakit.common.geo import haversine_m  # noqa: E402
from datakit.common.spatial import Grid  # noqa: E402

SAME_M = 30.0        # o mesmo limite que o gerador usa para juntar o radar do OSM com o oficial
MOVED_M = 300.0      # o mesmo limite da trava de queda do publish.py (SAME_PLACE_M)
NAME = "mudancas.csv"
KINDS = ("NEW", "REMOVED", "MOVED", "CHANGED")
# as colunas do radares.csv que, mudando, mudam o aviso na estrada
_ALERT = ("kind", "limit_kmh", "active", "direction_deg", "end_lat", "end_lng")
_NOW = ("lat", "lng", "kind", "limit_kmh", "source", "active", "direction_deg")
_BEFORE = ("lat", "lng", "kind", "limit_kmh", "active", "direction_deg")
COLUMNS = ("change", "uf", *_NOW, *(f"before_{c}" for c in _BEFORE))

Row = Dict[str, str]


def read_radars(path: str) -> List[Row]:
    """As linhas de um radares.csv, solto ou dentro do pardal-brasil-radares.zip (brasil/radares.csv)."""
    if path.endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            text = z.read("brasil/radares.csv").decode("utf-8")
    else:
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    if not rows or not {"lat", "lng", "kind", "source", "active"} <= set(rows[0]):
        raise ValueError(f"{os.path.basename(path)}: não é um radares.csv com linhas")
    return rows


def _at(r: Row) -> Tuple[float, float]:
    return float(r["lat"]), float(r["lng"])


def _sources(r: Row) -> set:
    return set(r["source"].split("+"))


def _pair(old: Dict[int, Row], new: Dict[int, Row], radius: float, match) -> List[Tuple[Row, Row]]:
    """Os pares (antes, depois) que casam, dos mais próximos aos mais distantes, cada linha uma vez só. Tira de `old` e de
    `new` o que casou."""
    grid = Grid(radius, ((*_at(r), i) for i, r in new.items()))
    found = []
    for i, a in old.items():
        for distance, j in grid.within(*_at(a)):
            if match(a, new[j]):
                # empate de distância (dois radares no mesmo poste): vai primeiro o par que menos muda
                differ = sum((a.get(c) or "") != (new[j].get(c) or "") for c in (*_ALERT, "source"))
                found.append((round(distance, 1), differ, i, j))
    out = []
    for _, _, i, j in sorted(found):
        if i in old and j in new:
            out.append((old.pop(i), new.pop(j)))
    return out


def diff(before: Sequence[Row], after: Sequence[Row]) -> List[Row]:
    """As mudanças da edição `before` para a `after`, na ordem (tipo de mudança, latitude, longitude)."""
    def key(r: Row) -> tuple:
        return tuple(sorted(r.items()))

    left = Counter(key(r) for r in before)
    added: List[Row] = []
    for r in after:
        if left[key(r)]:
            left[key(r)] -= 1
        else:
            added.append(r)
    old = dict(enumerate(dict(k) for k, n in left.items() for _ in range(n)))
    new = dict(enumerate(added))

    changes: List[Tuple[str, Optional[Row], Optional[Row]]] = []
    for a, b in _pair(old, new, SAME_M, lambda a, b: a["kind"] == b["kind"] or bool(_sources(a) & _sources(b))):
        if any((a.get(c) or "") != (b.get(c) or "") for c in _ALERT):
            changes.append(("CHANGED", a, b))
    for a, b in _pair(old, new, MOVED_M, lambda a, b: a["kind"] == b["kind"] and bool(_sources(a) & _sources(b))):
        changes.append(("MOVED", a, b))
    changes += [("NEW", None, b) for b in new.values()]
    changes += [("REMOVED", a, None) for a in old.values()]

    out = []
    for change, was, now in changes:
        row = {c: "" for c in COLUMNS}
        row["change"] = change
        shown = now or was
        assert shown is not None
        for c in _NOW:
            row[c] = shown.get(c) or ""
        if was is not None and now is not None:
            for c in _BEFORE:
                row[f"before_{c}"] = was.get(c) or ""
        if change == "CHANGED" and was is not None and now is not None and haversine_m(_at(was), _at(now)) > SAME_M:
            row["change"] = "MOVED"
        out.append(row)
    return sorted(out, key=lambda r: (KINDS.index(r["change"]), float(r["lat"]), float(r["lng"]), r["kind"]))


def assign_states(changes: List[Row], outlines: str) -> None:
    """Preenche a coluna uf pelo contorno simplificado dos estados (brasil/ufs.geojson, erra até ~3 km na divisa): o estado
    que contém o ponto ou, fora de todos, o mais perto. Sem o arquivo, fica vazia."""
    try:
        from shapely.geometry import Point, shape
        from shapely.strtree import STRtree
        with open(outlines, encoding="utf-8") as f:
            features = json.load(f)["features"]
        codes = [ft["properties"]["uf"] for ft in features]
        tree = STRtree([shape(ft["geometry"]) for ft in features])
    except (ImportError, OSError, ValueError, KeyError, TypeError) as e:
        print(f"mudanças sem a coluna uf ({type(e).__name__})")
        return
    for r in changes:
        r["uf"] = codes[int(tree.nearest(Point(float(r["lng"]), float(r["lat"]))))]


def write(path: str, changes: Sequence[Row]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(changes)


def notes(changes: Sequence[Row], since: str) -> List[str]:
    """O trecho da nota da release (Markdown). `since`: a data da edição anterior (DD/MM/AAAA)."""
    total = Counter(r["change"] for r in changes)
    lines = ["## O que mudou nos radares", ""]
    if not changes:
        return lines + [f"Nenhum radar novo, retirado, movido ou alterado desde a edição de {since}."]
    counted = ", ".join(f"{total[kind]} {one if total[kind] == 1 else many}" for kind, one, many in (
        ("NEW", "novo", "novos"), ("REMOVED", "retirado", "retirados"), ("MOVED", "mudou de lugar", "mudaram de lugar"),
        ("CHANGED", "com outro limite, situação, sentido ou tipo", "com outro limite, situação, sentido ou tipo")))
    lines.append(f"Desde a edição de {since}: {counted}. A lista, radar a radar, está no anexo `{NAME}`.")
    by_uf: Dict[str, Counter] = {}
    for r in changes:
        if r["uf"]:
            by_uf.setdefault(r["uf"], Counter())[r["change"]] += 1
    if by_uf:
        lines += ["", "| UF | Novos | Retirados | Movidos | Alterados |", "|---|---|---|---|---|"]
        lines += [f"| {uf} | " + " | ".join(str(by_uf[uf][k]) for k in KINDS) + " |" for uf in sorted(by_uf)]
    return lines


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("uso: python scripts/changes.py antes(.csv|.zip) depois(.csv|.zip)", file=sys.stderr)
        return 2
    changes = diff(read_radars(args[0]), read_radars(args[1]))
    assign_states(changes, os.path.join(os.path.dirname(GENERATOR_DIR), "brasil", "ufs.geojson"))
    print("\n".join(notes(changes, "antes")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
