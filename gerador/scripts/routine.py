"""Rotina da geração no GitHub Actions: o que publicar, limpeza das releases e aviso de falha.

    python scripts/routine.py mode --catalog ../catalogo.json --event schedule --repo murkiriel/pardal   # commit|recommit|release|none
    python scripts/routine.py prune --repo murkiriel/pardal                       # apaga releases velhas
    python scripts/routine.py stale --catalog data/dist/catalogo.json            # imprime o JSON das fontes paradas
    python scripts/routine.py notify --repo murkiriel/pardal --failed --run-url URL [--stale JSON]
    python scripts/routine.py watch --repo murkiriel/pardal --run-url URL        # a publicação parou? (vigia.yml)

`mode`: o commit no repositório sai uma vez por semana. Na primeira geração agendada que passar a
partir do domingo (00:00 em Brasília), se o catalogo.json do repositório for de antes desse
domingo; se o domingo falhar, segunda tenta de novo, e assim por diante. Nos outros dias, só a
release (com dado novo). À mão com publish, sempre o commit. O catálogo do repositório aponta para a release
do commit dele: se ela não existe (o commit saiu e a release falhou), `recommit`, que faz os dois de novo
mesmo com os dados iguais.

`prune`: apaga as releases dados-* com mais de KEEP_DAYS dias, menos as que foram para o
repositório (as semanais, com "no commit desta versão" na nota) e a mais recente.

`stale`: do catalogo.json do build (data/dist), as fontes que usaram cópia antiga (campo `stale`, que
o datakit/failures.py preenche junto do aviso), com a idade da cópia na data da geração (`built_at`),
só as de STALE_DAYS dias ou mais. Sem catálogo, ou sem o campo, imprime [].

`notify`: issue fixa ISSUE_TITLE. Geração agendada que falhou, ou que passou mas deixou alguma fonte
parada há STALE_DAYS dias ou mais (`--stale`, a saída do `stale`), abre a issue (ou comenta nela, se
já estiver aberta), com a data e o link da execução e a lista das fontes; a primeira geração que passar
sem fonte parada comenta e fecha. As notas da release já listam os avisos, mas só nos dias em que há
release: a fonte parada precisa de um aviso que apareça todo dia.

`watch`: issue fixa WATCH_TITLE, no workflow vigia.yml, separado. O `notify` roda dentro da geração e só fala quando ela roda:
com o workflow desligado (o GitHub faz isso sozinho no repositório público que fica IDLE_DAYS dias sem commit), com erro no
arquivo dele ou sem disparar, nada falha e ninguém é avisado. O vigia olha só o resultado, a data da última
release de dados: com STOPPED_DAYS dias sem release nova abre a issue, com o que conferir, em ordem; lembra uma vez por semana
e fecha quando sai release nova.

O `gh` é injetado (`Gh`) para os testes usarem um falso (datakit/tests/test_routine.py).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from typing import Callable, List, Optional, Sequence

BRT = timezone(timedelta(hours=-3))   # Brasília, sem horário de verão desde 2019
KEEP_DAYS = 90
STALE_DAYS = 3   # fonte com cópia de 3 dias ou mais vira alerta (1 a 2 dias é a oscilação normal de um portal)
ISSUE_TITLE = "Geração falhando"
STOPPED_DAYS = 3   # a release sai todo dia (o OSM muda todo dia): três dias sem ela é publicação parada
WATCH_TITLE = "Publicação parada"
REMIND_EVERY = timedelta(days=6, hours=12)   # uma vez por semana; a folga é do disparo diário, que atrasa ou adianta horas
IDLE_DAYS = 60   # o GitHub desliga os agendamentos de um repositório público com esse tempo sem atividade
WORKFLOW = "gerar-dados.yml"
ROBOT = "github-actions"   # o app que abre as issues dos avisos; no `author` do gh, o login dele é "app/github-actions"
WEEKLY_MARK = "no commit desta versão"   # release.py: a nota das releases que foram para o repositório

Gh = Callable[[Sequence[str]], str]


def real_gh(args: Sequence[str]) -> str:
    return subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _brasilia(moment: datetime) -> str:
    return moment.astimezone(BRT).strftime("%d/%m/%Y %H:%M")


def _published(release: dict) -> datetime:
    """Quando a release saiu. O `created_at` não serve: é a data do commit da etiqueta, que é o do domingo, e as releases
    diárias da semana inteira têm a mesma (a de 24/12/2026 diz 20/12)."""
    return _parse(release.get("published_at") or release["created_at"])


def _data_releases(listing: str) -> List[dict]:
    """As releases dados-* da resposta do gh (uma lista, ou a lista de páginas do --slurp), da mais velha à mais nova."""
    pages = json.loads(listing or "[]")
    flat = [r for page in pages for r in (page if isinstance(page, list) else [page])]
    return sorted((r for r in flat if str(r.get("tag_name", "")).startswith("dados-")), key=_published)


def week_start(now: datetime) -> datetime:
    """O último domingo, 00:00 em Brasília (o próprio dia, se hoje for domingo), em UTC."""
    local = now.astimezone(BRT)
    sunday = local.date() - timedelta(days=(local.weekday() + 1) % 7)
    return datetime(sunday.year, sunday.month, sunday.day, tzinfo=BRT).astimezone(timezone.utc)


def mode(published_built_at: Optional[str], event: str, publish: bool, now: datetime, released: bool = True) -> str:
    """'commit' (repositório e release, se os dados mudaram), 'recommit' (os dois, mesmo com os dados iguais), 'release' (só
    a release) ou 'none' (só gera e confere). `released`: a release para a qual o catálogo do repositório aponta existe
    (has_release)."""
    if not publish:
        return "none"
    if not released:
        return "recommit"
    if event != "schedule" or not published_built_at:
        return "commit"
    return "commit" if _parse(published_built_at) < week_start(now) else "release"


def has_release(repo: str, catalog: dict, gh: Gh = real_gh) -> bool:
    """A release para a qual o catálogo do repositório aponta (contract.release_url) saiu? Rascunho não conta. Só um "não
    existe" do GitHub vale como não: um erro de rede não pode virar um commit fora do dia."""
    url = (catalog.get("contract") or {}).get("release_url")
    if not url:
        return True
    tag = str(url).rstrip("/").rsplit("/", 1)[-1]
    try:
        return not json.loads(gh(["release", "view", tag, "--repo", repo, "--json", "isDraft"]))["isDraft"]
    except subprocess.CalledProcessError as e:
        return "not found" not in (e.stderr or "")
    except (ValueError, KeyError, TypeError):
        return True


def prune(repo: str, now: datetime, gh: Gh = real_gh, keep_days: int = KEEP_DAYS) -> List[str]:
    """Apaga as releases dados-* velhas (ver o topo). Devolve as etiquetas apagadas."""
    dados = _data_releases(gh(["api", "--paginate", "--slurp", f"repos/{repo}/releases"]))
    if not dados:
        return []
    newest = dados[-1]["tag_name"]
    limit = now - timedelta(days=keep_days)
    gone = []
    for r in dados:
        if r["tag_name"] == newest or _published(r) >= limit or WEEKLY_MARK in (r.get("body") or ""):
            continue
        gh(["release", "delete", r["tag_name"], "--repo", repo, "--yes", "--cleanup-tag"])
        gone.append(r["tag_name"])
    return gone


def _open_issue(repo: str, gh: Gh, title: str = ISSUE_TITLE) -> Optional[dict]:
    """A issue aberta com o título, e só se foi o robô do Actions que a abriu. O repositório é público: a de outra pessoa com o
    mesmo título receberia os comentários, seria fechada, e calaria o vigia ("já avisei") enquanto alguém a movimentasse. O
    `--app` filtra no GitHub, senão 30 issues alheias tirariam a do robô da página; ele só funciona junto do `--search` (sem
    ele o gh devolve uma lista vazia, visto em 28/12/2026 com o gh 2.103.3)."""
    found = json.loads(gh(["issue", "list", "--repo", repo, "--state", "open", "--app", ROBOT, "--search",
                           f'in:title "{title}"', "--json", "number,title,updatedAt,author"]) or "[]")
    return next((i for i in found if i.get("title") == title
                 and (i.get("author") or {}).get("login") == f"app/{ROBOT}"), None)


def stale_sources(catalog: dict, min_days: int = STALE_DAYS) -> List[dict]:
    """As fontes do campo `stale` do catálogo do build cuja cópia tem `min_days` dias ou mais na data da
    geração (`built_at`; sem ela, a de hoje), do mais velho ao mais novo, com `days`. Entrada ilegível
    (sem data, data inválida) fica de fora: sem a idade não há o que comparar."""
    try:
        built_on = _parse(catalog["built_at"]).date()
    except (KeyError, ValueError, TypeError, AttributeError):
        built_on = datetime.now(timezone.utc).date()
    found = []
    for entry in catalog.get("stale") or []:
        try:
            days = (built_on - datetime.fromisoformat(str(entry["copy_date"])[:10]).date()).days
            source = str(entry["source"])
        except (KeyError, ValueError, TypeError):
            continue
        if days >= min_days:
            found.append({"source": source, "copy_date": str(entry["copy_date"])[:10], "days": days,
                          "reason": str(entry.get("reason") or "")})
    return sorted(found, key=lambda e: (-e["days"], e["source"]))


def _stale_lines(stale: Sequence[dict]) -> str:
    return "\n".join(f"- {e['source']}: cópia de {e['copy_date']} ({e['days']} dias)"
                     + (f" — {e['reason']}" if e.get("reason") else "") for e in stale)


def notify(repo: str, failed: bool, run_url: str, now: datetime, gh: Gh = real_gh,
           stale: Optional[Sequence[dict]] = None) -> str:
    """Abre/comenta/fecha a issue de falha. `stale`: fontes paradas (stale_sources); com elas a issue abre
    ou recebe comentário mesmo que a geração tenha passado. Devolve o que fez:
    opened|commented|closed|nothing."""
    when = _brasilia(now)
    issue = _open_issue(repo, gh)
    number = issue["number"] if issue else None
    stale = [e for e in stale or [] if e.get("days", 0) >= STALE_DAYS]   # a lista pode vir de fora: confere o limite
    if failed or stale:
        text = (f"A geração agendada de {when} (Brasília) falhou: {run_url}" if failed
                else f"A geração agendada de {when} (Brasília) passou, mas há fonte parada: {run_url}")
        if stale:
            text += (f"\n\nFontes que usaram cópia de {STALE_DAYS} dias ou mais:\n" + _stale_lines(stale))
        if number is None:
            gh(["issue", "create", "--repo", repo, "--title", ISSUE_TITLE, "--body",
                text + "\n\nEsta issue é aberta e fechada pelo workflow Gerar dados "
                "(.github/workflows/gerar-dados.yml): fecha sozinha na primeira geração que passar "
                "sem fonte parada."])
            return "opened"
        gh(["issue", "comment", str(number), "--repo", repo, "--body", text])
        return "commented"
    if number is None:
        return "nothing"
    gh(["issue", "comment", str(number), "--repo", repo, "--body",
        f"A geração agendada de {when} (Brasília) passou, sem fonte parada: {run_url}"])
    gh(["issue", "close", str(number), "--repo", repo])
    return "closed"


_ENDED = {"success": "passou", "failure": "falhou", "cancelled": "foi cancelada", "timed_out": "passou do tempo",
          "startup_failure": "nem começou (erro no arquivo do workflow)", "skipped": "foi pulada"}


def _diagnosis(repo: str, gh: Gh) -> List[str]:
    """O que dá para ver de fora: o workflow está ligado? a última execução agendada, de quando é e como terminou? O que o
    gh não souber responder vira "não deu para ler": a issue abre assim mesmo."""
    try:
        state = json.loads(gh(["api", f"repos/{repo}/actions/workflows/{WORKFLOW}"]))["state"]
        seen = [f"O workflow Gerar dados está {'ligado' if state == 'active' else f'**desligado** ({state})'}."]
    except (subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        seen = [f"Não deu para ler se o workflow Gerar dados ({WORKFLOW}) está ligado."]
    try:
        runs = json.loads(gh(["api", f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?event=schedule&per_page=1"]))["workflow_runs"]
        if runs:
            how = ("ainda não terminou" if runs[0]["status"] != "completed"
                   else _ENDED.get(runs[0]["conclusion"], f"terminou como {runs[0]['conclusion']}"))
            seen.append(f"A última execução agendada é de {_brasilia(_parse(runs[0]['created_at']))} e {how}: {runs[0]['html_url']}")
        else:
            seen.append("O GitHub não tem nenhuma execução agendada na lista.")
    except (subprocess.CalledProcessError, ValueError, KeyError, TypeError):
        seen.append("Não deu para ler a última execução agendada.")
    return seen


def _switch_off(repo: str, now: datetime, gh: Gh) -> str:
    """Até quando o GitHub mantém os agendamentos, contado do último commit."""
    rule = f"O GitHub desliga os agendamentos de um repositório público que fica {IDLE_DAYS} dias sem commit"
    try:
        last = _parse(json.loads(gh(["api", f"repos/{repo}/commits?per_page=1"]))[0]["commit"]["committer"]["date"])
    except (subprocess.CalledProcessError, ValueError, KeyError, IndexError, TypeError):
        return rule + ", e este vigia para junto."
    off = last + timedelta(days=IDLE_DAYS)
    day = off.astimezone(BRT).strftime("%d/%m/%Y")
    since = f"o último é de {last.astimezone(BRT).strftime('%d/%m/%Y')}"
    if off <= now:
        return f"{rule}, e {since}: o prazo venceu em {day}. Depois de religar, o passo 3 faz o commit que recomeça a conta."
    return f"{rule}, e {since}: sem outro, a geração e este vigia param em **{day}**."


def watch(repo: str, run_url: str, now: datetime, gh: Gh = real_gh) -> str:
    """Abre, lembra ou fecha a issue da publicação parada (ver o topo). Sem a lista das releases não dá para dizer que parou:
    o erro do gh sobe e quem avisa é o job vermelho. Devolve o que fez: opened|commented|closed|nothing."""
    released = [r for r in _data_releases(gh(["api", f"repos/{repo}/releases?per_page=30"])) if not r.get("draft")]
    last = released[-1] if released else None
    issue = _open_issue(repo, gh, WATCH_TITLE)
    if last is not None and now - _published(last) < timedelta(days=STOPPED_DAYS):
        if issue is None:
            return "nothing"
        gh(["issue", "comment", str(issue["number"]), "--repo", repo, "--body",
            f"Voltou: a release {last['tag_name']} saiu em {_brasilia(_published(last))} (Brasília)."])
        gh(["issue", "close", str(issue["number"]), "--repo", repo])
        return "closed"
    if issue is not None and now - _parse(issue["updatedAt"]) < REMIND_EVERY:
        return "nothing"
    if last is None:
        text = "O repositório não tem nenhuma release de dados. O normal é sair uma por dia."
    else:
        text = (f"A última release de dados é a {last['tag_name']}, de {_brasilia(_published(last))} (Brasília), há "
                f"{(now - _published(last)).days} dias. O normal é sair uma por dia.")
    text += "\n\nO que dá para ver daqui (horários de Brasília):\n" + "\n".join(f"- {s}" for s in _diagnosis(repo, gh))
    text += ("\n\nO que conferir, em ordem:\n"
             "1. Se o workflow está desligado, ligue: Actions → Gerar dados → \"Enable workflow\".\n"
             f"2. Veja a última execução. A que falhou, foi cancelada ou passou do tempo também está na issue \"{ISSUE_TITLE}\", e "
             "o registro diz a causa. A que nem começou não avisa em outro lugar.\n"
             "3. Rode à mão: Actions → Gerar dados → \"Run workflow\", com \"publish\" marcado. Sai a release e o commit dos dados."
             "\n\n") + _switch_off(repo, now, gh)
    if issue is not None:
        gh(["issue", "comment", str(issue["number"]), "--repo", repo, "--body", f"Continua parada. {text}"])
        return "commented"
    gh(["issue", "create", "--repo", repo, "--title", WATCH_TITLE, "--body",
        f"{text}\n\nEsta issue é do workflow Vigia (.github/workflows/vigia.yml; esta execução: {run_url}), que confere todo dia. "
        "Lembra uma vez por semana e fecha sozinha quando sai release nova."])
    return "opened"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mode")
    m.add_argument("--catalog", help="catalogo.json publicado no repositório")
    m.add_argument("--event", required=True)
    m.add_argument("--publish", default="true")
    m.add_argument("--repo", help="confere se a release para a qual o catálogo aponta existe")
    p = sub.add_parser("prune")
    p.add_argument("--repo", required=True)
    p.add_argument("--keep-days", type=int, default=KEEP_DAYS)
    n = sub.add_parser("notify")
    n.add_argument("--repo", required=True)
    n.add_argument("--failed", action="store_true")
    n.add_argument("--run-url", required=True)
    n.add_argument("--stale", default="", help="JSON da saída do `stale` (lista de fontes paradas)")
    st = sub.add_parser("stale")
    st.add_argument("--catalog", required=True, help="catalogo.json do build (data/dist)")
    w = sub.add_parser("watch")
    w.add_argument("--repo", required=True)
    w.add_argument("--run-url", required=True)
    args = ap.parse_args(argv)
    now = datetime.now(timezone.utc)

    if args.cmd == "mode":
        catalog = {}
        try:
            with open(args.catalog, encoding="utf-8") as f:
                catalog = json.load(f)
        except (OSError, ValueError, TypeError):
            pass
        released = has_release(args.repo, catalog) if args.repo else True
        if not released:
            print("a release do catálogo do repositório não existe: refaz o commit e a release", file=sys.stderr)
        print(mode(catalog.get("built_at"), args.event, args.publish == "true", now, released))
    elif args.cmd == "prune":
        gone = prune(args.repo, now, keep_days=args.keep_days)
        print(f"releases apagadas: {', '.join(gone) if gone else 'nenhuma'}")
    elif args.cmd == "stale":
        try:
            with open(args.catalog, encoding="utf-8-sig") as f:
                found = stale_sources(json.load(f))
        except (OSError, ValueError, TypeError):
            found = []   # sem catálogo (o build nem chegou a gravá-lo): quem avisa é a falha do job
        print(json.dumps(found, ensure_ascii=False, separators=(",", ":")))
    elif args.cmd == "watch":
        print(f"publicação: {watch(args.repo, args.run_url, now)}")
    else:
        try:
            stale = json.loads(args.stale) if args.stale.strip() else []
        except ValueError:
            stale = []
        print(f"issue: {notify(args.repo, args.failed, args.run_url, now, stale=stale if isinstance(stale, list) else [])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
