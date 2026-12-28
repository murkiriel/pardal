"""Cópia da última leitura boa de cada fonte (datakit/source_cache.py) e a reserva do SNV."""
import json
import os
import shutil
import tempfile
import unittest
import zipfile
from dataclasses import replace
from unittest import mock

from datakit import failures, source_cache
from datakit.common.model import Camera, CameraKind
from datakit.context import BuildContext, SourceData


PAGE = b"<html><body>Servi\xc3\xa7o indispon\xc3\xadvel</body></html>"   # o que um portal responde, com status 200, quando cai


def _cam(lat=-15.8, lng=-47.9):
    return Camera(lat, lng, CameraKind.FIXED, 60, "TESTE", True)


def _zip(path):
    """Um zip inteiro em `path`; devolve os bytes dele."""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("dado.csv", "1")
    with open(path, "rb") as f:
        return f.read()


class _Isolated(unittest.TestCase):
    def setUp(self):
        self.raw = tempfile.mkdtemp()
        self._f, self._w = list(failures._FAILURES), list(failures._WARNINGS)
        self._d = dict(source_cache._DATES)

    def tearDown(self):
        failures._FAILURES[:], failures._WARNINGS[:] = self._f, self._w
        source_cache._DATES.clear()
        source_cache._DATES.update(self._d)
        shutil.rmtree(self.raw, ignore_errors=True)

    def new_failures(self):
        return failures._FAILURES[len(self._f):]

    def new_warnings(self):
        return failures._WARNINGS[len(self._w):]


class SourceCacheTest(_Isolated):
    def test_good_read_is_saved_and_returned(self):
        data = SourceData(cameras=[_cam()])
        self.assertIs(source_cache.load("FONTE", self.raw, lambda: data, SourceData()), data)
        self.assertTrue(os.path.exists(source_cache.path_for(self.raw, "FONTE")))
        self.assertEqual((self.new_failures(), self.new_warnings()), ([], []))

    def test_failure_without_copy_is_recorded_and_returns_default(self):
        def down():
            raise ConnectionError("fora do ar")
        default = SourceData()
        self.assertIs(source_cache.load("FONTE", self.raw, down, default), default)
        self.assertEqual(len(self.new_failures()), 1)
        self.assertTrue(self.new_failures()[0].startswith("FONTE: ConnectionError"))
        self.assertEqual(self.new_warnings(), [])

    def test_failure_with_copy_uses_it_and_only_warns(self):
        source_cache.load("FONTE", self.raw, lambda: SourceData(cameras=[_cam()]), SourceData())

        def down():
            raise TimeoutError("lento")
        got = source_cache.load("FONTE", self.raw, down, SourceData())
        self.assertEqual(len(got.cameras), 1)
        self.assertEqual(self.new_failures(), [])
        self.assertEqual(len(self.new_warnings()), 1)
        self.assertIn("usada a cópia de", self.new_warnings()[0])

    def test_inner_base_failure_with_copy_uses_the_whole_copy(self):
        source_cache.load("capitais", self.raw, lambda: SourceData(cameras=[_cam(), _cam(-8.0, -34.9)]),
                          SourceData())

        def partial():
            failures.record("municipal (Recife)", ConnectionError("dns"))
            return SourceData(cameras=[_cam()])
        got = source_cache.load("capitais", self.raw, partial, SourceData(), owns=("municipal",))
        self.assertEqual(len(got.cameras), 2)
        self.assertEqual(self.new_failures(), [])
        self.assertIn("municipal (Recife)", self.new_warnings()[0])

    def test_inner_base_failure_without_copy_keeps_the_partial_read_and_the_failure(self):
        def partial():
            failures.record("DER-SP (_artesp)", ConnectionError("timeout"))
            return SourceData(cameras=[_cam()])
        got = source_cache.load("DER-SP", self.raw, partial, SourceData())
        self.assertEqual(len(got.cameras), 1)
        self.assertEqual(len(self.new_failures()), 1)
        # leitura parcial não vira cópia: a próxima falha não deve cair nela como se fosse completa
        self.assertFalse(os.path.exists(source_cache.path_for(self.raw, "DER-SP")))

    def test_failure_of_another_base_called_inside_is_not_hidden(self):
        source_cache.load("DER-MG", self.raw, lambda: SourceData(cameras=[_cam()]), SourceData())

        def with_snv_down():
            failures.record("SNV (rotas)", ConnectionError("fora"))
            return SourceData(cameras=[_cam(), _cam(-19.9, -43.9)])
        got = source_cache.load("DER-MG", self.raw, with_snv_down, SourceData(), owns=("der_mg",))
        self.assertEqual(len(got.cameras), 2)   # leitura nova vale: a falha não é do DER-MG
        self.assertEqual(len(self.new_failures()), 1)
        self.assertTrue(self.new_failures()[0].startswith("SNV"))

    def test_empty_read_does_not_replace_a_copy_with_data(self):
        source_cache.load("FONTE", self.raw, lambda: [1, 2, 3], [])
        self.assertEqual(source_cache.load("FONTE", self.raw, lambda: [], []), [1, 2, 3])
        self.assertIn("veio vazia", self.new_warnings()[0])

    def test_read_that_shrank_keeps_the_copy_and_warns(self):
        old = SourceData(cameras=[_cam(-22.9 + i / 1000) for i in range(635)])
        source_cache.load("RIO", self.raw, lambda: old, SourceData())
        new = SourceData(cameras=old.cameras[:554])
        self.assertEqual(len(source_cache.load("RIO", self.raw, lambda: new, SourceData()).cameras), 635)
        self.assertEqual(self.new_failures(), [])
        self.assertIn("veio menor (radares 554 de 635)", self.new_warnings()[0])
        # a cópia não foi trocada pela leitura menor
        self.assertEqual(len(source_cache.load("RIO", self.raw, lambda: new, SourceData()).cameras), 635)

    def test_read_that_lost_the_limits_keeps_the_copy_and_warns(self):
        # a coluna do limite mudou de nome: os mesmos radares, sem erro nenhum e sem limite
        old = SourceData(cameras=[_cam(-22.9 + i / 1000) for i in range(60)])
        self.assertTrue(all(c.limit_kmh for c in old.cameras))
        source_cache.load("ANTT", self.raw, lambda: old, SourceData())
        new = SourceData(cameras=[replace(c, limit_kmh=None) if i < 40 else c for i, c in enumerate(old.cameras)])
        got = source_cache.load("ANTT", self.raw, lambda: new, SourceData())
        self.assertEqual(sum(c.limit_kmh is not None for c in got.cameras), 60)
        self.assertEqual(self.new_failures(), [])
        self.assertIn("veio menor (radares com limite 20 de 60)", self.new_warnings()[0])

    def test_small_or_growing_change_replaces_the_copy(self):
        source_cache.load("FONTE", self.raw, lambda: list(range(100)), [])
        self.assertEqual(len(source_cache.load("FONTE", self.raw, lambda: list(range(91)), [])), 91)
        self.assertEqual(len(source_cache.load("FONTE", self.raw, lambda: list(range(200)), [])), 200)
        self.assertEqual(self.new_warnings(), [])

    def test_shrank_needs_both_the_fraction_and_the_count(self):
        self.assertEqual(source_cache.shrank(list(range(5)), list(range(30))), "itens 5 de 30")
        self.assertIsNone(source_cache.shrank(list(range(910)), list(range(1000))))    # 9%
        self.assertEqual(source_cache.shrank(list(range(880)), list(range(1000))), "itens 880 de 1000")
        self.assertIsNone(source_cache.shrank(list(range(15)), list(range(30))))       # 50%, só 15 itens
        self.assertEqual(source_cache.shrank(("2026-10", list(range(50))), ("2026-09", list(range(100)))),
                         "itens 50 de 100")
        self.assertIsNone(source_cache.shrank("texto", "outro"))
        lims = SourceData(limits=[1] * 100)
        self.assertEqual(source_cache.shrank(SourceData(limits=[1] * 50), lims), "limites 50 de 100")

    def test_empty_read_without_copy_is_accepted(self):
        self.assertEqual(source_cache.load("FONTE", self.raw, lambda: ("", []), ("", [])), ("", []))
        self.assertEqual((self.new_failures(), self.new_warnings()), ([], []))

    def test_tuple_with_data_is_not_empty(self):
        self.assertFalse(source_cache._empty(("2026-10", [1])))
        self.assertTrue(source_cache._empty(("2026-10", [])))
        self.assertTrue(source_cache._empty((("", ""), 0, [])))

    def test_unreadable_copy_counts_as_no_copy(self):
        path = source_cache.path_for(self.raw, "FONTE")
        os.makedirs(os.path.dirname(path))
        with open(path, "wb") as f:
            f.write(b"lixo")

        def down():
            raise ConnectionError("fora")
        self.assertEqual(source_cache.load("FONTE", self.raw, down, []), [])
        self.assertEqual(len(self.new_failures()), 1)

    def test_not_implemented_passes_through_untouched(self):
        def off():
            raise NotImplementedError("desligada")
        with self.assertRaises(NotImplementedError):
            source_cache.load("FONTE", self.raw, off, [])
        self.assertEqual(self.new_failures(), [])


class _Mod:
    """Fonte oficial de mentira: fetch(ctx) devolve ou falha conforme `down`."""
    __name__ = "datakit.sources.fake"

    def __init__(self):
        self.down = False

    def fetch(self, ctx):
        if self.down:
            raise ConnectionError("portal fora do ar")
        return SourceData(cameras=[_cam()])


class OfficialSourcesTest(_Isolated):
    def test_source_down_on_the_next_build_keeps_the_previous_read(self):
        mod, other = _Mod(), _Mod()
        BuildContext(self.raw, sources={"RIO": mod, "OUTRA": other}).official()
        mod.down = True
        got = BuildContext(self.raw, sources={"RIO": mod, "OUTRA": other}).official()
        self.assertEqual((len(got["RIO"].cameras), len(got["OUTRA"].cameras)), (1, 1))
        self.assertEqual(self.new_failures(), [])
        self.assertTrue(self.new_warnings()[0].startswith("RIO:"))


class SnvStoredVersionTest(_Isolated):
    def test_listing_down_uses_the_newest_stored_zips(self):
        from datakit.sources import snv
        for name in ("snv_rota_202607A.zip", "snv_rota_202610A.zip", "snv_base_202610A.zip"):
            _zip(os.path.join(self.raw, name))
        with mock.patch.object(snv, "_latest", side_effect=ConnectionError("webdav fora")):
            routes, base, version = snv.ensure(self.raw)
        self.assertEqual((os.path.basename(routes), os.path.basename(base), version),
                         ("snv_rota_202610A.zip", "snv_base_202610A.zip", "202610A"))
        self.assertEqual(len(self.new_warnings()), 1)

    def test_listing_down_without_stored_zips_raises(self):
        from datakit.sources import snv
        with mock.patch.object(snv, "_latest", side_effect=ConnectionError("webdav fora")):
            with self.assertRaises(ConnectionError):
                snv.ensure(self.raw)

    def test_new_version_that_does_not_download_uses_the_stored_one(self):
        from datakit.sources import snv
        for name in ("snv_rota_202610A.zip", "snv_base_202610A.zip"):
            _zip(os.path.join(self.raw, name))

        def answer(chunks):
            r = mock.MagicMock()
            r.__enter__.return_value.iter_content.return_value = chunks
            return mock.patch.object(snv, "session", lambda: mock.Mock(get=mock.Mock(return_value=r)))

        def newest(folder, pattern):
            return "rota_202701A.zip" if folder == snv.ROUTES else "202701A.zip"
        for why in (answer([PAGE]), mock.patch.object(snv, "_fetch", side_effect=ConnectionError("caiu no meio"))):
            with mock.patch.object(snv, "_latest", newest), why:
                routes, base, version = snv.ensure(self.raw)
            self.assertEqual((os.path.basename(routes), os.path.basename(base), version),
                             ("snv_rota_202610A.zip", "snv_base_202610A.zip", "202610A"))
        self.assertEqual((len(self.new_warnings()), self.new_failures()), (2, []))
        # a página de erro não ficou no lugar da versão nova: a próxima geração tenta de novo
        self.assertEqual(sorted(os.listdir(self.raw)), ["snv_base_202610A.zip", "snv_rota_202610A.zip"])


class KeptDownloadTest(_Isolated):
    """O que fica em data/raw/ serve às próximas gerações: uma página de erro ali quebraria todas."""

    def test_only_a_whole_zip_is_kept(self):
        from datakit.sources import _http
        path = os.path.join(self.raw, "cnefe", "x.zip")
        with mock.patch.object(_http, "get_bytes", return_value=PAGE):
            with self.assertRaisesRegex(RuntimeError, "a.gov.br não devolveu o zip x.zip"):
                _http.keep_zip(path, "https://a.gov.br/x.zip")
        self.assertEqual(os.listdir(os.path.dirname(path)), [])
        good = _zip(os.path.join(self.raw, "bom.zip"))
        with open(path, "wb") as f:
            f.write(good[:-10])                                  # um guardado pela metade é baixado de novo
        with mock.patch.object(_http, "get_bytes", return_value=good) as get:
            self.assertEqual(_http.keep_zip(path, "https://a.gov.br/x.zip"), path)
            _http.keep_zip(path, "https://a.gov.br/x.zip")
        self.assertEqual(get.call_count, 1)
        self.assertTrue(zipfile.is_zipfile(path))

    def test_state_mesh_is_kept_only_with_the_27_states(self):
        from datakit.common import ufpoly
        square = {"type": "Polygon", "coordinates": [[[-44, -23], [-43, -23], [-43, -22], [-44, -22], [-44, -23]]]}

        def mesh(codes):
            return json.dumps({"features": [{"properties": {"codarea": c}, "geometry": square} for c in codes]}).encode()
        path = os.path.join(self.raw, ufpoly.MESH_FILE)
        for answer in (PAGE, mesh(["33", "35"])):
            with mock.patch("datakit.sources._http.get_bytes", return_value=answer):
                self.assertEqual(ufpoly.polygons(self.raw), {})
            self.assertFalse(os.path.exists(path))
        self.assertEqual([f.rsplit("UFs ", 1)[-1] for f in self.new_failures()], ["(faltam 27)", "(faltam 25)"])
        with open(path, "wb") as f:                              # o que já ficou estragado se conserta sozinho
            f.write(PAGE)
        with mock.patch("datakit.sources._http.get_bytes", return_value=mesh(ufpoly.IBGE_UF)) as get:
            self.assertEqual(len(ufpoly.polygons(self.raw)), 27)
            self.assertEqual(len(ufpoly.polygons(self.raw)), 27)
        self.assertEqual(get.call_count, 1)


class CnefeStoredListingTest(_Isolated):
    def test_listing_down_uses_the_stored_zips_of_that_uf(self):
        from datakit.sources import cnefe
        folder = os.path.join(self.raw, cnefe.FOLDER)
        os.makedirs(folder)
        for name in ("5208707_GOIÂNIA.zip", "5201108_ANÁPOLIS.zip", "5300108_BRASÍLIA.zip"):
            _zip(os.path.join(folder, name))
        # fora do ar, ou uma página sem a lista: sem ela, cada município virava "sem arquivo de endereços", e os radares da
        # UF que vêm dos endereços sumiam só com avisos
        for answer in ({"side_effect": ConnectionError("ftp fora")}, {"return_value": PAGE.decode()}):
            with mock.patch.object(cnefe, "get_text", **answer):
                files = cnefe.municipality_files("GO", self.raw)
            self.assertEqual(sorted(files), ["ANAPOLIS", "GOIANIA"])   # Brasília é de outra UF (53)
        # o caminho que ensure() monta a partir do href é o do arquivo guardado (sem baixar)
        with mock.patch("datakit.sources._http.get_bytes", side_effect=AssertionError("não era para baixar")):
            self.assertTrue(os.path.exists(cnefe.ensure("GO", cnefe.file_for("Goiânia", files), self.raw)))
        self.assertEqual(len(self.new_warnings()), 2)

    def test_listing_down_without_stored_zips_raises(self):
        from datakit.sources import cnefe
        with mock.patch.object(cnefe, "get_text", side_effect=ConnectionError("ftp fora")):
            with self.assertRaises(ConnectionError):
                cnefe.municipality_files("GO", self.raw)


def _edition(root, built_at="2026-10-06T13:43:38Z", source_dates=None):
    """Uma edição publicada mínima em `root` (catálogo + brasil/radares.csv e limites.csv)."""
    import json
    os.makedirs(os.path.join(root, "brasil"))
    cat = {"built_at": built_at, "ufs": {}}
    if source_dates:
        cat["source_dates"] = source_dates
    with open(os.path.join(root, "catalogo.json"), "w", encoding="utf-8") as f:
        json.dump(cat, f)
    with open(os.path.join(root, "brasil", "radares.csv"), "w", encoding="utf-8") as f:
        f.write("lat,lng,kind,limit_kmh,source,active,end_lat,end_lng,direction_deg\n"
                "-22.900000,-43.200000,FIXED,60,RIO,1,,,90\n"
                "-22.910000,-43.210000,RED_LIGHT,,RIO+OSM,1,,,\n"
                "-22.920000,-43.220000,FIXED,50,RIO+INMETRO,0,,,\n"
                "-7.100000,-34.800000,FIXED,40,PMJP,1,,,\n"
                "-23.500000,-46.600000,FIXED,70,OSM,1,,,\n")
    with open(os.path.join(root, "brasil", "limites.csv"), "w", encoding="utf-8") as f:
        f.write("lat,lng,limit_kmh,source,estimated,limit_low_kmh,direction_deg\n"
                "-22.900000,-43.200000,60,RIO,0,,\n"
                "-22.901000,-43.201000,40,RIO,0,,\n"
                "-23.550000,-46.630000,50,CET-SP,0,,\n"
                "-23.351015,-44.724119,60,OSM:class,1,40,\n")


class EditionTest(_Isolated):
    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp()
        _edition(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        super().tearDown()

    def test_cameras_by_any_part_of_the_source(self):
        from datakit.edition import Edition
        ed = Edition.open(self.root)
        cams = ed.cameras(("RIO",))
        self.assertEqual(len(cams), 3)   # RIO, RIO+OSM e RIO+INMETRO
        self.assertTrue(all(c.source == "RIO" for c in cams))
        self.assertEqual([(c.kind, c.limit_kmh, c.active, c.direction_deg) for c in cams],
                         [(CameraKind.FIXED, 60, True, 90), (CameraKind.RED_LIGHT, None, True, None),
                          (CameraKind.FIXED, 50, False, None)])
        self.assertEqual(len(ed.cameras(("PMJP", "PMF"))), 1)
        self.assertEqual(ed.cameras(("OSM",)), [])   # o OSM nunca vem da edição

    def test_limits_by_source_without_estimated(self):
        from datakit.edition import Edition
        ed = Edition.open(self.root)
        self.assertEqual([(lim.limit_kmh, lim.source) for lim in ed.limits(("RIO",))], [(60, "RIO"), (40, "RIO")])
        self.assertEqual(ed.limits(("OSM:class",)), [])

    def test_limits_from_a_gzipped_edition_file(self):
        import gzip
        from datakit.edition import Edition
        path = os.path.join(self.root, "brasil", "limites.csv")
        with open(path, "rb") as fi, gzip.open(path + ".gz", "wb") as fo:
            fo.write(fi.read())
        os.remove(path)
        self.assertEqual(len(Edition.open(self.root).limits(("RIO",))), 2)

    def test_no_edition_without_catalog_or_brasil(self):
        from datakit.edition import Edition
        self.assertIsNone(Edition.open(None))
        self.assertIsNone(Edition.open(tempfile.mkdtemp()))

    def test_source_date_prefers_the_recorded_one(self):
        from datakit.edition import Edition
        other = tempfile.mkdtemp()
        _edition(other, source_dates={"Rio trechos": "2026-09-01"})
        ed = Edition.open(other)
        self.assertEqual((ed.source_date("Rio trechos"), ed.source_date("RIO")), ("2026-09-01", "2026-10-06"))
        shutil.rmtree(other, ignore_errors=True)

    def test_source_down_without_copy_uses_the_edition_and_only_warns(self):
        def down():
            raise TimeoutError("pgeo3 fora")
        ctx = BuildContext(self.raw, edition_dir=self.root)
        with mock.patch("datakit.sources.rio.load_limits", down), \
                mock.patch("datakit.sources.cet_sp.load_limits", lambda: [_lim()]), \
                mock.patch("datakit.sources.rio.load_limit_lines", lambda: []), \
                mock.patch("datakit.sources.cet_sp.load_limit_lines", lambda: []), \
                mock.patch("datakit.context.BuildContext.snv_routes", lambda self: None), \
                mock.patch("datakit.sources.snv.ensure", side_effect=ConnectionError("fora")), \
                mock.patch("datakit.sources.inmetro.load", lambda raw: []):
            limits = ctx.national()["official_limits"]
        self.assertEqual(len(limits["RIO"]), 2)
        self.assertEqual(len(limits["CET-SP"]), 1)   # leitura boa: a edição nem é consultada
        rio_warn = [w for w in self.new_warnings() if w.startswith("Rio trechos")]
        self.assertEqual(len(rio_warn), 1)
        self.assertIn("edição publicada (dado de 2026-10-06)", rio_warn[0])
        self.assertNotIn(True, [f.startswith("Rio trechos") for f in self.new_failures()])
        self.assertEqual(source_cache.dates()["Rio trechos"], "2026-10-06")

    def test_a_sign_of_40_or_less_is_not_the_limit_of_the_road(self):
        """Nem na leitura nova, nem na cópia guardada antes da regra, nem na edição publicada. A cópia guarda todas: é com ela que a
        trava de encolhimento compara a leitura seguinte."""
        from datakit import limit_lines
        from datakit.common.model import Limit
        from datakit.sources import antt_placas
        points = [Limit(-22.9, -43.2 - i / 100, kmh, "ANTT") for i, kmh in enumerate((20, 40, 50, 110))]
        pieces = [limit_lines.from_points([(p.lat, p.lng), (p.lat, p.lng - 0.005)],
                                          limit_lines.Key(p.limit_kmh, "ANTT", False, None, False, "", None)) for p in points]

        def national(load, load_lines, raw=self.raw):
            with mock.patch.object(antt_placas, "load", load), mock.patch.object(antt_placas, "load_lines", load_lines), \
                    mock.patch("datakit.sources.rio.load_limits", lambda: []), \
                    mock.patch("datakit.sources.cet_sp.load_limits", lambda: []), \
                    mock.patch("datakit.sources.rio.load_limit_lines", lambda: []), \
                    mock.patch("datakit.sources.cet_sp.load_limit_lines", lambda: []), \
                    mock.patch("datakit.context.BuildContext.snv_routes", lambda self: object()), \
                    mock.patch("datakit.sources.snv.ensure", lambda raw: ("rota.zip", "base.zip", "202610A")), \
                    mock.patch("datakit.common.lrs.load_concessions", lambda path: {}), \
                    mock.patch("datakit.sources.inmetro.load", lambda raw: []):
                got = BuildContext(raw, edition_dir=self.root).national()
            return ([x.limit_kmh for x in got["official_limits"]["ANTT"]], [p.key.limit_kmh for p in got["official_lines"]["ANTT"]])

        def down(*args):
            raise ConnectionError("portal fora do ar")
        self.assertEqual(national(lambda raw, routes: points, lambda raw, routes: pieces), ([50, 110], [50, 110]))
        self.assertEqual(len(source_cache._read(source_cache.path_for(self.raw, "ANTT placas"))[0]), 4)
        self.assertEqual(national(down, down), ([50, 110], [50, 110]))
        self.assertIn("usada a cópia de", self.new_warnings()[-1])
        with open(os.path.join(self.root, "brasil", "limites.csv"), "a", encoding="utf-8") as f:
            f.write("-22.9,-43.2,40,ANTT,0,,\n-22.9,-43.3,80,ANTT,0,,\n")
        with tempfile.TemporaryDirectory() as empty:
            self.assertEqual(national(down, down, empty), ([80], []))

    def test_official_source_down_without_copy_comes_back_from_the_edition(self):
        mod = _Mod()
        mod.down = True
        got = BuildContext(self.raw, sources={"RIO": mod}, edition_dir=self.root).official()
        self.assertEqual(len(got["RIO"].cameras), 3)
        self.assertEqual(self.new_failures(), [])

    def test_copy_wins_over_the_edition(self):
        mod = _Mod()
        BuildContext(self.raw, sources={"RIO": mod}, edition_dir=self.root).official()   # grava a cópia (1)
        mod.down = True
        got = BuildContext(self.raw, sources={"RIO": mod}, edition_dir=self.root).official()
        self.assertEqual(len(got["RIO"].cameras), 1)
        self.assertIn("usada a cópia de", self.new_warnings()[-1])

    def test_source_missing_from_the_edition_is_still_a_failure(self):
        mod = _Mod()
        mod.down = True
        BuildContext(self.raw, sources={"FONTE-NOVA": mod}, edition_dir=self.root).official()
        self.assertEqual(len(self.new_failures()), 1)

    def test_an_optional_source_never_read_only_warns(self):
        """Uma prefeitura nova que não responde no primeiro dia não segura a publicação do país; depois de publicada, a
        falha dela cai na edição, como a das outras."""
        mod = _Mod()
        mod.down = mod.OPTIONAL = True
        got = BuildContext(self.raw, sources={"FONTE-NOVA": mod}, edition_dir=self.root).official()
        self.assertEqual((len(got["FONTE-NOVA"].cameras), self.new_failures()), (0, []))
        self.assertIn("aviso, não falha", self.new_warnings()[-1])
        got = BuildContext(self.raw, sources={"RIO": mod}, edition_dir=self.root).official()
        self.assertEqual((len(got["RIO"].cameras), self.new_failures()), (3, []))
        self.assertIn("edição publicada", self.new_warnings()[-1])

    def test_stale_data_gets_attention_in_the_warning(self):
        from datetime import date
        self.assertEqual(source_cache._age_note("2026-10-06", date(2026, 11, 8)), "")
        self.assertIn("ATENÇÃO: dado de 94 dias", source_cache._age_note("2026-08-06", date(2026, 11, 8)))


def _lim():
    from datakit.common.model import Limit
    return Limit(-23.55, -46.63, 50, "CET-SP")


if __name__ == "__main__":
    unittest.main()
