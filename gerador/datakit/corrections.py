"""Correções de radar revisadas à mão: o arquivo gerador/correcoes.csv.

Para o que alguém conferiu no local, ou num documento do órgão, e a fonte ainda não diz: o alerta que o piloto marcou como
errado no app, o limite que duas fontes oficiais dão diferente. Cada linha traz o radar como estava publicado quando foi
conferido (as colunas do radares.csv) e uma ação: tirar o radar ou trocar um campo dele.

A linha só vale enquanto o radar continuar igual ao conferido. Se a fonte mudar (o radar sai, anda, muda de limite, de situação ou
de sentido, ou outra fonte passa a confirmá-lo), ela deixa de valer sozinha e o build avisa: ou a fonte corrigiu, e a linha pode
sair, ou o caso é outro e alguém tem de olhar de novo. Correção velha nunca passa por cima de dado novo.

O `id` é o `pardal_id` do alerta exportado pelo app: a regra do id estável (docs/FORMATO_SQLITE.md) com a fonte e a posição, que é o
que o CSV publicado traz. Ele tem de bater com a fonte e a posição da própria linha, o que pega erro de cópia.

    python run.py datakit.corrections --uf SP --id 123             # a linha do radar, da edição publicada, com a ação em branco
    python run.py datakit.corrections --uf SP --near=-23.55,-46.90 # os radares a até 300 m, do mais perto ao mais longe

Como revisar um alerta: README.md desta pasta, "Correções à mão".
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from dataclasses import dataclass, replace
from datetime import date
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from datakit.build_sqlite import CAMERA, position_id
from datakit.common.geo import haversine_m
from datakit.common.model import Camera, CameraKind, source_parts
from datakit.common.ufs import UF_BBOX

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "correcoes.csv")
SEEN = ("lat", "lng", "kind", "limit_kmh", "source", "active", "direction_deg")   # o radar conferido, como no radares.csv
HEADER = ("id", "uf", *SEEN, "action", "value", "reason", "date", "confirmed_by")
REMOVE = "remove"   # ali não há radar nenhum; o que existiu e foi desligado é `active` 0, como nas outras fontes
CONFIRMED_BY = ("ON_SITE", "DOCUMENT")   # quem viu no local, ou o documento do órgão: nunca o nome de alguém
NEAR_M = 300.0


@dataclass(frozen=True)
class Correction:
    id: int
    uf: str
    seen: Tuple[str, ...]
    action: str          # REMOVE, ou o campo a trocar
    value: str           # o valor certo; vazio no REMOVE, ou para apagar o limite ou o sentido
    reason: str
    date: str            # o dia da revisão
    confirmed_by: str

    def on(self, c: Camera) -> Optional[Camera]:
        """O radar corrigido, ou None se ele sai."""
        if self.action == REMOVE:
            return None
        if self.action == "limit_kmh":
            return replace(c, limit_kmh=int(self.value) if self.value else None)
        if self.action == "direction_deg":
            return replace(c, direction_deg=int(self.value) if self.value else None)
        if self.action == "active":
            return replace(c, active=self.value == "1")
        return replace(c, kind=CameraKind(self.value))


# o que cada ação aceita em `value`
_VALUES = {
    REMOVE: re.compile(r""),
    "limit_kmh": re.compile(r"([2-9]0|1[0-2]0)?"),
    "direction_deg": re.compile(r"(\d|[1-9]\d|[12]\d\d|3[0-5]\d)?"),
    "active": re.compile(r"[01]"),
    "kind": re.compile("|".join(k.value for k in CameraKind)),
}


def radar_id(c: Camera) -> int:
    return position_id(CAMERA, (source_parts(c.source) or [""])[0], c.lat, c.lng)


def seen(c: Camera) -> Tuple[str, ...]:
    row = dict(zip(Camera.HEADER, c.row()))
    return tuple(row[k] for k in SEEN)


def _problem(r: Dict[str, str], c: Camera, today: date) -> Optional[str]:
    action, value = r["action"], r["value"]
    if r["uf"] not in UF_BBOX:
        return f"UF desconhecida: {r['uf']!r}"
    if r["id"] != str(radar_id(c)):
        return f"o id {r['id']} não é o do radar da linha ({radar_id(c)}): fonte ou posição copiada errada"
    if action not in _VALUES:
        return f"ação desconhecida: {action!r} (use {', '.join(_VALUES)})"
    if not _VALUES[action].fullmatch(value):
        return f"valor inválido para {action}: {value!r}"
    if action != REMOVE and value == dict(zip(SEEN, seen(c)))[action]:
        return f"não muda nada: {action} já é {value!r}"
    if not r["reason"] or "@" in r["reason"]:
        return "falta o motivo, ou ele tem um e-mail"
    try:
        if date.fromisoformat(r["date"]) > today:
            return f"data no futuro: {r['date']}"
    except ValueError:
        return f"data inválida (AAAA-MM-DD): {r['date']!r}"
    if r["confirmed_by"] not in CONFIRMED_BY:
        return f"confirmed_by é {' ou '.join(CONFIRMED_BY)}, nunca um nome: {r['confirmed_by']!r}"
    return None


def load(path: str = FILE, today: Optional[date] = None) -> List[Correction]:
    """As linhas do arquivo. Qualquer erro é ValueError, com o número da linha: uma correção mal escrita para o build (e, antes
    dele, os testes) em vez de ser pulada em silêncio."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != HEADER:
            raise ValueError(f"{os.path.basename(path)}: o cabeçalho tem de ser {','.join(HEADER)}")
        rows = [(reader.line_num, r) for r in reader]
    out: List[Correction] = []
    for line, raw in rows:
        r = {k: (v or "").strip() for k, v in raw.items() if k is not None}
        try:
            c = Camera.from_row(r)
            problem = "coluna a mais (motivo com vírgula vai entre aspas)" if None in raw else _problem(r, c, today or date.today())
        except (ValueError, KeyError) as e:
            problem = f"radar ilegível ({e})"
        if problem is None:
            fix = Correction(int(r["id"]), r["uf"], seen(c), r["action"], r["value"], r["reason"], r["date"], r["confirmed_by"])
            clash = [o for o in out if o.id == fix.id and o.seen == fix.seen
                     and (o.action == fix.action or REMOVE in (o.action, fix.action))]
            problem = "o mesmo radar já tem uma linha com essa ação, ou sai do pacote" if clash else None
        if problem is not None:
            raise ValueError(f"{os.path.basename(path)}, linha {line}: {problem}")
        out.append(fix)
    return out


def _changes(before: Sequence[str], after: Sequence[str]) -> str:
    return ", ".join(f"{k} {a or 'vazio'} → {b or 'vazio'}" for k, a, b in zip(SEEN, before, after) if a != b)


def apply(cams: List[Camera], fixes: Iterable[Correction]) -> Tuple[List[Camera], List[str], List[str]]:
    """(radares, o que foi aplicado, o que venceu), com um texto por correção. `cams` é a lista final da UF, já mesclada, a mesma que
    vai para o radares.csv. Pura, testada."""
    fixes = list(fixes)
    wanted = {f.id for f in fixes}
    found: Dict[int, List[int]] = {}
    for i, c in enumerate(cams):
        if (n := radar_id(c)) in wanted:
            found.setdefault(n, []).append(i)
    out: List[Optional[Camera]] = list(cams)
    applied: List[str] = []
    lapsed: List[str] = []
    for f in fixes:
        there = found.get(f.id, [])
        same = [i for i in there if seen(cams[i]) == f.seen]
        for i in same:
            current = out[i]
            out[i] = None if current is None else f.on(current)
        was = dict(zip(SEEN, f.seen))
        what = "sai" if f.action == REMOVE else f"{f.action} {was[f.action] or 'vazio'} → {f.value or 'vazio'}"
        text = f"{f.id}, {was['source']} em {was['lat']},{was['lng']}"
        again = f"a correção de {f.date} ({what}) não vale mais; apague a linha ou confira de novo"
        if same:
            applied.append(f"{text}: {what}. {f.reason} ({f.confirmed_by}, {f.date})")
        elif not there:
            lapsed.append(f"{text}: a fonte não tem mais radar nesta posição, e {again}")
        else:
            now = cams[there[0]]
            done = f.action != REMOVE and f.on(now) == now
            lapsed.append(f"{text}: a fonte mudou ({_changes(f.seen, seen(now))}), e "
                          + ("já traz o valor certo; a linha pode sair" if done else again))
    return [c for c in out if c is not None], applied, lapsed


def main(argv: Optional[Sequence[str]] = None) -> int:
    from datakit.edition import default_root
    ap = argparse.ArgumentParser(prog="datakit.corrections",
                                 description="A linha de um radar publicado para o correcoes.csv, com a ação em branco.")
    ap.add_argument("--uf", required=True)
    ap.add_argument("--id", type=int, action="append", default=[], help="o pardal_id do alerta exportado (pode repetir)")
    ap.add_argument("--near", help=f"--near=LAT,LNG: os radares a até {NEAR_M:.0f} m")
    ap.add_argument("--edition", default=default_root(), help="raiz com estados/<UF>/radares.csv; padrão: este repositório")
    args = ap.parse_args(argv)
    uf = args.uf.strip().upper()
    with open(os.path.join(args.edition, "estados", uf, "radares.csv"), newline="", encoding="utf-8") as f:
        cams = [Camera.from_row(r) for r in csv.DictReader(f)]
    picked = [c for c in cams if radar_id(c) in args.id]
    if args.near:
        lat, lng = (float(x) for x in args.near.split(","))
        near = [(haversine_m((lat, lng), (c.lat, c.lng)), i) for i, c in enumerate(cams)]
        picked += [cams[i] for d, i in sorted(near) if d <= NEAR_M]
    if not picked:
        print(f"nenhum radar de {uf} com esse id ou nessa posição na edição publicada", file=sys.stderr)
        return 1
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(HEADER)
    for c in picked:
        w.writerow([radar_id(c), uf, *seen(c), "", "", "", date.today().isoformat(), ""])
    return 0


if __name__ == "__main__":
    sys.exit(main())
