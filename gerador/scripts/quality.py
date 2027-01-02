"""docs/QUALIDADE.md: as medidas dos radares publicados, por estado e por fonte.

    python scripts/quality.py [raiz do repositório]

Lê só o que está publicado (catalogo.json e estados/<UF>/radares.csv), então qualquer pessoa refaz a conta. O publish.py chama
a cada montagem, e o arquivo vai no commit semanal junto com os dados.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from collections import Counter
from typing import Dict, List, Optional, Sequence, Tuple

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PATH = "docs/QUALIDADE.md"

Row = Dict[str, str]
# (título da coluna, o que entra na conta), sobre os radares ativos
_SHARES = (
    ("Com limite", lambda r, s: bool(r["limit_kmh"])),
    ("Com sentido", lambda r, s: bool(r["direction_deg"])),
    ("Duas fontes ou mais", lambda r, s: len(s) > 1),
    ("Só OpenStreetMap", lambda r, s: s == {"OSM"}),
    ("Só pelo endereço", lambda r, s: s == {"INMETRO"}),
    ("Fora do OpenStreetMap", lambda r, s: "OSM" not in s),
)


def _fmt(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _date(iso: str) -> str:
    return f"{iso[8:10]}/{iso[5:7]}/{iso[0:4]}" if len(iso) >= 10 else "—"


def _active(path: str) -> List[Row]:
    with open(path, encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if r["active"] != "0"]


def _line(area: str, rows: Sequence[Row]) -> str:
    sources = [set(r["source"].split("+")) for r in rows]
    cells = [area, _fmt(len(rows))]
    for _, counts in _SHARES:
        n = sum(counts(r, s) for r, s in zip(rows, sources))
        cells.append(f"{100 * n / len(rows):.0f}%" if rows else "—")
    return "| " + " | ".join(cells) + " |"


def _by_date(source_dates: dict) -> List[Tuple[str, List[str]]]:
    """[(data, fontes lidas nela)], da leitura mais velha à mais nova."""
    days: Dict[str, List[str]] = {}
    for name, day in sorted(source_dates.items()):
        days.setdefault(str(day), []).append(name)
    return sorted(days.items())


def render(catalog: dict, states: Dict[str, List[Row]]) -> str:
    """O texto do QUALIDADE.md. `states`: os radares ativos de cada UF."""
    everything = [r for uf in sorted(states) for r in states[uf]]
    built = str(catalog.get("built_at", ""))
    official = [r for r in everything if set(r["source"].split("+")) != {"OSM"}]
    outside = sum("OSM" not in r["source"].split("+") for r in official)
    sources = Counter(s for r in everything for s in r["source"].split("+"))
    levels = {uf: str(((catalog.get("ufs") or {}).get(uf) or {}).get("coverage", {}).get("level") or "")
              for uf in states}
    only_federal = sorted(uf for uf, level in levels.items() if level and set(level.split("+")) <= {"federal"})

    lines = [
        "# Qualidade dos radares",
        "",
        f"Números da edição de {_date(built)}. Este arquivo é escrito pelo gerador a cada publicação no repositório, a partir "
        "dos próprios arquivos publicados (`gerador/scripts/quality.py`): quem quiser refaz a conta.",
        "",
        "## Por estado",
        "",
        "Só radares ativos.",
        "",
        "| UF | Radares | " + " | ".join(title for title, _ in _SHARES) + " |",
        "|---" * (len(_SHARES) + 2) + "|",
        *(_line(uf, states[uf]) for uf in sorted(states)),
        _line("**Brasil**", everything),
        "",
        "## Como ler",
        "",
        "- **Com limite**: o radar tem a velocidade em `limit_kmh`. Avanço de sinal não mede velocidade e costuma ficar sem.",
        "- **Com sentido**: `direction_deg` preenchido. Vazio quer dizer os dois sentidos ou sentido desconhecido.",
        "- **Duas fontes ou mais**: duas listas independentes põem o radar ali. É o sinal mais forte de que ele existe.",
        "- **Só OpenStreetMap**: ninguém oficial confirma, o que não quer dizer que esteja errado.",
        "- **Só pelo endereço** (`source=INMETRO`): o aparelho tem aferição em dia, mas a posição vem do endereço. Medida nas "
        "cinco capitais que publicam a coordenada: 23 m do lugar na mediana e até 100 m em 89% dos casos.",
        "- **Fora do OpenStreetMap**: o que um aplicativo que só usa o OpenStreetMap não avisaria.",
        "",
        "## Comparação com o OpenStreetMap sozinho",
        "",
        f"Dos {_fmt(len(everything))} radares ativos, {_fmt(len(official))} estão em alguma fonte além do OpenStreetMap, e "
        f"{_fmt(outside)} deles ({100 * outside / len(official) if official else 0:.0f}%) não estão no OpenStreetMap: não há "
        f"nele um radar a até 30 m. No outro sentido, {_fmt(len(everything) - len(official))} radares vêm só do "
        "OpenStreetMap.",
        "",
        "## Quando cada fonte foi lida",
        "",
        "Data da última leitura boa. Fonte fora do ar fica com a cópia, e a data não anda. A data é a da leitura, não a do "
        "cadastro: um órgão pode publicar hoje um arquivo de anos atrás (o do Detran-DF é de 2019).",
        "",
        "| Última leitura | Fontes |",
        "|---|---|",
        *(f"| {_date(day)} | {', '.join(names)} |" for day, names in _by_date(catalog.get("source_dates") or {})),
        "",
        "## Radares por fonte",
        "",
        "Um radar com duas fontes conta nas duas.",
        "",
        "| Fonte | Radares ativos |",
        "|---|---|",
        *(f"| {name} | {_fmt(n)} |" for name, n in sorted(sources.items(), key=lambda s: (-s[1], s[0]))),
        "",
        "## O que estes números não dizem",
        "",
        "- **Quantos radares faltam.** Não há um cadastro nacional com coordenada contra o qual conferir. O radar que "
        "nenhuma fonte publica não está aqui, e não há como contar o que não se vê.",
        "- **Se cada radar está no lugar.** Não houve conferência em campo. As listas oficiais têm erros de coordenada; o "
        "gerador tira o que consegue provar que está errado (`gerador/FONTES.md`).",
    ]
    if only_federal:
        lines.append(f"- **Estados com pouca fonte.** Em {', '.join(only_federal)}, só há lista federal, além do "
                     "OpenStreetMap: os radares estaduais e municipais desses estados são os que mais devem faltar.")
    return "\n".join(lines) + "\n"


def write(repo: str) -> Optional[str]:
    """Escreve o docs/QUALIDADE.md de `repo`. None sem catálogo ou sem estado com radar."""
    with open(os.path.join(repo, "catalogo.json"), encoding="utf-8") as f:
        catalog = json.load(f)
    states: Dict[str, List[Row]] = {}
    folder = os.path.join(repo, "estados")
    for uf in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        path = os.path.join(folder, uf, "radares.csv")
        if os.path.isfile(path):
            states[uf] = _active(path)
    if not any(states.values()):
        return None
    target = os.path.join(repo, *PATH.split("/"))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(render(catalog, states))
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    path = write(args[0] if args else REPO)
    print(path or "sem radares para medir")
    return 0


if __name__ == "__main__":
    sys.exit(main())
