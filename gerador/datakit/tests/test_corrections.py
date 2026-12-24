"""Correções de radar revisadas à mão (datakit/corrections.py): só valem para o radar que foi conferido, do jeito que ele estava, e
vencem sozinhas quando a fonte muda."""
import contextlib
import csv
import io
import os
import tempfile
import unittest
from dataclasses import replace
from datetime import date

from datakit import corrections as co
from datakit.common.model import Camera, CameraKind

TODAY = date(2026, 12, 24)
# um radar publicado em 20/12/2026, em que a lista do DER, o medidor do Inmetro e o estudo técnico não dizem o mesmo limite
RADAR = Camera(-23.553034, -46.898344, CameraKind.FIXED, 40, "DER-SP", True)
OTHER = Camera(-23.536217, -47.008537, CameraKind.FIXED, 60, "DER-SP+OSM", True, direction_deg=90)


def line(c=RADAR, action="limit_kmh", value="60", uf="SP", reason="placa de 60 no local", day="2026-12-24", by="ON_SITE", **changed):
    row = dict(zip(co.HEADER, [str(co.radar_id(c)), uf, *co.seen(c), action, value, reason, day, by]))
    return {**row, **changed}


def load(*rows, header=co.HEADER):
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "correcoes.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(header)
            w.writerows([r[h] for h in co.HEADER] for r in rows)
        return co.load(path, today=TODAY)


class Id(unittest.TestCase):
    def test_it_is_the_one_the_app_exports(self):
        # linhas publicadas do DF e o id que o alerta exportado traz, inclusive onde o banco usa o id da própria fonte (OSM)
        self.assertEqual(co.radar_id(Camera(-16.048928, -47.991441, source="OSM")), 2188120493412677032)
        self.assertEqual(co.radar_id(Camera(-16.049194, -48.023376, source="DETRAN-DF+OSM")), 4092365728364511526)

    def test_what_the_source_says_about_the_radar_does_not_change_it(self):
        same = replace(RADAR, limit_kmh=80, active=False, source="DER-SP+OSM", source_ref=("DER-SP", "REV250063"))
        self.assertEqual(co.radar_id(same), co.radar_id(RADAR))
        self.assertNotEqual(co.radar_id(replace(RADAR, lat=-23.553054)), co.radar_id(RADAR))


class Apply(unittest.TestCase):
    CAMS = [RADAR, OTHER]

    def _apply(self, *rows, cams=None):
        return co.apply(cams or self.CAMS, load(*rows))

    def test_removes_the_radar_that_is_not_there(self):
        cams, applied, lapsed = self._apply(line(action="remove", value="", reason="não há radar na pista"))
        self.assertEqual(cams, [OTHER])
        self.assertEqual(lapsed, [])
        self.assertEqual(len(applied), 1)
        self.assertEqual(applied[0], f"{co.radar_id(RADAR)}, DER-SP em -23.553034,-46.898344: sai. não há radar na pista "
                                     "(ON_SITE, 2026-12-24)")

    def test_changes_one_field_and_nothing_else(self):
        for action, value, field, expected in (("limit_kmh", "60", "limit_kmh", 60), ("limit_kmh", "", "limit_kmh", None),
                                               ("active", "0", "active", False), ("direction_deg", "315", "direction_deg", 315),
                                               ("kind", "RED_LIGHT", "kind", CameraKind.RED_LIGHT)):
            cams, applied, lapsed = self._apply(line(action=action, value=value))
            self.assertEqual(cams, [replace(RADAR, **{field: expected}), OTHER])
            self.assertEqual((len(applied), lapsed), (1, []))
            self.assertIn(f"{action} {co.seen(RADAR)[co.SEEN.index(action)] or 'vazio'} → {value or 'vazio'}.", applied[0])

    def test_two_fields_of_the_same_radar(self):
        cams, applied, _ = self._apply(line(), line(action="direction_deg", value="180"))
        self.assertEqual(cams, [replace(RADAR, limit_kmh=60, direction_deg=180), OTHER])
        self.assertEqual(len(applied), 2)

    def test_the_id_of_the_source_is_kept(self):
        with_ref = replace(RADAR, source_ref=("DER-SP", "REV250063"))
        cams, _, _ = self._apply(line(), cams=[with_ref])
        self.assertEqual(cams[0].source_ref, ("DER-SP", "REV250063"))

    def test_it_lapses_when_the_source_changes_anything_that_was_seen(self):
        for now, change in ((replace(RADAR, limit_kmh=50), "limit_kmh 40 → 50"), (replace(RADAR, active=False), "active 1 → 0"),
                            (replace(RADAR, direction_deg=10), "direction_deg vazio → 10"),
                            (replace(RADAR, source="DER-SP+OSM"), "source DER-SP → DER-SP+OSM"),
                            (replace(RADAR, kind=CameraKind.RED_LIGHT, limit_kmh=None), "kind FIXED → RED_LIGHT, limit_kmh 40 → vazio")):
            for row in (line(), line(action="remove", value="")):
                cams, applied, lapsed = self._apply(row, cams=[now, OTHER])
                self.assertEqual(cams, [now, OTHER])      # o dado novo da fonte fica como veio
                self.assertEqual(applied, [])
                self.assertIn(f"a fonte mudou ({change}), e a correção de 2026-12-24", lapsed[0])
                self.assertIn("não vale mais; apague a linha ou confira de novo", lapsed[0])
                self.assertLess(len(lapsed[0]), 270)      # o aviso do catálogo corta em 300 caracteres

    def test_it_lapses_when_the_radar_moves_or_goes_away(self):
        for cams in ([OTHER], [replace(RADAR, lat=RADAR.lat + 0.0001), OTHER]):
            got, applied, lapsed = self._apply(line(), cams=cams)
            self.assertEqual((got, applied), (cams, []))
            self.assertIn("a fonte não tem mais radar nesta posição", lapsed[0])

    def test_when_the_source_fixes_it_the_line_can_go(self):
        now = replace(RADAR, limit_kmh=60)
        cams, applied, lapsed = self._apply(line(), cams=[now])
        self.assertEqual((cams, applied), ([now], []))
        self.assertIn("(limit_kmh 40 → 60), e já traz o valor certo; a linha pode sair", lapsed[0])

    def test_no_line_no_change(self):
        self.assertEqual(co.apply(self.CAMS, []), (self.CAMS, [], []))


class Load(unittest.TestCase):
    def _error(self, *rows, **kw):
        with self.assertRaises(ValueError) as e:
            load(*rows, **kw)
        return str(e.exception)

    def test_the_file_of_the_repository_is_valid(self):
        for fix in co.load():
            self.assertTrue(fix.reason)

    def test_a_line_that_says_something_wrong_stops_the_build(self):
        for row, said in ((line(uf="XX"), "UF desconhecida"),
                          (line(id="123"), "não é o do radar da linha"),
                          (line(lat="-23.553134"), "não é o do radar da linha"),
                          (line(source="OSM"), "não é o do radar da linha"),
                          (line(lat="x"), "ilegível"), (line(kind="PARDAL"), "ilegível"),
                          (line(action="mudar"), "ação desconhecida"),
                          (line(value="65"), "valor inválido"), (line(value="130"), "valor inválido"),
                          (line(action="remove", value="0"), "valor inválido"), (line(action="active", value=""), "valor inválido"),
                          (line(action="direction_deg", value="360"), "valor inválido"),
                          (line(action="kind", value="PARDAL"), "valor inválido"),
                          (line(value="40"), "não muda nada"),
                          (line(reason=""), "falta o motivo"), (line(reason="fulano@exemplo.com viu"), "falta o motivo"),
                          (line(day="24/12/2026"), "data inválida"), (line(day="2026-12-25"), "data no futuro"),
                          (line(by=""), "nunca um nome"), (line(by="Fulano"), "nunca um nome")):
            self.assertIn(said, self._error(row))
        self.assertIn("linha 3", self._error(line(), line(OTHER, value="65")))

    def test_two_lines_that_contradict_each_other(self):
        self.assertIn("já tem uma linha", self._error(line(), line(value="80")))
        self.assertIn("já tem uma linha", self._error(line(), line(action="remove", value="")))

    def test_the_header_and_a_loose_comma(self):
        self.assertIn("cabeçalho", self._error(header=co.HEADER[:-1]))
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "correcoes.csv")
            with open(path, "w", encoding="utf-8") as f:
                f.write(",".join(co.HEADER) + "\n" + ",".join(line(reason="tirado, segundo o órgão").values()) + "\n")
            with self.assertRaisesRegex(ValueError, "vai entre aspas"):
                co.load(path, today=TODAY)

    def test_the_position_may_come_with_fewer_digits(self):
        c = replace(RADAR, lat=-23.55, lng=-46.9)
        row = line(c, lat="-23.55", lng="-46.9")
        self.assertEqual(co.apply([c], load(row))[0], [replace(c, limit_kmh=60)])


class Command(unittest.TestCase):
    def test_prints_the_line_ready_to_be_completed(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "estados", "SP"))
            with open(os.path.join(tmp, "estados", "SP", "radares.csv"), "w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerows([Camera.HEADER, RADAR.row(), OTHER.row()])
            for args in (["--id", str(co.radar_id(OTHER))], ["--near=-23.536,-47.008"]):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(co.main(["--uf", "sp", "--edition", tmp, *args]), 0)
                rows = list(csv.DictReader(io.StringIO(out.getvalue())))
                self.assertEqual([r["lat"] for r in rows], ["-23.536217"])
                done = {**rows[0], "action": "limit_kmh", "value": "40", "reason": "estudo técnico", "confirmed_by": "DOCUMENT",
                        "date": "2026-12-24"}
                self.assertEqual(co.apply([OTHER], load(done))[0], [replace(OTHER, limit_kmh=40)])
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(co.main(["--uf", "SP", "--edition", tmp, "--near=-10.0,-50.0"]), 1)


if __name__ == "__main__":
    unittest.main()
