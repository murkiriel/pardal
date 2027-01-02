"""Organiza data/dist/ nas pastas do repositório (brasil/, estados/ e catalogo.json).

    python scripts/publish.py                     # só monta os arquivos na raiz do repositório
    python scripts/publish.py --commit            # monta e faz commit (quem publica é o release.py --create --push)
    python scripts/publish.py --accept-drop       # monta mesmo com queda grande (ver drops())
    python scripts/publish.py --accept-failures   # monta mesmo com fonte que falhou no build

Estrutura gerada (na raiz, um nível acima de gerador/):
    catalogo.json                 índice dos pacotes (caminhos já apontando para as pastas)
    brasil/radares.csv|gpx|kml|geojson, brasil/limites.csv, brasil/limites_estimados.csv[.gz],
    brasil/estruturas.csv
    estados/<UF>/radares.csv|gpx|kml|geojson, limites.csv, estruturas.csv
    docs/QUALIDADE.md             medidas por estado, refeitas desses arquivos (scripts/quality.py)

data/dist já tem essa estrutura (os mesmos nomes do pacote ao repositório): aqui só se copia.
Confere o sha256 de cada arquivo do catálogo antes de copiar. Arquivo que não existe mais no
dist sai de brasil/ e estados/ também.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Callable, List, Optional, Tuple

GENERATOR_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(GENERATOR_DIR)
# Os mesmos de datakit/build_brazil.py (PUBLISHED_NAME, MANAGED_DIRS): este script não importa o
# build do datakit, só o datakit/catalog_contract.py (biblioteca padrão e a tabela de UFs), no catalog_block.
# Todo arquivo de dado do pacote (datakit/build_pack.py, *_FILE) está aqui ou em _RELEASE_ONLY_NAME:
# um nome que falte nos dois fica fora de tudo e o catálogo aponta para o nada (testado).
_PUBLISHED_NAME = re.compile(r"^(radares|limites_estimados|limites|estruturas|lombadas|pedagios|radar_portatil|buracos|acidentes_moto"
    r"|pontos_atencao|cameras_fiscalizacao|ufs)\.(csv|geojson|kml|gpx)(\.gz)?$")
# Arquivos que vão só no zip do estado na release (scripts/release.py), nunca no commit: grandes e
# mudando a cada geração com o OSM, fariam o repositório crescer GBs por ano. O catálogo publicado aponta
# para o zip (release_asset/asset_path) em vez de um caminho no repositório.
_RELEASE_ONLY_NAME = re.compile(r"^limites_trechos\.csv$")
# O banco SQLite de cada estado (datakit/build_sqlite.py, em data/dist/estados/<UF>/): um anexo próprio da release, fora
# do zip e nunca no commit (muda inteiro a cada geração). O catálogo publicado aponta para ele com "release_asset" (o
# nome do anexo). Passa pelas mesmas travas: sha256 do catálogo, teto de 95 MB, e some do catálogo = queda (drops()).
_RELEASE_ASSET_NAME = re.compile(r"^pardal-[A-Z]{2}\.sqlite\.zst$")
_MANAGED = ("brasil", "estados")
CATALOG = "catalogo.json"
# As medidas por estado (scripts/quality.py): vão no commit junto com os dados, e sozinhas não fazem um (a data muda sempre).
QUALITY = "docs/QUALIDADE.md"
# Nome do catálogo até o schema 1: lido como o publicado anterior se o novo ainda não existir, e
# apagado do repositório na publicação (entra no commit como remoção).
OLD_CATALOG = "catalog.json"

# Uma fonte que falha no build é pulada e o build termina bem; sem estas checagens, um portal fora
# do ar publicaria um estado com menos dados sem ninguém notar. Duas travas: a lista `falhas`
# que o build grava no catálogo (datakit/failures.py) e a comparação com o catalogo.json já
# publicado (drops() e _COUNT_FIELDS).
# O build grava esta marca em data/dist ao começar e apaga ao terminar (datakit/build.py,
# IN_PROGRESS_MARKER): se ela está lá, o build ainda roda ou caiu no meio.
IN_PROGRESS_MARKER = "BUILD_EM_ANDAMENTO"
# O GitHub recusa arquivo acima de 100 MB (o build já registra como falha; aqui é a última trava).
MAX_FILE_BYTES = 95_000_000
# (chave em counts, que é também a do arquivo do estado no catálogo; nome; queda máxima; mínimo de itens perdidos).
# Só barra a queda que passa das duas. A CET-SP fora do ar tirou 9% dos limites de SP; o OSM de um mês para o outro
# varia bem menos que isso. Arquivo pequeno tem mínimo menor, ou nunca seria barrado. Medido nas 16 edições publicadas
# até 2026-12-20: nas chaves de lombadas em diante, nenhuma troca passada passa destes limites. Os buracos (levantamento
# mensal do DNIT) já caíram 38% e 128 itens num estado, e os trechos de acidentes com moto mudam com o ano da PRF.
_COUNT_FIELDS = (
    ("cameras", "radares", 0.05, 50),
    ("limits", "limites", 0.05, 50),
    ("limits_estimated", "limites estimados", 0.05, 50),
    ("structs", "estruturas", 0.05, 50),
    ("limit_lines", "limites por trecho", 0.05, 50),
    ("bumps", "lombadas", 0.10, 20),
    ("hazards", "pontos de atenção", 0.10, 20),
    ("tolls", "pedágios", 0.10, 5),
    ("portable_radar", "trechos de radar portátil", 0.20, 20),
    ("enforcement_cameras", "câmeras de fiscalização", 0.10, 20),
    ("potholes", "trechos com buracos", 0.60, 50),
    ("moto_accidents", "trechos com acidentes de moto", 0.50, 20),
)
# A contagem de radares também cai quando sai uma repetição, e aí nenhum lugar fica sem aviso: o DER-SP listava 290 radares duas
# vezes, e o OSM dava a placa de aviso além do aparelho. Por isso a queda dela é conferida no mapa (places_gone).
SAME_PLACE_M = 300.0


def published_files(dist: str) -> List[str]:
    """Caminhos (relativos a dist, com /) de tudo o que vai para o repositório."""
    out = []
    for top in _MANAGED:
        for d, _, fs in os.walk(os.path.join(dist, top)):
            out += [os.path.relpath(os.path.join(d, f), dist).replace(os.sep, "/")
                    for f in fs if _PUBLISHED_NAME.match(f)]
    return sorted(out)


def release_assets(dist: str) -> List[str]:
    """Caminhos (relativos a dist, com /) dos anexos próprios da release que o build deixou em estados/<UF>/."""
    out = []
    for d, _, fs in os.walk(os.path.join(dist, "estados")):
        out += [os.path.relpath(os.path.join(d, f), dist).replace(os.sep, "/") for f in fs if _RELEASE_ASSET_NAME.match(f)]
    return sorted(out)


def _sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def places_gone(published_csv: str, new_csv: str) -> Tuple[int, int]:
    """(radares ativos publicados que não têm nenhum correspondente na lista nova, quantos eram). O correspondente está a até
    SAME_PLACE_M, vem de uma das mesmas fontes e não é do sentido oposto. A fonte conta: com a CET-SP fora do ar, 121 dos 258
    radares que só ela tem ficam perto de um do OSM, que é outro radar."""
    sys.path.insert(0, GENERATOR_DIR)
    from datakit.common.geo import angle_diff
    from datakit.common.spatial import Grid

    def active(path: str) -> List[dict]:
        with open(path, newline="", encoding="utf-8") as f:
            return [r for r in csv.DictReader(f) if r["active"] != "0"]

    def same(a: dict, b: dict) -> bool:
        ways = [float(r["direction_deg"]) for r in (a, b) if r["direction_deg"]]
        return bool(set(a["source"].split("+")) & set(b["source"].split("+"))) and (len(ways) < 2 or angle_diff(*ways) <= 90)

    grid = Grid(SAME_PLACE_M, ((float(r["lat"]), float(r["lng"]), r) for r in active(new_csv)))
    before = active(published_csv)
    gone = sum(not any(same(r, other) for _, other in grid.within(float(r["lat"]), float(r["lng"]))) for r in before)
    return gone, len(before)


def only_repeats(repo: str, dist: str, uf: str) -> bool:
    """A queda da contagem de radares do estado é só de repetição? Pelos limites dela, agora em lugares que ficam sem radar. Sem
    um dos dois arquivos não há como dizer, e a queda barra."""
    old, new = (os.path.join(root, "estados", uf, "radares.csv") for root in (repo, dist))
    try:
        gone, total = places_gone(old, new)
    except (OSError, KeyError, ValueError) as e:
        print(f"{uf}: não deu para comparar os radares no mapa ({type(e).__name__})")
        return False
    _, _, max_drop, min_lost = next(f for f in _COUNT_FIELDS if f[0] == "cameras")
    if gone >= min_lost and gone > total * max_drop:
        return False
    print(f"aviso (não bloqueia): {uf} tem menos radares, mas só {gone} dos {total} lugares ativos ficam sem nenhum da mesma "
          f"fonte a até {SAME_PLACE_M:.0f} m: o resto era repetição")
    return True


def drops(published: dict, new: dict, repeats: Callable[[str], bool] = lambda uf: False) -> List[str]:
    """Cada estado (e o Brasil) do catálogo publicado que sumiu do novo ou caiu demais em alguma contagem
    (_COUNT_FIELDS). Arquivo que sai do catálogo conta como zero. `repeats(uf)`: a queda de radares do estado é só de
    repetição (only_repeats). Vazio = pode publicar."""
    out = []
    new_ufs = new.get("ufs") or {}
    for uf, old in sorted((published.get("ufs") or {}).items()):
        current = new_ufs.get(uf)
        if current is None:
            out.append(f"{uf}: sumiu do catálogo")
            continue
        for key, label, max_drop, min_lost in _COUNT_FIELDS:
            a = (old.get("counts") or {}).get(key) or 0
            b = (current.get("counts") or {}).get(key) or 0
            if old.get(key) and not current.get(key):
                b = 0
            if a and b < a * (1 - max_drop) and a - b >= min_lost and not (key == "cameras" and b and repeats(uf)):
                out.append(f"{uf}: {label} {a} -> {b} ({(b - a) / a:+.0%})")
        # o banco SQLite (release_asset) tem as mesmas contagens dos CSVs (conferidas no build); sumir é queda
        if old.get("sqlite") and not current.get("sqlite"):
            out.append(f"{uf}: banco SQLite sumiu do catálogo")
    return out


def wrong_files(cat: dict, dist: str) -> List[str]:
    """Os arquivos do catálogo do build que faltam ou não têm o sha256 que ele diz: todos os de cada estado e os da raiz.
    O app recusa o arquivo que não confere, e o estado ficaria sem ele até a geração seguinte."""
    out = []
    for entry in (cat, *(cat.get("ufs") or {}).values()):
        for meta in entry.values():
            if not isinstance(meta, dict) or not meta.get("file") or not meta.get("sha256"):
                continue
            path = os.path.join(dist, *meta["file"].split("/"))
            if not os.path.isfile(path):
                out.append(f"{meta['file']}: não existe")
            elif _sha(path) != meta["sha256"]:
                out.append(f"{meta['file']}: sha256 não confere")
    return out


def rewrite_catalog(cat: dict) -> dict:
    """O catálogo publicado: o do build sem as listas de falhas, avisos e fontes com cópia antiga (só servem
    para barrar ou avisar na publicação; não vão para o repositório). Entrada de arquivo que vai só na release
    (_RELEASE_ONLY_NAME) troca "file" por "release_asset" (o zip do estado na release) e "asset_path"
    (o caminho dentro dele); contagem, bytes e sha256 continuam os do CSV. Entrada de anexo próprio da release
    (_RELEASE_ASSET_NAME, o banco SQLite) troca "file" por "release_asset" (o nome do anexo); bytes e sha256 são os
    do arquivo compactado."""
    out = json.loads(json.dumps(cat))
    out.pop("failures", None)
    out.pop("warnings", None)
    out.pop("stale", None)
    for uf, entry in (out.get("ufs") or {}).items():
        for value in entry.values():
            path = value.get("file") if isinstance(value, dict) else None
            if isinstance(path, str) and _RELEASE_ONLY_NAME.match(path.rsplit("/", 1)[-1]):
                value.pop("file")
                value["release_asset"] = f"pardal-{uf}.zip"
                value["asset_path"] = f"{uf}/{path.rsplit('/', 1)[-1]}"
            elif isinstance(path, str) and _RELEASE_ASSET_NAME.match(path.rsplit("/", 1)[-1]):
                value.pop("file")
                value["release_asset"] = path.rsplit("/", 1)[-1]
    return out


def _git_head(repo: str) -> Optional[str]:
    """O SHA completo do HEAD de `repo` (antes do commit dos dados: o commit do gerador), ou None sem git."""
    done = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", "--quiet", "HEAD^{commit}"],
                          capture_output=True, text=True)
    sha = done.stdout.strip()
    return sha if done.returncode == 0 and len(sha) == 40 else None


def _manifests(packs: str) -> List[dict]:
    out = []
    for name in sorted(os.listdir(packs)) if os.path.isdir(packs) else []:
        path = os.path.join(packs, name, "manifesto.json")
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                out.append(json.load(f))
    return out


def catalog_block(published: dict, dist: str, repo: str, committed: bool, packs: str) -> dict:
    """O bloco `contract` do catálogo publicado (docs/CATALOGO.md, datakit/catalog_contract.py): os arquivos que vão
    para o repositório (sha256 do build), os zips que o release.py vai montar (iguais byte a byte; ele confere antes de
    criar a release) e o banco de cada estado. `committed`: os arquivos vão no commit desta geração."""
    sys.path.insert(0, GENERATOR_DIR)
    from datakit import catalog_contract
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import release
    repo_files = {rel: (_sha(os.path.join(dist, rel)), os.path.getsize(os.path.join(dist, rel)))
                  for rel in published_files(dist)}
    slug = os.environ.get("PARDAL_REPO") or os.environ.get("GITHUB_REPOSITORY") or catalog_contract.DEFAULT_REPO
    return catalog_contract.contract(
        published, repo_files=repo_files, zips=release.predict_zips(dist, published), committed=committed,
        generator_commit=_git_head(repo), repo=slug, extracts=catalog_contract.osm_extracts(_manifests(packs)))


def write_quality(repo: str) -> None:
    """O docs/QUALIDADE.md dos arquivos recém-montados. É acréscimo: um erro aqui vira aviso e não segura os dados."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import quality
        quality.write(repo)
    except Exception as e:  # noqa: BLE001
        print(f"::warning::{QUALITY} não foi escrito ({type(e).__name__}: {e})")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=REPO, help="raiz do repositório (padrão: pasta acima de gerador/)")
    ap.add_argument("--dist", default=os.path.join(GENERATOR_DIR, "data", "dist"))
    ap.add_argument("--packs", default=os.path.join(GENERATOR_DIR, "data", "packs"),
                    help="pacotes do build (manifesto.json de cada estado: os extratos do OpenStreetMap usados)")
    ap.add_argument("--commit", action="store_true", help="faz commit no repositório")
    ap.add_argument("--even-if-same", action="store_true",
                    help="faz o commit mesmo se só o catálogo mudou (a release do que está no repositório não saiu)")
    ap.add_argument("--accept-drop", action="store_true",
                    help="monta mesmo se alguma contagem cair demais em relação ao publicado (_COUNT_FIELDS)")
    ap.add_argument("--accept-failures", action="store_true",
                    help="monta mesmo se alguma fonte falhou no build (campo failures do catálogo)")
    args = ap.parse_args(argv)

    marker = os.path.join(args.dist, IN_PROGRESS_MARKER)
    if os.path.exists(marker):
        with open(marker, encoding="utf-8") as f:
            since = f.read().strip()
        sys.exit(f"build em andamento ou interrompido ({marker}: {since}); espere terminar ou rode o build de novo")

    files = published_files(args.dist)
    large_files = [f"{n} ({os.path.getsize(os.path.join(args.dist, n)) / 1e6:.1f} MB)"
                   for n in files + release_assets(args.dist)
                   if os.path.getsize(os.path.join(args.dist, n)) > MAX_FILE_BYTES]
    if large_files:
        sys.exit(f"arquivo acima de {MAX_FILE_BYTES / 1e6:.0f} MB (o GitHub recusa):\n  " + "\n  ".join(large_files))

    with open(os.path.join(args.dist, "catalogo.json"), encoding="utf-8") as f:
        cat = json.load(f)
    wrong = wrong_files(cat, args.dist)
    if wrong:
        sys.exit("o catálogo do build não descreve os arquivos dele; rode o build de novo:\n  " + "\n  ".join(wrong))

    for warning in cat.get("warnings") or []:
        print(f"aviso (não bloqueia): {warning}")
    if cat.get("failures") and not args.accept_failures:
        sys.exit("fontes falharam no build; rode de novo ou use --accept-failures:\n  " + "\n  ".join(cat["failures"]))

    published = os.path.join(args.repo, CATALOG)
    if not os.path.exists(published):
        published = os.path.join(args.repo, OLD_CATALOG)
    if os.path.exists(published):
        with open(published, encoding="utf-8") as f:
            problems = drops(json.load(f), cat, lambda uf: only_repeats(args.repo, args.dist, uf))
        if problems and not args.accept_drop:
            sys.exit("queda grande em relação ao que está publicado (fonte fora do ar no build?):\n  "
                     + "\n  ".join(problems)
                     + "\nconfira as linhas FALHOU no log do build; para montar assim mesmo: --accept-drop")
        for p in problems:
            print(f"aceito: {p}")

    wanted = {rel: os.path.join(args.dist, *rel.split("/")) for rel in files}
    for top in _MANAGED:
        for dirpath, _, files in os.walk(os.path.join(args.repo, top)):
            for fname in files:
                rel = os.path.relpath(os.path.join(dirpath, fname), args.repo).replace(os.sep, "/")
                if rel not in wanted:
                    os.remove(os.path.join(dirpath, fname))
    for rel, src in sorted(wanted.items()):
        dst = os.path.join(args.repo, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
    published_cat = rewrite_catalog(cat)
    if published_cat.get("built_at"):   # todo build grava; sem ele não há etiqueta de release para as URLs
        published_cat["contract"] = catalog_block(published_cat, args.dist, args.repo, args.commit, args.packs)
    else:
        print("aviso: catálogo sem built_at; sai sem o bloco contract")
    with open(os.path.join(args.repo, CATALOG), "w", encoding="utf-8") as f:
        json.dump(published_cat, f, ensure_ascii=False, indent=1)
    if os.path.exists(os.path.join(args.repo, OLD_CATALOG)):
        os.remove(os.path.join(args.repo, OLD_CATALOG))
    print(f"{len(wanted)} arquivos montados em {args.repo}")
    write_quality(args.repo)

    if not args.commit:
        return 0
    def git(*a: str) -> None:
        subprocess.run(["git", "-C", args.repo, *a], check=True)

    # Só os dados: o commit nunca leva o que mais estiver pendente no repositório (código do
    # gerador ainda não revisado, arquivos soltos). Inclui caminhos que só existem no índice
    # (pasta apagada por inteiro), para a remoção também entrar.
    paths = [p for p in (*_MANAGED, CATALOG, OLD_CATALOG, QUALITY)
             if os.path.exists(os.path.join(args.repo, p)) or subprocess.run(
                 ["git", "-C", args.repo, "ls-files", "--", p], capture_output=True, text=True).stdout.strip()]
    git("add", "-A", "--", *paths)
    staged = subprocess.run(["git", "-C", args.repo, "diff", "--cached", "--name-only"],
                            capture_output=True, text=True, check=True).stdout.split()
    if not staged:
        print("nada mudou")
        return 0
    if set(staged) <= {CATALOG, QUALITY} and not args.even_if_same:
        # só o catálogo mudou (data de geração; os sha256 dos arquivos são os mesmos): não vale um
        # commit nem uma release sem dado novo
        git("reset", "-q", "--", *staged)
        for path in staged:
            if subprocess.run(["git", "-C", args.repo, "cat-file", "-e", f"HEAD:{path}"], capture_output=True).returncode:
                os.remove(os.path.join(args.repo, *path.split("/")))     # ainda não estava no repositório
            else:
                git("checkout", "--", path)
        print("nada mudou nos dados (só a data do catálogo)")
        return 0
    git("commit", "-m", f"Dados gerados em {cat.get('built_at', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
