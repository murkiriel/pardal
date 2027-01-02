"""Testes da publicação (scripts/publish.py) e das novas tentativas de download (_http).

    python -m unittest discover -s datakit/tests -t .     # de dentro de gerador/
"""
import importlib.util
import os
import re
import subprocess
import tempfile
import unittest

import requests

from datakit.sources import _http

_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "publish.py"))
_spec = importlib.util.spec_from_file_location("publicar", _PATH)
assert _spec is not None and _spec.loader is not None
pub = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pub)


def _cat(**ufs):
    return {"ufs": {uf: {"counts": c} for uf, c in ufs.items()}}


class Drops(unittest.TestCase):
    OLD = _cat(SP={"cameras": 4772, "limits": 459962, "structs": 20092},
               GO={"cameras": 1515, "limits": 120941, "structs": 4915})

    def test_same_or_growing_passes(self):
        new = _cat(SP={"cameras": 4800, "limits": 459962, "structs": 20092},
                   GO={"cameras": 1515, "limits": 125310, "structs": 4915})
        self.assertEqual(pub.drops(self.OLD, new), [])

    def test_a_source_down_is_caught(self):
        # CET-SP fora do ar: ~43 mil pontos de limite a menos em SP
        new = _cat(SP={"cameras": 4772, "limits": 416991, "structs": 20092},
                   GO={"cameras": 1515, "limits": 120941, "structs": 4915})
        self.assertEqual(pub.drops(self.OLD, new), ["SP: limites 459962 -> 416991 (-9%)"])

    def test_small_states_do_not_trip_on_a_few_items(self):
        old = _cat(AC={"cameras": 5, "limits": 6301, "structs": 377})
        new = _cat(AC={"cameras": 3, "limits": 6301, "structs": 377})   # -40%, mas só 2 radares
        self.assertEqual(pub.drops(old, new), [])

    def test_failures_list_never_reaches_the_published_catalog(self):
        self.assertNotIn("failures", pub.rewrite_catalog({"ufs": {}, "failures": ["CET-SP: erro"]}))

    def test_missing_state_and_big_drop(self):
        new = _cat(SP={"cameras": 2000, "limits": 459962, "structs": 20092})
        self.assertEqual(pub.drops(self.OLD, new), ["GO: sumiu do catálogo", "SP: radares 4772 -> 2000 (-58%)"])

    # contagens de dezembro de 2026
    KINDS = {"limit_lines": 160189, "bumps": 35631, "hazards": 3052, "tolls": 285, "portable_radar": 91,
             "enforcement_cameras": 1310, "potholes": 730, "moto_accidents": 46}

    @staticmethod
    def _state(counts, files=None):
        entry = {"counts": counts, **{key: {"count": counts.get(key)} for key in (counts if files is None else files)}}
        return {"ufs": {"SP": entry}}

    def test_every_kind_of_data_is_compared(self):
        old = self._state(self.KINDS)
        for key, n in self.KINDS.items():
            with self.subTest(key):
                new = self._state({**self.KINDS, key: n // 10})
                self.assertEqual(len(pub.drops(old, new)), 1, pub.drops(old, new))

    def test_a_file_that_leaves_the_catalog_counts_as_zero(self):
        old = self._state(self.KINDS)
        for key in self.KINDS:
            with self.subTest(key):
                # a contagem continua no manifesto, o arquivo não
                new = self._state(self.KINDS, files=[k for k in self.KINDS if k != key])
                self.assertEqual(len(pub.drops(old, new)), 1, pub.drops(old, new))
        self.assertEqual(len(pub.drops(old, self._state({}))), len(self.KINDS))

    def test_the_changes_already_published_still_pass(self):
        # BA, novembro de 2026: levantamento novo do DNIT; AP: poucos trechos; um pedágio a menos
        for key, before, after in (("potholes", 341, 213), ("potholes", 19, 4), ("tolls", 62, 61),
                                   ("moto_accidents", 4, 2), ("hazards", 11, 10)):
            with self.subTest(key=key, before=before):
                self.assertEqual(pub.drops(self._state({key: before}), self._state({key: after})), [])

    def test_small_files_have_a_smaller_floor(self):
        self.assertEqual(pub.drops(self._state({"bumps": 208}), self._state({"bumps": 180})),
                         ["SP: lombadas 208 -> 180 (-13%)"])
        self.assertEqual(pub.drops(self._state({"tolls": 7}), self._state({})), ["SP: pedágios 7 -> 0 (-100%)"])

    def test_first_publication_has_nothing_to_compare(self):
        self.assertEqual(pub.drops({}, self.OLD), [])


class FilesOfTheCatalog(unittest.TestCase):
    """O publish.py confere o sha256 de todo arquivo do catálogo do build, e não só dos radares, limites e estruturas."""

    def _refused(self, damage):
        import hashlib
        import json
        with tempfile.TemporaryDirectory() as tmp:
            dist, cat = os.path.join(tmp, "dist"), {"built_at": "2026-12-27T13:51:58Z", "ufs": {"SP": {}}}
            for key, name in (("cameras", "estados/SP/radares.csv"), ("bumps", "estados/SP/lombadas.csv"),
                              ("limit_lines", "estados/SP/limites_trechos.csv"), ("ufs_geojson", "brasil/ufs.geojson")):
                path = os.path.join(dist, *name.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(key)
                meta = {"file": name, "count": 1, "bytes": len(key), "sha256": hashlib.sha256(key.encode()).hexdigest()}
                (cat if key == "ufs_geojson" else cat["ufs"]["SP"])[key] = meta
            with open(os.path.join(dist, "catalogo.json"), "w", encoding="utf-8") as f:
                json.dump(cat, f)
            damage(dist)
            os.makedirs(os.path.join(tmp, "repo"))
            try:
                pub.main(["--repo", os.path.join(tmp, "repo"), "--dist", dist, "--packs", tmp])
                return ""
            except SystemExit as e:
                self.assertEqual(os.listdir(os.path.join(tmp, "repo")), [])
                return str(e.code)

    def test_a_file_cut_short_or_missing_bars_the_publication(self):
        self.assertEqual(self._refused(lambda dist: None), "")
        for name in ("estados/SP/radares.csv", "estados/SP/lombadas.csv", "estados/SP/limites_trechos.csv", "brasil/ufs.geojson"):
            path = name.split("/")
            self.assertIn(f"{name}: sha256 não confere", self._refused(lambda dist, p=path: open(os.path.join(dist, *p), "w").close()))
            self.assertIn(f"{name}: não existe", self._refused(lambda dist, p=path: os.remove(os.path.join(dist, *p))))


class RepeatsThatLeave(unittest.TestCase):
    """A contagem de radares cai quando sai uma repetição, e nenhum lugar fica sem aviso: a queda é conferida no mapa."""
    HEAD = "lat,lng,kind,limit_kmh,source,active,end_lat,end_lng,direction_deg\n"

    def _run(self, before, after):
        """O publish.py de verdade, sobre um repositório e um dist com um estado: (saiu com erro?, o que ele disse)."""
        import contextlib
        import hashlib
        import io
        import json
        with tempfile.TemporaryDirectory() as tmp:
            for root, rows in (("repo", before), ("dist", after)):
                text = self.HEAD + "".join(f"{lat:.6f},{lng:.6f},FIXED,60,{source},{active},,,{way}\n" for lat, lng, source, active, way in rows)
                os.makedirs(os.path.join(tmp, root, "estados", "SP"))
                os.makedirs(os.path.join(tmp, root, "brasil"))
                with open(os.path.join(tmp, root, "estados", "SP", "radares.csv"), "w", encoding="utf-8") as f:
                    f.write(text)
                cat = {"ufs": {"SP": {"counts": {"cameras": len(rows)}, "cameras": {
                    "file": "estados/SP/radares.csv", "count": len(rows), "sha256": hashlib.sha256(text.encode()).hexdigest()}}}}
                with open(os.path.join(tmp, root, "catalogo.json"), "w", encoding="utf-8") as f:
                    json.dump(cat, f)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                try:
                    pub.main(["--repo", os.path.join(tmp, "repo"), "--dist", os.path.join(tmp, "dist"), "--packs", tmp])
                    refused = ""
                except SystemExit as e:
                    refused = str(e.code)
            return refused, out.getvalue()

    # 1.000 radares a 1,1 km um do outro; em 100 deles, a mesma fonte repete o radar 110 m adiante
    ALONE = [(-23.0 + i / 100, -47.0, "DER-SP", 1, "") for i in range(1000)]
    TWICE = [(lat + 0.001, lng, source, on, way) for lat, lng, source, on, way in ALONE[:100]]

    def test_radars_listed_twice_may_leave(self):
        refused, said = self._run([*self.ALONE, *self.TWICE], self.ALONE)
        self.assertEqual("", refused)
        self.assertIn("SP tem menos radares, mas só 0 dos 1100 lugares ativos ficam sem nenhum da mesma fonte a até 300 m", said)

    def test_places_left_without_a_radar_stop_it(self):
        refused, _ = self._run([*self.ALONE, *self.TWICE], [*self.ALONE[100:], *self.ALONE[:20]])
        self.assertIn("SP: radares 1100 -> 920 (-16%)", refused)

    def test_a_source_down_is_not_a_repeat_of_the_osm_next_to_it(self):
        both = [r for lat, lng, _, on, way in self.ALONE[:500] for r in ((lat, lng, "CET-SP", on, way), (lat + 0.001, lng, "OSM", on, way))]
        refused, _ = self._run(both, both[1::2])
        self.assertIn("SP: radares 1000 -> 500 (-50%)", refused)
        joined = [(lat, lng, "CET-SP+OSM", on, way) for lat, lng, _, on, way in both]       # o que o OSM também tem continua dele
        self.assertEqual("", self._run(joined, both[1::2])[0])

    def test_the_other_direction_or_an_inactive_one_does_not_replace_it(self):
        two_ways = [(lat, lng, source, on, way) for lat, lng, source, on, _ in self.ALONE[:300] for way in ("0", "180")]
        self.assertIn("600 -> 300", self._run(two_ways, two_ways[::2])[0])
        self.assertIn("1100 -> 1000", self._run([*self.ALONE, *self.TWICE], [(*r[:3], 0, "") for r in self.ALONE])[0])

    def test_without_the_file_to_compare_the_drop_stops_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(pub.only_repeats(tmp, tmp, "SP"))


class Failures(unittest.TestCase):
    def test_registered_once_and_listed(self):
        from datakit import failures
        before = len(failures.recorded())
        failures.record("CET-SP", ConnectionResetError("reset"))
        failures.record("CET-SP", ConnectionResetError("reset"))
        self.assertEqual(len(failures.recorded()), before + 1)
        self.assertTrue(failures.recorded()[-1].startswith("CET-SP: ConnectionResetError"))


class OsmUpdate(unittest.TestCase):
    def test_downloads_only_a_newer_extract(self):
        from datakit.sources.osm_pbf import needs_update
        old, new = "Mon, 28 Sep 2026 22:49:39 GMT", "Tue, 29 Sep 2026 21:10:02 GMT"
        self.assertTrue(needs_update(old, new))
        self.assertFalse(needs_update(new, new))
        self.assertFalse(needs_update(new, old))
        self.assertTrue(needs_update("", new))        # sem data guardada: baixa
        self.assertTrue(needs_update(old, ""))        # Geofabrik sem data: baixa


class Retries(unittest.TestCase):
    def _flaky(self, errors):
        calls = []

        def fn():
            calls.append(1)
            if len(calls) <= len(errors):
                raise errors[len(calls) - 1]
            return "ok"
        return fn, calls

    def test_retries_a_dropped_connection_then_succeeds(self):
        fn, calls = self._flaky([requests.exceptions.ChunkedEncodingError("reset")])
        waits = []
        self.assertEqual(_http.with_retries(fn, sleep_fn=waits.append), "ok")
        self.assertEqual((len(calls), waits), (2, [_http.WAIT_S]))

    def test_gives_up_after_the_last_attempt(self):
        fn, calls = self._flaky([requests.ConnectionError("x")] * 5)
        with self.assertRaises(requests.ConnectionError):
            _http.with_retries(fn, sleep_fn=lambda s: None)
        self.assertEqual(len(calls), _http.ATTEMPTS)

    def test_client_errors_are_not_retried(self):
        resp = requests.Response()
        resp.status_code = 404
        fn, calls = self._flaky([requests.HTTPError(response=resp)])
        with self.assertRaises(requests.HTTPError):
            _http.with_retries(fn, sleep_fn=lambda s: None)
        self.assertEqual(len(calls), 1)
        resp.status_code = 503
        self.assertTrue(_http.is_transient(requests.HTTPError(response=resp)))

    def test_curl_failure_reads_like_a_requests_one(self):
        """O portal da PBH só abre pelo curl. O código 22 dele serve para 404 e para 503: quem diz qual é o texto."""
        from unittest import mock
        url = "https://dados.pbh.gov.br/api/3/action/package_show"
        for said, transient, name in (("curl: (22) The requested URL returned error: 503", True, "HTTPError 503"),
                                      ("curl: (22) The requested URL returned error: 403 Forbidden", False, "HTTPError 403"),
                                      ("curl: (22) sem o código", False, "HTTPError")):
            e = _http.curl_error(url, 22, said)
            self.assertEqual((_http.is_transient(e), _http.describe(e)), (transient, f"{name} em dados.pbh.gov.br"))
        e = _http.curl_error(url, 28, "curl: (28) Connection timed out")
        self.assertTrue(_http.is_transient(e))
        self.assertEqual(_http.describe(e), "ConnectionError em dados.pbh.gov.br")
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess(
                [], 22, b"", b"curl: (22) The requested URL returned error: 404")) as run:
            with self.assertRaises(requests.HTTPError):
                _http.get_bytes_curl(url)
        self.assertEqual(run.call_count, 1)                                   # 404 não se tenta de novo
        with mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"ok", b"")):
            self.assertEqual(_http.get_bytes_curl(url), b"ok")

    def test_describe_says_the_code_and_the_server_that_failed(self):
        resp = requests.Response()
        resp.status_code, resp.url = 403, "https://servicodados.ibge.gov.br/api/v1/localidades/estados/31/municipios"
        self.assertEqual(_http.describe(requests.HTTPError("x", response=resp)),
                         "HTTPError 403 em servicodados.ibge.gov.br")
        self.assertEqual(_http.describe(requests.ConnectTimeout("x", request=requests.Request("GET", "https://a.gov.br/b"))),
                         "ConnectTimeout em a.gov.br")
        self.assertEqual(_http.describe(ConnectionError("x")), "ConnectionError")   # sem servidor, só a classe
        self.assertEqual(_http.describe(ValueError("x")), "ValueError")
        # a fonte escreveu por que não leu: a mensagem vale mais que a classe, cortada para caber no aviso
        self.assertEqual(_http.describe(RuntimeError("conjunto sem\n as placas")), "RuntimeError: conjunto sem as placas")
        self.assertEqual(len(_http.describe(RuntimeError("x" * 500))), len("RuntimeError: ") + 120)


if __name__ == "__main__":
    unittest.main()


class Resilience(unittest.TestCase):
    def setUp(self):
        from unittest import mock
        _http._DEAD_HOSTS.clear()
        # as esperas entre tentativas (5 s, 10 s) não precisam acontecer de verdade no teste
        self._sleep = mock.patch.object(_http.time, "sleep", lambda s: None)
        self._sleep.start()

    def tearDown(self):
        self._sleep.stop()
        _http._DEAD_HOSTS.clear()

    def test_host_that_never_connects_is_skipped_for_the_rest_of_the_run(self):
        calls = []

        def boom():
            calls.append(1)
            raise requests.ConnectTimeout("sem conexão")
        orig = _http.WAIT_S
        _http.WAIT_S = 0
        try:
            with self.assertRaises(requests.ConnectTimeout):
                _http.guarded("https://servicos.exemplo.gov.br/a.json", boom)
            self.assertEqual(len(calls), _http.ATTEMPTS)
            with self.assertRaises(requests.ConnectionError) as failed:
                _http.guarded("https://servicos.exemplo.gov.br/b.json", boom)
            self.assertEqual(_http.describe(failed.exception), "ConnectionError em servicos.exemplo.gov.br")
            self.assertEqual(len(calls), _http.ATTEMPTS)           # nem tentou de novo
            self.assertEqual(_http.guarded("https://outro.gov.br/x", lambda: "ok"), "ok")
        finally:
            _http.WAIT_S = orig
            _http._DEAD_HOSTS.clear()

    def test_read_timeout_does_not_condemn_the_host(self):
        orig = _http.WAIT_S
        _http.WAIT_S = 0
        try:
            def slow():
                raise requests.ReadTimeout("lento")
            with self.assertRaises(requests.ReadTimeout):
                _http.guarded("https://lento.gov.br/a", slow)
            self.assertNotIn("lento.gov.br", _http._DEAD_HOSTS)
        finally:
            _http.WAIT_S = orig

    def test_cet_uses_the_saved_copy_and_warns_when_power_bi_fails(self):
        import json
        import tempfile
        from unittest import mock
        from datakit import failures
        from datakit.sources import cet_sp
        raw = tempfile.mkdtemp()
        rows = [{"CÓDIGO LOCAL": "1", "LATITUDE": -23.60, "LONGITUDE": -46.66, "DESCRIÇÃO DO LOCAL": "R X",
                 "ENQUADRAMENTOS": "V", "VELOCIDADE": "50 km/h", "DESATIVAÇÃO": None}]
        no_github = mock.patch("datakit.sources._http.get_bytes", side_effect=ConnectionError("sem rede"))
        with mock.patch.object(cet_sp._powerbi, "model_id", return_value=1), \
                mock.patch.object(cet_sp._powerbi, "query_table", return_value=rows), no_github:
            self.assertEqual(len(cet_sp.load(raw)[0]), 1)             # leitura boa: guarda a cópia
        before = len(failures.warnings())
        with mock.patch.object(cet_sp._powerbi, "model_id", side_effect=RuntimeError("mudou")), no_github:
            self.assertEqual(len(cet_sp.load(raw)[0]), 1)             # falhou (e a reserva do GitHub também): usa a cópia
        self.assertEqual(len(failures.warnings()), before + 1)
        self.assertIn("CET-SP", failures.warnings()[-1])
        with open(os.path.join(raw, cet_sp.CACHE_FILE), encoding="utf-8") as f:
            self.assertEqual(json.load(f), rows)

    def test_inmetro_state_without_copy_is_a_failure_with_copy_a_warning(self):
        import tempfile
        from unittest import mock
        from datakit import failures
        from datakit.sources import inmetro
        raw = tempfile.mkdtemp()
        os.makedirs(os.path.join(raw, "inmetro"))
        with open(os.path.join(raw, "inmetro", "GO.json"), "w", encoding="utf-8") as f:
            f.write("[]")
        f0, a0 = len(failures.recorded()), len(failures.warnings())
        with mock.patch.object(inmetro, "get_bytes", side_effect=requests.ConnectTimeout("x")):
            inmetro.load(raw)
        self.assertEqual(len(failures.recorded()) - f0, 25)            # 25 UFs sem cópia (o DF não tem arquivo)
        self.assertEqual(len(failures.warnings()) - a0, 1)            # GO usou a cópia
        self.assertTrue(failures.warnings()[-1].startswith("Inmetro GO"))

    def test_a_bad_answer_from_inmetro_does_not_erase_the_saved_copy(self):
        import json
        import tempfile
        from unittest import mock
        from datakit import failures
        from datakit.sources import inmetro
        meter = {"Municipio": "GOIANIA", "LocalVerificacao": "BR-060, KM 10"}   # sem SiglaUf: a UF é a do arquivo
        good = json.dumps([meter] * 10).encode()
        answers = {"página de bloqueio": b"<html>Acesso negado</html>", "lista vazia": b"[]", "erro em JSON": b'{"erro": "x"}',
                   "outra lista": b'[{"a": 1}, {"a": 2}, {"a": 3}, {"a": 4}, {"a": 5}]',
                   "arquivo pela metade": good[:len(good) // 2], "poucos medidores": json.dumps([meter] * 4).encode()}
        for name, answer in answers.items():
            with self.subTest(name):
                raw = tempfile.mkdtemp()
                copy = os.path.join(raw, "inmetro", "GO.json")
                os.makedirs(os.path.dirname(copy))
                with open(copy, "wb") as f:
                    f.write(good)
                with mock.patch.object(failures, "_FAILURES", []), mock.patch.object(failures, "_WARNINGS", []), \
                        mock.patch.object(failures, "_STALE", {}), mock.patch.object(inmetro, "get_bytes", return_value=answer):
                    meters = inmetro.load(raw)
                    warned, failed = failures.warnings(), failures.recorded()
                with open(copy, "rb") as f:
                    self.assertEqual(f.read(), good)
                self.assertEqual(len([m for m in meters if m.uf == "GO"]), 10)
                self.assertTrue([w for w in warned if w.startswith("Inmetro GO")])
                self.assertFalse([w for w in failed if w.startswith("Inmetro GO")])
        self.assertEqual([], [n for n in os.listdir(os.path.dirname(copy)) if n.endswith(".part")])

    def test_a_bad_answer_from_inmetro_with_no_copy_is_a_failure(self):
        import tempfile
        from unittest import mock
        from datakit import failures
        from datakit.sources import inmetro
        for stored in (None, b"<html>Acesso negado</html>"):
            with self.subTest(stored=stored):
                raw = tempfile.mkdtemp()
                os.makedirs(os.path.join(raw, "inmetro"))
                if stored:
                    with open(os.path.join(raw, "inmetro", "GO.json"), "wb") as f:
                        f.write(stored)
                with mock.patch.object(failures, "_FAILURES", []), mock.patch.object(failures, "_WARNINGS", []), \
                        mock.patch.object(failures, "_STALE", {}), \
                        mock.patch.object(inmetro, "get_bytes", return_value=b"<html></html>"):
                    self.assertEqual(inmetro.load(raw), [])
                    self.assertTrue([w for w in failures.recorded() if w.startswith("Inmetro GO")])
                self.assertEqual(os.path.exists(os.path.join(raw, "inmetro", "GO.json")), bool(stored))

    def test_warnings_never_reach_the_published_catalog(self):
        self.assertNotIn("warnings", pub.rewrite_catalog({"ufs": {}, "warnings": ["Inmetro DF: cópia"]}))


class OsmDatedFallback(unittest.TestCase):
    """O <região>-latest.osm.pbf da Geofabrik em laço de redirecionamento (301 para si mesmo).
    Os casos da mudança para subpastas e do datado do dia em 404 estão em test_osm_pbf_geofabrik.py."""
    BASE = "https://download.geofabrik.de/south-america/brazil"
    LISTING = ('<a href="sudeste-260929.osm.pbf">sudeste-260929.osm.pbf</a>'
               '<a href="sudeste-260930.osm.pbf">sudeste-260930.osm.pbf</a>'
               '<a href="sudeste-260930.osm.pbf.md5">sudeste-260930.osm.pbf.md5</a>'
               '<a href="sudeste-latest.osm.pbf">sudeste-latest.osm.pbf</a>'
               '<a href="sul-261001.osm.pbf">sul-261001.osm.pbf</a>')
    STAMP = "Wed, 30 Sep 2026 21:10:02 GMT"

    def setUp(self):
        import tempfile
        from unittest import mock
        from datakit.sources import osm_pbf
        self.osm, self.mock = osm_pbf, mock
        self.raw = tempfile.mkdtemp()
        self.asked = []
        self.waits = []
        osm_pbf._LISTINGS.clear()        # a listagem de cada região fica guardada pela execução inteira
        self._sleep = mock.patch.object(_http.time, "sleep", self.waits.append)
        self._sleep.start()

    def tearDown(self):
        self._sleep.stop()
        self.osm._LISTINGS.clear()

    def _urlopen(self, latest_loops=True, dated_ok=True):
        """urlopen simulado: o -latest em laço (como o urllib relata) e o datado respondendo."""
        import io
        from urllib.error import HTTPError

        class Resp(io.BytesIO):
            headers = {"Last-Modified": self.STAMP}

        def fake(req, timeout=None):
            url = req.full_url
            self.asked.append(url.rsplit("/", 1)[-1])
            if url.endswith("-latest.osm.pbf") and latest_loops:
                raise HTTPError(url, 301, "redirect error that would lead to an infinite loop", None, None)
            if not dated_ok:
                raise HTTPError(url, 404, "Not Found", None, None)
            return Resp(b"pbf")
        return fake

    def _stored(self, stamp):
        with open(os.path.join(self.raw, "sudeste-latest.osm.pbf"), "wb") as f:
            f.write(b"stored!")
        with open(os.path.join(self.raw, "sudeste.last-modified"), "w") as f:
            f.write(stamp)

    def test_download_falls_back_to_the_newest_dated_file_and_warns(self):
        from datakit import failures
        f0 = len(failures.recorded())
        with self.mock.patch.object(self.osm, "urlopen", self._urlopen()), \
                self.mock.patch.object(self.osm, "get_text", return_value=self.LISTING) as listing:
            ex = self.osm.ensure_extract("sudeste", self.raw)
        listing.assert_called_once_with(self.BASE + "/sudeste/")
        self.assertEqual(self.asked, ["sudeste-latest.osm.pbf"] * _http.ATTEMPTS + ["sudeste-260930.osm.pbf"])
        self.assertEqual((ex.bytes, ex.file_date), (3, self.STAMP))
        self.assertTrue(ex.path.endswith("sudeste-latest.osm.pbf"))       # o nome guardado não muda
        self.assertEqual(len(failures.recorded()), f0)                    # aviso, não falha
        # (os avisos não se repetem na lista: outro teste pode já ter registrado este)
        self.assertIn("OSM sudeste: -latest falhou (HTTPError); usado sudeste-260930.osm.pbf", failures.warnings())

    def test_version_check_falls_back_and_the_download_goes_straight_to_the_dated_file(self):
        self._stored("Tue, 29 Sep 2026 21:10:02 GMT")
        heads = []

        def head(url):
            heads.append(url.rsplit("/", 1)[-1])
            if url.endswith("-latest.osm.pbf"):
                raise requests.TooManyRedirects("Exceeded 30 redirects.")
            return self.STAMP
        with self.mock.patch.object(self.osm, "_remote_last_modified", head), \
                self.mock.patch.object(self.osm, "urlopen", self._urlopen()), \
                self.mock.patch.object(self.osm, "get_text", return_value=self.LISTING):
            ex = self.osm.ensure_extract("sudeste", self.raw)
        self.assertEqual(heads[-1], "sudeste-260930.osm.pbf")
        self.assertEqual(self.asked, ["sudeste-260930.osm.pbf"])         # sem insistir no -latest
        self.assertEqual((ex.bytes, ex.file_date), (3, self.STAMP))

    def test_stored_extract_is_kept_when_the_dated_file_is_not_newer(self):
        self._stored(self.STAMP)

        def head(url):
            if url.endswith("-latest.osm.pbf"):
                raise requests.TooManyRedirects("Exceeded 30 redirects.")
            return self.STAMP
        with self.mock.patch.object(self.osm, "_remote_last_modified", head), \
                self.mock.patch.object(self.osm, "urlopen", self._urlopen()), \
                self.mock.patch.object(self.osm, "get_text", return_value=self.LISTING):
            ex = self.osm.ensure_extract("sudeste", self.raw)
        self.assertEqual((self.asked, ex.bytes), ([], 7))   # nada baixado

    def test_listing_down_raises_the_error_of_the_latest_link(self):
        from urllib.error import HTTPError
        with self.mock.patch.object(self.osm, "urlopen", self._urlopen()), \
                self.mock.patch.object(self.osm, "get_text", side_effect=requests.ConnectionError("fora do ar")):
            with self.assertRaises(HTTPError) as raised:
                self.osm.ensure_extract("sudeste", self.raw)
        self.assertEqual(raised.exception.code, 301)

    def test_dated_file_down_too_raises_its_error(self):
        from urllib.error import HTTPError
        with self.mock.patch.object(self.osm, "urlopen", self._urlopen(dated_ok=False)), \
                self.mock.patch.object(self.osm, "get_text", return_value=self.LISTING):
            with self.assertRaises(HTTPError) as raised:
                self.osm.ensure_extract("sudeste", self.raw)
        self.assertEqual(raised.exception.code, 404)
        self.assertFalse(os.path.exists(os.path.join(self.raw, "sudeste-latest.osm.pbf")))

    def test_version_check_with_latest_and_dated_down_keeps_the_stored_file_as_a_warning(self):
        from datakit import failures
        self._stored(self.STAMP)
        f0, w0 = len(failures.recorded()), len(failures.warnings())
        with self.mock.patch.object(self.osm, "_remote_last_modified",
                                    side_effect=requests.TooManyRedirects("Exceeded 30 redirects.")), \
                self.mock.patch.object(self.osm, "get_text", return_value=self.LISTING):
            ex = self.osm.ensure_extract("sudeste", self.raw)
        self.assertEqual(ex.bytes, 7)
        self.assertEqual(len(failures.recorded()), f0)
        self.assertEqual(len(failures.warnings()), w0 + 1)

    def test_new_version_that_fails_to_download_keeps_the_stored_file_as_a_warning(self):
        from datakit import failures
        self._stored("Mon, 01 Jan 2001 00:00:00 GMT")   # guardado mais velho que o publicado: tenta baixar
        f0, w0 = len(failures.recorded()), len(failures.warnings())
        with self.mock.patch.object(self.osm, "_remote_last_modified", return_value=self.STAMP), \
                self.mock.patch.object(self.osm, "_download", side_effect=OSError("conexão caiu")), \
                self.mock.patch.object(self.osm, "get_text", side_effect=OSError("listagem fora")):
            ex = self.osm.ensure_extract("sudeste", self.raw)
        self.assertEqual(ex.bytes, 7)
        self.assertEqual(ex.file_date, "Mon, 01 Jan 2001 00:00:00 GMT")
        self.assertEqual(len(failures.recorded()), f0)
        self.assertEqual(len(failures.warnings()), w0 + 1)

    def test_listing_that_fails_for_a_while_is_waited_for(self):
        # 01/10/2026: a listagem respondeu com erro por até 45 s; as esperas comuns (5 s, 10 s) não bastaram
        resp = requests.Response()
        resp.status_code = 502
        down = requests.HTTPError("502 Server Error: Bad Gateway", response=resp)
        with self.mock.patch.object(self.osm, "urlopen", self._urlopen()), \
                self.mock.patch.object(self.osm, "get_text", side_effect=[down, down, self.LISTING]) as listing:
            ex = self.osm.ensure_extract("sudeste", self.raw)
        self.assertEqual((listing.call_count, ex.bytes), (3, 3))
        self.assertEqual(self.waits[-2:], [self.osm.FALLBACK_WAIT_S, 2 * self.osm.FALLBACK_WAIT_S])

    def test_listing_is_read_once_per_region(self):
        with self.mock.patch.object(self.osm, "urlopen", self._urlopen()), \
                self.mock.patch.object(self.osm, "get_text", return_value=self.LISTING) as listing:
            self.osm.ensure_extract("sudeste", self.raw)
            self.osm.ensure_extract("sul", self.raw)
        self.assertEqual(listing.call_count, 2)
        self.assertEqual(self.asked[-1], "sul-261001.osm.pbf")

    def test_dated_files_of_the_region_only_newest_first(self):
        with self.mock.patch.object(self.osm, "get_text", return_value=self.LISTING):
            self.assertEqual(self.osm._dated_urls("sudeste"),
                             [self.BASE + "/sudeste/sudeste-260930.osm.pbf", self.BASE + "/sudeste/sudeste-260929.osm.pbf"])
            self.assertEqual(self.osm._dated_urls("sul"), [self.BASE + "/sul/sul-261001.osm.pbf"])
            with self.assertRaises(RuntimeError):
                self.osm._dated_urls("norte")


class StaleRecord(unittest.TestCase):
    """Fonte que caiu numa cópia antiga: além do aviso, vai para o campo `stale` (fonte, data da cópia, motivo),
    que o notify do workflow lê (scripts/routine.py stale)."""

    def test_warn_with_a_copy_date_is_recorded_once_per_source(self):
        from datakit import failures
        failures.warn("Teste fonte-a", "download falhou; usada a cópia de 2026-11-19", copy_date="2026-11-19",
                      reason="download falhou (ConnectTimeout)")
        failures.warn("Teste fonte-a", "outro", copy_date="2026-11-18", reason="de novo")
        failures.warn("Teste fonte-b", "aviso sem cópia antiga")
        mine = [s for s in failures.stale() if s["source"] in ("Teste fonte-a", "Teste fonte-b")]
        self.assertEqual(mine, [{"source": "Teste fonte-a", "copy_date": "2026-11-18", "reason": "de novo"}])
        self.assertIn("Teste fonte-b: aviso sem cópia antiga", failures.warnings())

    def test_the_date_is_cut_to_the_day(self):
        from datakit import failures
        failures.warn("Teste fonte-c", "x", copy_date="2026-11-19T04:00:00Z")
        self.assertIn({"source": "Teste fonte-c", "copy_date": "2026-11-19", "reason": ""}, failures.stale())

    def test_source_cache_records_the_copy_it_used(self):
        import tempfile
        from datakit import failures, source_cache
        raw = tempfile.mkdtemp()
        source_cache.load("Teste cache", raw, lambda: [1, 2], [])          # leitura boa: grava a cópia
        source_cache.load("Teste cache", raw, lambda: (_ for _ in ()).throw(requests.ConnectTimeout("x")), [])
        mine = [s for s in failures.stale() if s["source"] == "Teste cache"]
        self.assertEqual(len(mine), 1)
        self.assertRegex(mine[0]["copy_date"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("ConnectTimeout", mine[0]["reason"])

    def test_the_build_catalog_gets_the_field_and_the_published_one_does_not(self):
        import json
        import tempfile
        from datakit import build, failures
        failures.warn("Teste fonte-d", "usada a cópia", copy_date="2026-11-01", reason="fora do ar")
        dist = tempfile.mkdtemp()
        with open(os.path.join(dist, "catalogo.json"), "w", encoding="utf-8") as f:
            json.dump({"ufs": {}}, f)
        build._record_failures(dist)
        with open(os.path.join(dist, "catalogo.json"), encoding="utf-8") as f:
            cat = json.load(f)
        self.assertIn({"source": "Teste fonte-d", "copy_date": "2026-11-01", "reason": "fora do ar"}, cat["stale"])
        self.assertNotIn("stale", pub.rewrite_catalog(cat))

    def test_osm_records_the_stored_file_date_from_its_last_modified(self):
        from unittest import mock
        import tempfile
        from datakit import failures
        from datakit.sources import osm_pbf
        self.assertEqual(osm_pbf._stamp_day("Fri, 20 Nov 2026 02:10:00 GMT"), "2026-11-20")
        self.assertIsNone(osm_pbf._stamp_day("sem data"))
        raw = tempfile.mkdtemp()
        with open(os.path.join(raw, "norte-latest.osm.pbf"), "wb") as f:
            f.write(b"guardado")
        with open(os.path.join(raw, "norte.last-modified"), "w") as f:
            f.write("Fri, 20 Nov 2026 02:10:00 GMT")
        with mock.patch.object(osm_pbf, "_remote_last_modified", side_effect=requests.ConnectionError("fora")), \
                mock.patch.object(osm_pbf, "get_text", side_effect=requests.ConnectionError("fora")), \
                mock.patch.object(_http.time, "sleep"):      # as esperas da listagem são de minutos
            osm_pbf.ensure_extract("norte", raw)
        mine = [s for s in failures.stale() if s["source"] == "OSM norte"]
        self.assertEqual([m["copy_date"] for m in mine], ["2026-11-20"])
        self.assertIn("conferir a versão falhou", mine[0]["reason"])


class PublishedNames(unittest.TestCase):
    """Todo arquivo de dado do pacote vai para o repositório ou para o zip da release (só um dos
    dois): o catálogo aponta para ele."""

    def test_every_pack_data_file_is_published_or_release_only(self):
        from datakit import build_brazil, build_pack
        names = [v for k, v in vars(build_pack).items()
                 if k.endswith("_FILE") and isinstance(v, str) and v.endswith(".csv")]
        self.assertGreaterEqual(len(names), 8)
        for name in names:
            with self.subTest(name=name):
                committed = bool(pub._PUBLISHED_NAME.match(name))
                self.assertNotEqual(committed, bool(pub._RELEASE_ONLY_NAME.match(name)), name)
                self.assertEqual(committed, bool(build_brazil.PUBLISHED_NAME.match(name)), name)
        self.assertEqual(pub._PUBLISHED_NAME.pattern, build_brazil.PUBLISHED_NAME.pattern)

    def test_lines_stay_out_of_the_commit(self):
        self.assertIsNone(pub._PUBLISHED_NAME.match("limites_trechos.csv"))
        self.assertTrue(pub._PUBLISHED_NAME.match("ufs.geojson"))

    def test_published_catalog_points_release_only_files_to_the_zip(self):
        entry = {"file": "estados/SP/limites_trechos.csv", "bytes": 10, "sha256": "ab", "count": 3}
        cat = {"failures": [], "warnings": ["x"],
               "ufs": {"SP": {"limit_lines": dict(entry), "limits": {"file": "estados/SP/limites.csv"}}}}
        out = pub.rewrite_catalog(cat)
        self.assertEqual(out["ufs"]["SP"]["limit_lines"],
                         {"bytes": 10, "sha256": "ab", "count": 3,
                          "release_asset": "pardal-SP.zip", "asset_path": "SP/limites_trechos.csv"})
        self.assertEqual(out["ufs"]["SP"]["limits"], {"file": "estados/SP/limites.csv"})
        self.assertNotIn("failures", out)
        self.assertEqual(cat["ufs"]["SP"]["limit_lines"], entry)   # o do build fica como estava


class CompressOversized(unittest.TestCase):
    """Arquivo publicado acima do teto sai compactado e o catálogo aponta para o .gz."""

    def test_big_file_becomes_gz_and_the_catalog_follows(self):
        import gzip
        import json
        import shutil
        import tempfile
        from datakit import build_brazil
        dist = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(dist, "estados", "SP"))
            big = "lat,lng\n" + "-23.5,-46.6\n" * 2000
            with open(os.path.join(dist, "estados", "SP", "limites.csv"), "w") as f:
                f.write(big)
            with open(os.path.join(dist, "estados", "SP", "radares.csv"), "w") as f:
                f.write("lat,lng\n-23.5,-46.6\n")
            with open(os.path.join(dist, "estados", "SP", "radares.csv.gz"), "wb") as f:   # sobra de um build antigo
                f.write(b"velho")
            cat = {"ufs": {"SP": {"limits": {"file": "estados/SP/limites.csv", "bytes": len(big), "count": 2000},
                                  "cameras": {"file": "estados/SP/radares.csv", "count": 1}}}}
            with open(os.path.join(dist, "catalogo.json"), "w") as f:
                json.dump(cat, f)
            done = build_brazil.compress_oversized(dist, limit=1000)
            self.assertEqual([d[0] for d in done], ["estados/SP/limites.csv"])
            self.assertFalse(os.path.exists(os.path.join(dist, "estados", "SP", "limites.csv")))
            self.assertFalse(os.path.exists(os.path.join(dist, "estados", "SP", "radares.csv.gz")))
            with gzip.open(os.path.join(dist, "estados", "SP", "limites.csv.gz"), "rt") as f:
                self.assertEqual(f.read(), big)
            with open(os.path.join(dist, "catalogo.json")) as f:
                lim = json.load(f)["ufs"]["SP"]["limits"]
            self.assertEqual(lim["file"], "estados/SP/limites.csv.gz")
            self.assertEqual((lim["count"], lim["uncompressed_bytes"]), (2000, len(big)))
            self.assertEqual(lim["sha256"], pub._sha(os.path.join(dist, "estados", "SP", "limites.csv.gz")))
            self.assertEqual(build_brazil.oversized(dist, limit=1000), [])
            self.assertIn("estados/SP/limites.csv.gz", pub.published_files(dist))
        finally:
            shutil.rmtree(dist, ignore_errors=True)

    def test_any_published_extension_may_be_gzipped(self):
        for name in ("limites.csv.gz", "radares.geojson.gz", "radares.kml.gz", "lombadas.csv.gz"):
            self.assertTrue(pub._PUBLISHED_NAME.match(name), name)
        self.assertIsNone(pub._PUBLISHED_NAME.match("limites.gz"))


class CommitDataOnly(unittest.TestCase):
    """publish.py --commit só leva brasil/, estados/ e catalogo.json — nunca o que mais estiver
    pendente no repositório (código do gerador não revisado, arquivos soltos)."""

    def _git(self, repo, *a):
        return subprocess.run(["git", "-C", repo, *a], check=True, capture_output=True, text=True).stdout

    def test_stray_files_stay_out_of_the_data_commit(self):
        import json
        import shutil
        import tempfile
        repo, dist = tempfile.mkdtemp(), tempfile.mkdtemp()
        try:
            self._git(repo, "init", "-q")
            self._git(repo, "config", "user.email", "teste@example.invalid")
            self._git(repo, "config", "user.name", "teste")
            with open(os.path.join(repo, "LEIAME.md"), "w", encoding="utf-8") as f:
                f.write("x")
            with open(os.path.join(repo, "catalog.json"), "w", encoding="utf-8") as f:   # nome do schema 1
                f.write('{"schema": 1, "ufs": {}}')
            self._git(repo, "add", "-A")
            self._git(repo, "commit", "-q", "-m", "inicial")
            # pendências que NÃO podem entrar no commit de dados
            os.makedirs(os.path.join(repo, "gerador"))
            with open(os.path.join(repo, "gerador", "codigo_novo.py"), "w", encoding="utf-8") as f:
                f.write("print(1)\n")
            with open(os.path.join(repo, "solto.txt"), "w", encoding="utf-8") as f:
                f.write("pessoal\n")
            with open(os.path.join(repo, "LEIAME.md"), "w", encoding="utf-8") as f:
                f.write("editado\n")
            # um build mínimo em dist
            os.makedirs(os.path.join(dist, "estados", "GO"))
            with open(os.path.join(dist, "estados", "GO", "radares.csv"), "w", encoding="utf-8") as f:
                f.write("lat,lng\n-16,-49\n")
            with open(os.path.join(dist, "catalogo.json"), "w", encoding="utf-8") as f:
                json.dump({"built_at": "2026-09-30T00:00:00Z", "ufs": {"GO": {"counts": {"cameras": 1}}}}, f)
            self.assertEqual(pub.main(["--repo", repo, "--dist", dist, "--commit"]), 0)
            committed = set(self._git(repo, "show", "--name-only", "--pretty=format:", "HEAD").split())
            self.assertEqual(committed, {"catalogo.json", "catalog.json", "estados/GO/radares.csv"})
            self.assertFalse(os.path.exists(os.path.join(repo, "catalog.json")))   # o nome antigo sai
            self.assertEqual(self._git(repo, "ls-files", "catalog.json"), "")
            pending = self._git(repo, "status", "--porcelain")
            self.assertIn("solto.txt", pending)
            self.assertIn("gerador/", pending)
            self.assertIn("LEIAME.md", pending)
        finally:
            shutil.rmtree(repo, ignore_errors=True)
            shutil.rmtree(dist, ignore_errors=True)

    def test_new_build_date_alone_makes_no_commit(self):
        # geração diária: dia sem dado novo não vira commit (nem release) só pela data do catálogo
        import json
        import shutil
        import tempfile
        repo, dist = tempfile.mkdtemp(), tempfile.mkdtemp()
        try:
            self._git(repo, "init", "-q")
            self._git(repo, "config", "user.email", "teste@example.invalid")
            self._git(repo, "config", "user.name", "teste")
            os.makedirs(os.path.join(dist, "estados", "GO"))
            with open(os.path.join(dist, "estados", "GO", "radares.csv"), "w", encoding="utf-8") as f:
                f.write("lat,lng\n-16,-49\n")
            cat = {"built_at": "2026-11-07T06:30:00Z", "ufs": {"GO": {"counts": {"cameras": 1}}}}
            with open(os.path.join(dist, "catalogo.json"), "w", encoding="utf-8") as f:
                json.dump(cat, f)
            self.assertEqual(pub.main(["--repo", repo, "--dist", dist, "--commit"]), 0)
            head = self._git(repo, "rev-parse", "HEAD")
            with open(os.path.join(dist, "catalogo.json"), "w", encoding="utf-8") as f:
                json.dump({**cat, "built_at": "2026-11-08T06:30:00Z"}, f)
            self.assertEqual(pub.main(["--repo", repo, "--dist", dist, "--commit"]), 0)
            self.assertEqual(self._git(repo, "rev-parse", "HEAD"), head)
            self.assertEqual(self._git(repo, "status", "--porcelain"), "")
        finally:
            shutil.rmtree(repo, ignore_errors=True)
            shutil.rmtree(dist, ignore_errors=True)


class BuildInProgress(unittest.TestCase):
    """Enquanto o build roda (ou se ele caiu no meio), data/dist tem pacotes de dois builds
    misturados: o publish.py não monta nada."""

    def _dist(self, tmp):
        import json
        dist = os.path.join(tmp, "dist")
        os.makedirs(dist)
        with open(os.path.join(dist, "catalogo.json"), "w", encoding="utf-8") as f:
            json.dump({"ufs": {}}, f)
        return dist

    def test_publish_refuses_while_the_marker_exists(self):
        import tempfile
        from datakit import build
        with tempfile.TemporaryDirectory() as tmp:
            dist, repo = self._dist(tmp), os.path.join(tmp, "repo")
            os.makedirs(repo)
            with open(os.path.join(dist, build.IN_PROGRESS_MARKER), "w", encoding="utf-8") as f:
                f.write("2026-09-30T00:00:00Z\n")
            with self.assertRaises(SystemExit) as cm:
                pub.main(["--repo", repo, "--dist", dist, "--accept-failures", "--accept-drop"])
            self.assertIn("andamento", str(cm.exception.code))
            self.assertEqual(os.listdir(repo), [])

    def _run_build(self, tmp, catalog_fails=False):
        import json
        from unittest import mock
        from datakit import build
        dist = os.path.join(tmp, "dist")
        seen = []

        def fake_one(uf, ctx, packs_dir, split):
            seen.append(os.path.exists(os.path.join(dist, build.IN_PROGRESS_MARKER)))

        def fake_catalog(packs, d):
            if catalog_fails:
                raise RuntimeError("disco cheio")
            with open(os.path.join(d, "catalogo.json"), "w", encoding="utf-8") as f:
                json.dump({"ufs": {}}, f)
            return {"ufs": {}}

        with mock.patch.object(build, "build_one", fake_one), \
                mock.patch.object(build, "build_catalog", fake_catalog):
            try:
                build.main(["--uf", "GO", "--no-polygon", "--dist", dist, "--packs", os.path.join(tmp, "p")])
            except RuntimeError:
                pass
        return seen, os.path.exists(os.path.join(dist, build.IN_PROGRESS_MARKER))

    def test_build_marks_while_running_and_clears_at_the_end(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self._run_build(tmp), ([True], False))

    def test_marker_stays_when_the_build_dies(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(self._run_build(tmp, catalog_fails=True), ([True], True))


class HttpSession(unittest.TestCase):
    """Uma sessão HTTP para o build inteiro: as requisições ao mesmo servidor (27 UFs do Inmetro,
    páginas do ArcGIS) reusam a conexão. Mesmos cabeçalhos e tempos de antes."""

    def test_one_shared_session(self):
        self.assertIs(_http.session(), _http.session())
        self.assertIsInstance(_http.session(), requests.Session)

    def test_get_goes_through_the_session_with_the_same_arguments(self):
        from unittest import mock

        class Resp:
            content, text = b"x", "x"

            def raise_for_status(self):
                pass

            def json(self):
                return {"ok": 1}

        with mock.patch.object(_http.session(), "get", return_value=Resp()) as get:
            self.assertEqual(_http.get_json("https://x.gov.br/a", params={"q": 1}), {"ok": 1})
            self.assertEqual(_http.get_bytes("https://x.gov.br/b", headers={"A": "b"}, timeout=5), b"x")
        self.assertEqual(get.call_args_list[0], mock.call(
            "https://x.gov.br/a", headers=_http.UA, timeout=(_http.CONNECT_TIMEOUT, _http.HTTP_TIMEOUT),
            params={"q": 1}))
        self.assertEqual(get.call_args_list[1], mock.call(
            "https://x.gov.br/b", headers={"A": "b"}, timeout=(_http.CONNECT_TIMEOUT, 5), params=None))


class ForkSchedule(unittest.TestCase):
    """Um fork com o Actions ligado não pode gerar e publicar sozinho todo dia: o agendamento só vale
    no repositório do projeto (à mão, gera onde for disparado). Sem a trava, o fork lia a data dos
    dados do repositório original e geraria sem o segredo do túnel."""

    def test_the_schedule_only_runs_in_the_project_repository(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "workflows", "gerar-dados.yml")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        job = text.split("\n  interval:\n", 1)[1].split("\n  generate:\n", 1)[0]
        guard = [ln.strip() for ln in job.splitlines() if ln.startswith("    if:")]
        # o repositório passou a murkiriel/pardal (minúsculo); a expressão do GitHub ignora maiúsculas
        self.assertEqual(guard, ["if: github.event_name != 'schedule' || github.repository == 'murkiriel/pardal'"])


class DailyIntervalCountsOnlyScheduledGenerations(unittest.TestCase):
    """O segundo horário do dia só pula se uma execução AGENDADA de hoje já gerou de fato. Em 2026-11-11 um
    teste à mão (sem publicar) terminou bem, a agendada da tarde contou esse teste como "já gerou hoje" e o
    dia ficou sem dados publicados."""

    def _interval_job(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "workflows", "gerar-dados.yml")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        return text.split("\n  interval:\n", 1)[1].split("\n  generate:\n", 1)[0]

    def test_only_scheduled_runs_are_listed(self):
        job = self._interval_job()
        listing = [ln for ln in job.splitlines() if "gh run list" in ln]
        self.assertEqual(len(listing), 1, listing)
        self.assertIn("--event schedule", listing[0])
        self.assertIn("--status success", listing[0])

    def test_a_run_counts_only_if_its_generate_job_succeeded(self):
        job = self._interval_job()
        self.assertIn('select(.name == "generate") | .conclusion', job)
        self.assertIn('if [ "$gen" = "success" ]; then n=$((n + 1)); fi', job)


    def test_a_draft_is_not_the_release_of_the_day_and_a_manual_publication_stops_at_the_start(self):
        """O rascunho de uma criação interrompida faria a segunda geração do dia pular. E publicar à mão num dia que já teve
        release só podia falhar, depois de horas de build e com o commit já no repositório."""
        job = self._interval_job()
        self.assertIn('out=$(gh release view "dados-$today" --repo "$GITHUB_REPOSITORY" --json isDraft --jq .isDraft', job)
        self.assertEqual(job.count("gh release view"), 1)
        by_hand = job.split('if [ "$EVENT" != "schedule" ]; then', 1)[1].split("\n          fi\n", 1)[0]
        self.assertRegex(by_hand, r'if \[ "\$PUBLISH" = "true" \] && \[ "\$out" = "false" \]; then\n.*::error::.*exit 1\n')


class LeastPrivilege(unittest.TestCase):
    """O que escreve no repositório fica só no job que publica, e o token dele fora do disco durante o build."""

    def _workflow(self, name):
        with open(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "workflows", name), encoding="utf-8") as f:
            return f.read()

    def test_only_the_generation_job_writes_to_the_repository(self):
        text = self._workflow("gerar-dados.yml")
        before, jobs = text.split("\njobs:\n", 1)
        self.assertNotIn("write", before.split("\npermissions:\n", 1)[1].split("\n\n", 1)[0])
        interval, rest = jobs.split("\n  generate:\n", 1)
        generate, notify = rest.split("\n  notify:\n", 1)
        self.assertEqual([part.count("contents: write") for part in (interval, generate, notify)], [0, 1, 0])
        for name in ("testes.yml", "vigia.yml"):
            self.assertNotIn("contents: write", self._workflow(name))

    def test_the_seal_of_origin_comes_after_publishing_and_never_fails_the_job(self):
        text = self._workflow("gerar-dados.yml")
        interval, rest = text.split("\njobs:\n", 1)[1].split("\n  generate:\n", 1)
        generate, notify = rest.split("\n  notify:\n", 1)
        for permission in ("id-token: write", "attestations: write"):
            self.assertEqual([part.count(permission) for part in (interval, generate, notify)], [0, 1, 0])
        steps = generate.split("\n    steps:\n", 1)[1].split("\n      - ")
        names = [s.strip().splitlines()[0] for s in steps]
        seal = names.index("name: Selo de origem dos anexos")
        self.assertGreater(seal, names.index("name: Confere e monta (publica e cria a release se for o caso)"))
        self.assertIn("continue-on-error: true", steps[seal])
        self.assertIn("subject-checksums: pardal/gerador/data/release/SHA256SUMS.txt", steps[seal])
        self.assertIn("env.PUBLISH == 'true'", steps[seal])

    def test_no_checkout_leaves_the_token_on_the_disk(self):
        """O actions/checkout grava o token no .git/config, onde o código do job o lê; o dos testes é o de um pull request."""
        for name in ("gerar-dados.yml", "testes.yml", "vigia.yml"):
            steps = [s for s in self._workflow(name).split("\n      - ") if "actions/checkout@" in s]
            self.assertTrue(steps, name)
            for step in steps:
                self.assertIn("persist-credentials: false", step, name)

    def test_the_build_does_not_see_the_token(self):
        generate = self._workflow("gerar-dados.yml").split("\n  generate:\n", 1)[1].split("\n  notify:\n", 1)[0]
        steps = generate.split("\n    steps:\n", 1)[1].split("\n      - ")
        checkout = [s for s in steps if "actions/checkout@" in s]
        self.assertEqual(len(checkout), 1)
        self.assertIn("persist-credentials: false", checkout[0])
        with_token = [s.strip().splitlines()[0] for s in steps if "github.token" in s or "GITHUB_TOKEN" in s]
        self.assertEqual(with_token, ["name: Confere e monta (publica e cria a release se for o caso)"])
        publish = next(s for s in steps if "github.token" in s)
        self.assertLess(publish.index("gh auth setup-git"), publish.index(" --push"))


class TunnelStepNeverFailsTheJob(unittest.TestCase):
    """O passo do túnel roda com bash -e: qualquer comando que falhe fora de um `|| down` derruba a geração
    inteira, quando a intenção é seguir sem o túnel (as fontes de TUNNEL_HOSTS caem nas cópias guardadas).
    Em 2026-11-11 o `apt-get install wireguard-tools` falhou com o índice do apt velho e derrubou o job."""

    def _tunnel_step(self):
        path = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "workflows", "gerar-dados.yml")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        return text.split("- name: Túnel para", 1)[1].split("\n      - name: ", 1)[0]

    def test_apt_runs_inside_a_retry_loop_after_an_update(self):
        step = self._tunnel_step()
        apt = [ln.strip() for ln in step.splitlines() if "apt-get" in ln and not ln.strip().startswith("#")]
        self.assertEqual(len(apt), 1, apt)
        self.assertRegex(apt[0], r"apt-get update .*&& sudo apt-get install .*wireguard-tools.*&& break$")
        self.assertIn('command -v wg-quick >/dev/null || down "', step)

    def test_the_tunnel_script_falls_back_to_down(self):
        step = self._tunnel_step()
        lines = [i for i, ln in enumerate(step.splitlines()) if "scripts/tunnel.py up" in ln]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("|| down", " ".join(step.splitlines()[lines[0]:lines[0] + 2]))

    def test_the_configuration_goes_only_to_the_script(self):
        """O segredo só passa pelo ambiente: nenhum comando do passo o escreve (o log do Actions é público)."""
        commands = [ln for ln in self._tunnel_step().splitlines() if "$WG_CONF" in ln]
        self.assertEqual([ln.strip() for ln in commands],
                         ['if [ -z "$WG_CONF" ]; then down "segredo MULLVAD_WG_CONF não configurado"; fi'])

    def test_every_source_behind_the_tunnel_is_checked_on_its_own_page(self):
        """Um site com verificação própria (scripts/tunnel.py, CHECKS) que saia de TUNNEL_HOSTS não é mais conferido."""
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
        import tunnel
        path = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "workflows", "gerar-dados.yml")
        with open(path, encoding="utf-8") as f:
            hosts = f.read().split("TUNNEL_HOSTS: >-", 1)[1].split("PYTHONUNBUFFERED", 1)[0].split()
        self.assertLessEqual(set(tunnel.CHECKS), set(hosts))
        self.assertLessEqual(set(tunnel.SPARE_HOSTS), set(hosts))
        from datakit.sources import inmetro
        self.assertIn(inmetro.RESERVE_URL.split("/")[2], hosts)       # a reserva do Inmetro também sai pelo Brasil
        self.assertIn(tunnel.EXIT_HOST, hosts)


class PinnedBuild(unittest.TestCase):
    """Só a geração corrente precisa ser reproduzível, mas ela tem de ser. Duas regras: toda action
    dos workflows fixada por SHA de commit (a tag fica no comentário: uma tag pode ser movida, o SHA não), e
    toda instalação do pip com --require-hashes, de um requirements*.txt gerado do .in, com cada pacote
    (inclusive os transitivos) em versão exata e com hash."""

    ROOT = os.path.join(os.path.dirname(__file__), "..", "..", "..")
    GERADOR = os.path.join(ROOT, "gerador")

    def _workflows(self):
        folder = os.path.join(self.ROOT, ".github", "workflows")
        names = sorted(n for n in os.listdir(folder) if n.endswith((".yml", ".yaml")))
        self.assertIn("gerar-dados.yml", names)
        for n in names:
            with open(os.path.join(folder, n), encoding="utf-8") as f:
                yield n, f.read()

    def _requirements(self, name):
        """{pacote: (versão, nº de hashes)} de um requirements*.txt gerado pelo uv pip compile."""
        with open(os.path.join(self.GERADOR, name), encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("# This file was autogenerated by uv via the following command:\n"
                                        "#    uv pip compile "), name)
        self.assertIn("--generate-hashes", text.splitlines()[1], name)
        out = {}
        for block in re.split(r"\n(?=[^\s#])", text):
            if not block.strip() or block.startswith("#"):
                continue
            m = re.match(r"([A-Za-z0-9._-]+)==([^\s;\\]+)", block)
            self.assertIsNotNone(m, f"{name}: dependência sem versão exata: {block.splitlines()[0]}")
            out[m.group(1).lower()] = (m.group(2), len(re.findall(r"--hash=sha256:[0-9a-f]{64}\b", block)))
        return out

    def test_every_action_is_pinned_by_commit_sha(self):
        pinned = 0
        for name, text in self._workflows():
            for ln in text.splitlines():
                if re.match(r"\s*(-\s+)?uses:", ln):
                    self.assertRegex(ln.strip(), r"^(- )?uses: [\w.-]+/[\w./-]+@[0-9a-f]{40}  # v\d+(\.\d+)*$",
                                     f"{name}: action sem SHA de 40 caracteres e tag no comentário")
                    pinned += 1
        self.assertGreater(pinned, 0)

    def test_every_pip_install_requires_hashes(self):
        files = set()
        for name, text in self._workflows():
            for ln in text.splitlines():
                if "pip install" in ln and not ln.strip().startswith("#"):
                    self.assertIn("--require-hashes", ln, name)
                    m = re.search(r"-r (\S*requirements[\w-]*\.txt)\b", ln)
                    self.assertIsNotNone(m, f"{name}: pip install sem -r requirements*.txt: {ln.strip()}")
                    files.add(os.path.basename(m.group(1)))
        self.assertEqual(files, {"requirements.txt", "requirements-dev.txt"})

    def test_lockfiles_pin_everything_with_hashes_and_follow_the_in_files(self):
        locks = {n: self._requirements(n) for n in ("requirements.txt", "requirements-dev.txt")}
        for name, pkgs in locks.items():
            self.assertTrue(pkgs, name)
            for pkg, (_, hashes) in pkgs.items():
                self.assertGreater(hashes, 0, f"{name}: {pkg} sem hash")
        # as diretas do .in, na versão escrita lá; o dev usa as mesmas versões do gerador
        for src, lock in (("requirements.in", "requirements.txt"), ("requirements-dev.in", "requirements-dev.txt")):
            with open(os.path.join(self.GERADOR, src), encoding="utf-8") as f:
                for ln in f:
                    m = re.match(r"([A-Za-z0-9._-]+)==(\S+)", ln)
                    if m:
                        self.assertEqual(locks[lock].get(m.group(1).lower(), (None,))[0], m.group(2), f"{lock}: {ln.strip()}")
        for pkg, (version, _) in locks["requirements.txt"].items():
            self.assertEqual(locks["requirements-dev.txt"].get(pkg, (None,))[0], version, pkg)
