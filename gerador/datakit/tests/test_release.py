"""Release de uma geração (scripts/release.py): pacotes, nota, e a ordem entre o commit e a release."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
import zipfile
from unittest import mock

_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "release.py"))
_spec = importlib.util.spec_from_file_location("release", _PATH)
assert _spec is not None and _spec.loader is not None
rel = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rel)
import publish as pub  # noqa: E402 — o release.py põe a pasta scripts/ no caminho


def _cat(built, **ufs):
    return {"built_at": built, "ufs": {uf: {"counts": c} for uf, c in ufs.items()}}


class Notes(unittest.TestCase):
    def test_counts_differences_and_warnings(self):
        before = _cat("2026-09-30T12:13:21Z", BR={"cameras": 17798, "limits": 100, "limits_estimated": 5, "structs": 9},
                      GO={"cameras": 1428, "limits": 125500, "structs": 4929})
        new = _cat("2026-10-01T06:40:00Z", BR={"cameras": 17810, "limits": 100, "limits_estimated": 4, "structs": 9},
                   GO={"cameras": 1431, "limits": 125500, "structs": 4929})
        n = rel.release_notes(new, before, ["Inmetro GO: usada a cópia de 2026-09-30"], "https://github.com/x/y")
        self.assertIn("Dados gerados em 01/10/2026", n)
        self.assertIn("| Radares | 17.810 (+12) |", n)
        self.assertIn("| Pontos de limite estimado | 4 (−1) |", n)
        self.assertIn("| Pontos de limite sinalizado | 100 |", n)          # sem mudança: sem parênteses
        self.assertIn("| GO | 1.431 (+3) | 125.500 | 4.929 |", n)
        self.assertIn("Entre parênteses, a diferença para a geração anterior.", n)
        self.assertIn("## Avisos", n)
        self.assertIn("https://github.com/x/y/releases/latest/download/pardal-SP.zip", n)
        self.assertNotIn("| BR |", n)
        self.assertEqual(rel.tag_for(new), "dados-2026-10-01")

    def test_same_counts_as_before_say_so(self):
        same = {"BR": {"cameras": 17798, "limits": 100}, "GO": {"cameras": 1428}}
        n = rel.release_notes(_cat("2026-10-01T06:40:00Z", **same), _cat("2026-09-30T12:13:21Z", **same), [], "u")
        self.assertIn("Nenhum destes números mudou desde a geração anterior.", n)
        self.assertNotIn("Entre parênteses", n)

    def test_first_release_has_no_differences(self):
        n = rel.release_notes(_cat("2026-10-01T06:40:00Z", BR={"cameras": 1}, GO={"cameras": 1}), None, [], "u")
        self.assertNotIn("(+", n)
        self.assertNotIn("diferença para a geração anterior", n)
        self.assertNotIn("desde a geração anterior", n)
        self.assertNotIn("## Avisos", n)


class Assets(unittest.TestCase):
    def test_zips_per_state_brazil_and_cameras_only(self):
        with tempfile.TemporaryDirectory() as repo:
            for uf in ("GO", "SP"):
                os.makedirs(os.path.join(repo, "estados", uf))
                for f in ("radares.csv", "radares.gpx", "limites.csv", "estruturas.csv"):
                    with open(os.path.join(repo, "estados", uf, f), "w") as fh:
                        fh.write("x")
            os.makedirs(os.path.join(repo, "brasil"))
            for f in ("radares.csv", "radares.kml", "limites.csv", "limites_estimados.csv", "estruturas.csv"):
                with open(os.path.join(repo, "brasil", f), "w") as fh:
                    fh.write("x")
            with open(os.path.join(repo, "catalogo.json"), "w") as fh:
                json.dump(_cat("2026-10-01T06:40:00Z"), fh)
            out = os.path.join(repo, "_out")
            assets = [os.path.basename(a) for a in rel.build_assets(repo, out)]
            self.assertEqual(assets, ["pardal-GO.zip", "pardal-SP.zip", "pardal-brasil.zip",
                                      "pardal-brasil-radares.zip", "catalogo.json", "SHA256SUMS.txt"])
            with zipfile.ZipFile(os.path.join(out, "pardal-GO.zip")) as z:
                self.assertEqual(sorted(z.namelist()),
                                 ["GO/LICENCA-DADOS.txt", "GO/estruturas.csv", "GO/limites.csv", "GO/radares.csv",
                                  "GO/radares.gpx"])
            with zipfile.ZipFile(os.path.join(out, "pardal-brasil-radares.zip")) as z:
                self.assertEqual(sorted(z.namelist()),
                                 ["brasil/LICENCA-DADOS.txt", "brasil/radares.csv", "brasil/radares.kml"])
            with open(os.path.join(out, "SHA256SUMS.txt"), encoding="utf-8") as fh:
                self.assertEqual(len(fh.read().splitlines()), 5)


    def test_release_only_lines_go_into_the_state_zip_from_the_build(self):
        with tempfile.TemporaryDirectory() as repo, tempfile.TemporaryDirectory() as dist:
            os.makedirs(os.path.join(repo, "estados", "SP"))
            os.makedirs(os.path.join(repo, "brasil"))
            with open(os.path.join(repo, "estados", "SP", "radares.csv"), "w") as fh:
                fh.write("x")
            with open(os.path.join(repo, "catalogo.json"), "w") as fh:
                json.dump(_cat("2026-11-08T06:40:00Z"), fh)
            os.makedirs(os.path.join(dist, "estados", "SP"))
            for f in ("limites_trechos.csv", "radares.csv", "rascunho.txt"):   # só o trecho vem do build
                with open(os.path.join(dist, "estados", "SP", f), "w") as fh:
                    fh.write("do build")
            out = os.path.join(repo, "_out")
            rel.build_assets(repo, out, dist)
            with zipfile.ZipFile(os.path.join(out, "pardal-SP.zip")) as z:
                self.assertEqual(sorted(z.namelist()),
                                 ["SP/LICENCA-DADOS.txt", "SP/limites_trechos.csv", "SP/radares.csv"])
                self.assertEqual(z.read("SP/radares.csv"), b"x")   # o publicado, não o do build



class LicenseInEveryZip(unittest.TestCase):
    """Quem baixa só o zip recebe a licença e a atribuição (ODbL, OpenStreetMap, fontes)."""

    CAT = {"built_at": "2026-11-08T15:46:58Z",
           "ufs": {"GO": {"coverage": {"sources": ["OSM", "DNIT", "DER-GO"]}},
                   "SE": {"coverage": {"sources": ["DER-SE", "OSM"]}},
                   "BR": {"coverage": {"sources": ["GO+SE"]}}}}

    def test_state_text_names_its_sources_and_the_license(self):
        t = rel.license_text(self.CAT, "GO", "https://github.com/x/y")
        for must in ("ODbL 1.0", "© colaboradores do OpenStreetMap", "openstreetmap.org/copyright",
                     "DER-GO, DNIT, OSM", "estado GO", "2026-11-08 15:46:58 UTC", "https://github.com/x/y"):
            self.assertIn(must, t)
        self.assertNotIn("DER-SE", t)

    def test_brazil_text_joins_the_sources_of_every_state(self):
        t = rel.license_text(self.CAT, None, "u")
        self.assertIn("DER-GO, DER-SE, DNIT, OSM", t)
        self.assertNotIn("GO+SE", t)   # a entrada BR não é fonte


class DailyRelease(unittest.TestCase):
    """Release todo dia com dado novo; repositório só aos domingos."""

    def _cat(self, built, sha):
        return {"built_at": built, "source_dates": {"DNIT": built[:10]},
                "ufs_geojson": {"file": "brasil/ufs.geojson", "sha256": "u"},
                "ufs": {"SP": {"built_at": built, "counts": {"cameras": 1},
                               "cameras": {"file": "estados/SP/radares.csv", "sha256": sha},
                               "limit_lines": {"asset_path": "SP/limites_trechos.csv", "sha256": "t"}}}}

    def test_same_data_on_another_day_has_the_same_fingerprint(self):
        a, b = self._cat("2026-11-09T06:40:00Z", "x"), self._cat("2026-11-10T06:40:00Z", "x")
        self.assertEqual(rel.data_fingerprint(a), rel.data_fingerprint(b))
        self.assertNotEqual(rel.data_fingerprint(a), rel.data_fingerprint(self._cat("2026-11-10T06:40:00Z", "y")))
        self.assertIn(("SP/limites_trechos.csv", "t"), rel.data_fingerprint(a))
        self.assertEqual(rel.data_fingerprint(None), set())

    def test_skip_if_same_builds_nothing(self):
        with tempfile.TemporaryDirectory() as repo:
            with open(os.path.join(repo, "catalogo.json"), "w") as fh:
                json.dump(self._cat("2026-11-10T06:40:00Z", "x"), fh)
            prev = os.path.join(repo, "anterior.json")
            with open(prev, "w") as fh:
                json.dump(self._cat("2026-11-09T06:40:00Z", "x"), fh)
            out = os.path.join(repo, "_out")
            self.assertEqual(rel.main(["--repo", repo, "--previous", prev, "--out", out, "--skip-if-same"]), 0)
            self.assertFalse(os.path.exists(out))

    def test_release_only_notes_say_the_repository_is_weekly(self):
        cat = self._cat("2026-11-10T06:40:00Z", "x")
        self.assertIn("só nesta release", rel.release_notes(cat, None, [], "u", in_repo=False))
        self.assertIn("no commit desta versão", rel.release_notes(cat, None, [], "u"))


class Additions(unittest.TestCase):
    """pardal-gps.zip e mudancas.csv: vão na release quando dá, e a falta deles nunca a segura."""
    HEADER = "lat,lng,kind,limit_kmh,source,active,end_lat,end_lng,direction_deg\n"
    RADAR = "-16.680000,-49.250000,FIXED,60,DNIT,1,,,\n"
    NEW = "-23.500000,-46.600000,FIXED,40,OSM,1,,,\n"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo, self.out = tmp.name, os.path.join(tmp.name, "_out")
        os.makedirs(os.path.join(self.repo, "brasil"))
        self._write("brasil/radares.csv", self.HEADER + self.RADAR + self.NEW)
        self._write("catalogo.json", json.dumps(_cat("2027-01-02T12:00:00Z", BR={"cameras": 2})))
        self._write("antes.csv", self.HEADER + self.RADAR)
        self._write("antes.json", json.dumps(_cat("2027-01-01T12:00:00Z", BR={"cameras": 1})))

    def _write(self, name, text):
        with open(os.path.join(self.repo, *name.split("/")), "w", encoding="utf-8") as f:
            f.write(text)

    def _read(self, name):
        with open(os.path.join(self.out, name), encoding="utf-8") as f:
            return f.read()

    def _main(self, *more):
        self.assertEqual(rel.main(["--repo", self.repo, "--out", self.out, "--previous",
                                   os.path.join(self.repo, "antes.json"), *more]), 0)

    def test_the_release_says_what_changed_and_carries_the_gps_files(self):
        self._main("--previous-radars", os.path.join(self.repo, "antes.csv"))
        sums, notes = self._read("SHA256SUMS.txt"), self._read("NOTAS.md")
        self.assertIn("  pardal-gps.zip", sums)
        self.assertIn("  mudancas.csv", sums)
        self.assertIn("## O que mudou nos radares", notes)
        self.assertIn("Desde a edição de 01/01/2027: 1 novo, 0 retirados", notes)
        self.assertIn("- `pardal-gps.zip`", notes)
        self.assertIn("NEW,", self._read("mudancas.csv"))

    def test_without_the_previous_radars_there_is_no_change_list(self):
        self._write("pagina.csv", "<html>Not Found</html>")
        for more in ((), ("--previous-radars", os.path.join(self.repo, "nao-existe.zip")),
                     ("--previous-radars", os.path.join(self.repo, "pagina.csv"))):
            self._main(*more)
            self.assertNotIn("mudancas.csv", self._read("SHA256SUMS.txt"))
            self.assertNotIn("## O que mudou", self._read("NOTAS.md"))

    def test_a_broken_gps_file_does_not_hold_the_release(self):
        with mock.patch.object(rel, "license_text", return_value="x"), \
                mock.patch.dict("sys.modules", {"gps": mock.Mock(NAME="pardal-gps.zip",
                                                                  build=mock.Mock(side_effect=KeyError("lat")))}):
            assets = [os.path.basename(a) for a in rel.build_assets(self.repo, self.out)]
        self.assertNotIn("pardal-gps.zip", assets)
        self.assertEqual(assets[-2:], ["catalogo.json", "SHA256SUMS.txt"])

    def test_the_workflow_hands_the_previous_radars_to_every_call(self):
        path = os.path.join(os.path.dirname(_PATH), "..", "..", ".github", "workflows", "gerar-dados.yml")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        calls = text.count('python scripts/release.py --previous "$prev"')
        self.assertEqual(calls, 3)
        self.assertEqual(text.count('python scripts/release.py --previous "$prev" --previous-radars "$radars"'), calls)
        self.assertIn("releases/latest/download/pardal-brasil-radares.zip", text)


class FakeGitHub:
    """As releases de um GitHub de mentira, por trás do `gh`. `create`: a resposta de cada tentativa de criar ("ok", "erro",
    "rascunho" = cai no meio dos anexos, "sem resposta" = sai, mas o gh diz que falhou); acabada a lista, "ok"."""

    def __init__(self, releases=None, create=(), offline=False):
        self.releases, self.create, self.offline = dict(releases or {}), list(create), offline
        self.calls, self.targets = [], []

    def __call__(self, args):
        self.calls.append(list(args[:3]))

        def answer(code, out="", err=""):
            return subprocess.CompletedProcess(args, code, out, err)
        verb, tag = args[1], args[2]
        if verb == "view":
            if self.offline:
                return answer(1, err="error connecting to api.github.com")
            state = self.releases.get(tag)
            return answer(0, "true\n" if state == "draft" else "false\n") if state else answer(1, err="release not found")
        if verb == "delete":
            del self.releases[tag]
            return answer(0)
        self.targets.append(args[args.index("--target") + 1])
        how = self.create.pop(0) if self.create else "ok"
        if how in ("ok", "sem resposta"):
            self.releases[tag] = "published"
        elif how == "rascunho":
            self.releases[tag] = "draft"
        return answer(0) if how == "ok" else answer(1, err="HTTP 502")


class CommitAndRelease(unittest.TestCase):
    """O catálogo do commit aponta para a release da mesma geração: sai um e outro, ou nenhum. Com repositórios git de verdade."""
    TAG = "dados-2026-12-27"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.remote, self.repo, self.dist, self.out = (os.path.join(tmp.name, n) for n in ("remoto", "repo", "dist", "out"))
        env = mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                                           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
        env.start()
        self.addCleanup(env.stop)
        self.git(tmp.name, "init", "-q", "--bare", "-b", "main", self.remote)
        self.git(tmp.name, "clone", "-q", self.remote, self.repo)
        self._write(self.repo, "LEIAME.md", "x")
        self.git(self.repo, "add", "-A")
        self.git(self.repo, "commit", "-q", "-m", "inicial")
        self.git(self.repo, "push", "-q", "-u", "origin", "HEAD:main")
        # um build mínimo, montado e posto no commit pelo publish.py
        self._write(self.dist, "estados/GO/radares.csv", "lat,lng\n-16,-49\n")
        self._write(self.dist, "catalogo.json", json.dumps({"built_at": "2026-12-27T13:51:58Z",
                                                            "ufs": {"GO": {"counts": {"cameras": 1}}}}))
        self.assertEqual(pub.main(["--repo", self.repo, "--dist", self.dist, "--packs", self.out, "--commit"]), 0)

    def git(self, folder, *a):
        return subprocess.run(["git", "-C", folder, *a], check=True, capture_output=True, text=True).stdout.strip()

    def _write(self, root, name, text):
        path = os.path.join(root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def publish(self, github):
        """release.py --push --create com o `github` no lugar do gh; devolve as esperas."""
        real, waits = subprocess.run, []

        def run(cmd, *a, **kw):
            return github(cmd[1:]) if cmd[0] == "gh" else real(cmd, *a, **{"capture_output": True, **kw})
        with mock.patch.object(rel.subprocess, "run", run), mock.patch.object(rel.time, "sleep", waits.append):
            self.assertEqual(rel.main(["--repo", self.repo, "--dist", self.dist, "--out", self.out, "--push", "--create"]), 0)
        return waits

    def remote_files(self):
        return self.git(self.remote, "ls-tree", "-r", "--name-only", "main").split()

    def test_the_commit_goes_first_and_the_release_points_to_it(self):
        github = FakeGitHub()
        self.publish(github)
        self.assertIn("catalogo.json", self.remote_files())
        self.assertEqual(github.releases, {self.TAG: "published"})
        self.assertEqual(github.targets, [self.git(self.remote, "rev-parse", "main")])

    def test_the_release_of_the_day_already_exists_and_nothing_goes_out(self):
        # publicar à mão num dia que já teve release: o commit saía, e o catálogo dele apontava para a release da outra geração
        github = FakeGitHub({self.TAG: "published"})
        with self.assertRaisesRegex(SystemExit, "já existe.*nada foi publicado"):
            self.publish(github)
        self.assertEqual(self.remote_files(), ["LEIAME.md"])
        self.assertEqual(github.targets, [])

    def test_attachments_different_from_the_catalog_or_no_answer_and_nothing_goes_out(self):
        with self.assertRaisesRegex(RuntimeError, "não disse se a release"):
            self.publish(FakeGitHub(offline=True))
        self._write(self.repo, "estados/GO/radares.csv", "lat,lng\n-15,-48\n")
        with self.assertRaisesRegex(SystemExit, "não descreve os anexos"):
            self.publish(FakeGitHub())
        self.assertEqual(self.remote_files(), ["LEIAME.md"])

    def test_a_commit_that_arrived_during_the_generation_stays_under_the_data(self):
        other = self.repo + "-outro"
        self.git(self.repo, "clone", "-q", self.remote, other)
        self._write(other, "gerador/novo.py", "x = 1\n")
        self.git(other, "add", "-A")
        self.git(other, "commit", "-q", "-m", "código novo")
        self.git(other, "push", "-q")
        github = FakeGitHub()
        self.publish(github)
        self.assertEqual(set(self.remote_files()), {"LEIAME.md", "catalogo.json", "estados/GO/radares.csv", "gerador/novo.py"})
        self.assertEqual(github.targets, [self.git(self.remote, "rev-parse", "main")])

    def test_a_creation_that_fails_is_tried_again_without_the_draft_it_left(self):
        github = FakeGitHub(create=["rascunho", "erro"])
        self.assertEqual(self.publish(github), [rel.CREATE_WAIT_S, 2 * rel.CREATE_WAIT_S])
        self.assertEqual((github.releases, len(github.targets)), ({self.TAG: "published"}, 3))
        self.assertIn(["release", "delete", self.TAG], github.calls)

    def test_a_draft_of_an_interrupted_creation_does_not_hold_the_tag(self):
        github = FakeGitHub({self.TAG: "draft"})
        self.publish(github)
        self.assertEqual(github.releases, {self.TAG: "published"})

    def test_created_but_the_answer_was_lost(self):
        github = FakeGitHub(create=["sem resposta"])
        self.publish(github)
        self.assertEqual((github.releases, len(github.targets)), ({self.TAG: "published"}, 1))

    def test_no_release_after_every_attempt_fails_the_job(self):
        with self.assertRaisesRegex(SystemExit, "não saiu"):
            self.publish(FakeGitHub(create=["erro"] * 9))

    def test_the_same_data_is_committed_again_only_when_asked(self):
        # a segunda geração do dia, depois de uma release que não saiu, costuma trazer os mesmos dados
        head = self.git(self.repo, "rev-parse", "HEAD")
        self._write(self.dist, "catalogo.json", json.dumps({"built_at": "2026-12-27T19:02:11Z",
                                                            "ufs": {"GO": {"counts": {"cameras": 1}}}}))
        args = ["--repo", self.repo, "--dist", self.dist, "--packs", self.out, "--commit"]
        self.assertEqual((pub.main(args), self.git(self.repo, "rev-parse", "HEAD")), (0, head))
        self.assertEqual(pub.main([*args, "--even-if-same"]), 0)
        self.assertEqual(self.git(self.repo, "show", "--name-only", "--pretty=format:", "HEAD"), "catalogo.json")


if __name__ == "__main__":
    unittest.main()
