"""docs/QUALIDADE.md (scripts/quality.py): as medidas saem dos arquivos publicados e vão no commit dos dados."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

_SCRIPTS = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_SCRIPTS, f"{name}.py"))
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


quality = _load("quality")
pub = _load("publish")

HEADER = "lat,lng,kind,limit_kmh,source,active,end_lat,end_lng,direction_deg\n"
RADARS = (HEADER
          + "-16.1,-49.1,FIXED,60,DNIT+OSM,1,,,92\n"
          + "-16.2,-49.2,FIXED,,OSM,1,,,\n"
          + "-16.3,-49.3,FIXED,40,INMETRO,1,,,\n"
          + "-16.4,-49.4,FIXED,80,DER-GO,1,,,\n"
          + "-16.5,-49.5,FIXED,80,DER-GO,0,,,\n")         # inativo: fora da conta
CATALOG = {"built_at": "2027-01-01T16:11:35Z", "source_dates": {"DNIT": "2026-12-10", "DER-GO": "2027-01-01"},
           "ufs": {"GO": {"coverage": {"level": "federal+state"}}, "AC": {"coverage": {"level": "federal"}}}}


def _write(root, name, text):
    path = os.path.join(root, *name.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


class Quality(unittest.TestCase):
    def _text(self):
        with tempfile.TemporaryDirectory() as repo:
            _write(repo, "catalogo.json", json.dumps(CATALOG))
            _write(repo, "estados/GO/radares.csv", RADARS)
            _write(repo, "estados/AC/radares.csv", HEADER + "-9.9,-67.8,FIXED,,DNIT,1,,,\n")
            with open(quality.write(repo), encoding="utf-8") as f:
                return f.read()

    def test_shares_of_the_active_radars_by_state_and_country(self):
        text = self._text()
        # UF, radares, com limite, com sentido, 2+ fontes, só OSM, só endereço, fora do OSM
        self.assertIn("| GO | 4 | 75% | 25% | 25% | 25% | 25% | 50% |", text)
        self.assertIn("| AC | 1 | 0% | 0% | 0% | 0% | 0% | 100% |", text)
        self.assertIn("| **Brasil** | 5 | 60% | 20% | 20% | 20% | 20% | 60% |", text)

    def test_what_openstreetmap_alone_does_not_have_and_the_dates(self):
        text = self._text()
        self.assertIn("Dos 5 radares ativos, 4 estão em alguma fonte além do OpenStreetMap, e 3 deles (75%)", text)
        self.assertLess(text.index("| 10/12/2026 | DNIT |"), text.index("| 01/01/2027 | DER-GO |"))
        self.assertIn("Em AC, só há lista federal", text)
        self.assertIn("edição de 01/01/2027", text)

    def test_position_agreement_with_openstreetmap_by_source(self):
        def at(metres, source):       # ao norte de um ponto, em metros
            return {"lat": str(-16.0 + metres / 111_195), "lng": "-49.0", "source": source}
        radars = [at(0, "OSM"), at(40, "DNIT"), at(200, "DNIT"), at(2000, "DNIT"), at(3000, "DER-GO+OSM")]
        self.assertEqual(quality.agreement(radars), {"DNIT": (3, 2, 1), "DER-GO": (1, 1, 1)})
        radars = [at(0, "OSM")] + [at(10, "DNIT")] * 20 + [at(300, "DNIT")] * 10 + [at(20, "PRF")]
        section = "\n".join(quality._agreement_section(radars))
        self.assertIn("| DNIT | 30 | 30 | 67% |", section)
        self.assertIn("sem percentagem: PRF.", section)
        self.assertEqual(quality._agreement_section([at(0, "OSM"), at(10, "PRF")]), [])

    def test_without_radars_nothing_is_written(self):
        with tempfile.TemporaryDirectory() as repo:
            _write(repo, "catalogo.json", json.dumps(CATALOG))
            self.assertIsNone(quality.write(repo))
            self.assertFalse(os.path.exists(os.path.join(repo, "docs")))


class InTheWeeklyCommit(unittest.TestCase):
    """O publish.py escreve o arquivo e o põe no commit; com os dados iguais, ele sozinho não faz um."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo, self.dist = os.path.join(tmp.name, "repo"), os.path.join(tmp.name, "dist")
        env = mock.patch.dict(os.environ, {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                                           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
        env.start()
        self.addCleanup(env.stop)
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        _write(self.repo, "LEIAME.md", "x")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "inicial")
        _write(self.dist, "estados/GO/radares.csv", RADARS)

    def git(self, *a):
        return subprocess.run(["git", "-C", self.repo, *a], check=True, capture_output=True, text=True).stdout.strip()

    def publish(self, built):
        _write(self.dist, "catalogo.json", json.dumps({"built_at": built, "ufs": {"GO": {"counts": {"cameras": 4}}}}))
        self.assertEqual(pub.main(["--repo", self.repo, "--dist", self.dist, "--packs", self.repo + "-x", "--commit"]), 0)

    def test_it_goes_with_the_data_and_alone_does_not_make_a_commit(self):
        self.publish("2027-01-03T06:00:00Z")
        self.assertIn(pub.QUALITY, self.git("ls-files").split())
        head = self.git("rev-parse", "HEAD")
        self.publish("2027-01-04T06:00:00Z")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_an_error_in_it_does_not_hold_the_data(self):
        with mock.patch.dict("sys.modules", {"quality": mock.Mock(write=mock.Mock(side_effect=KeyError("lat")))}):
            self.publish("2027-01-03T06:00:00Z")
        self.assertIn("estados/GO/radares.csv", self.git("ls-files").split())
        self.assertNotIn(pub.QUALITY, self.git("ls-files").split())


if __name__ == "__main__":
    unittest.main()
