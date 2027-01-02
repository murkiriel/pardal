"""O que mudou nos radares entre duas edições (scripts/changes.py)."""
import csv
import importlib.util
import json
import os
import tempfile
import unittest
import zipfile

_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "changes.py"))
_spec = importlib.util.spec_from_file_location("changes", _PATH)
assert _spec is not None and _spec.loader is not None
ch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ch)

_HEADER = ("lat", "lng", "kind", "limit_kmh", "source", "active", "end_lat", "end_lng", "direction_deg")


def radar(lat, lng, kind="FIXED", limit="60", source="OSM", active="1", direction=""):
    return dict(zip(_HEADER, (f"{lat:.6f}", f"{lng:.6f}", kind, limit, source, active, "", "", direction)))


def summary(before, after):
    return [(r["change"], r["lat"], r["before_lat"], r["limit_kmh"], r["before_limit_kmh"]) for r in ch.diff(before, after)]


class Diff(unittest.TestCase):
    A = radar(-16.68, -49.25, source="DNIT")

    def test_the_same_list_has_no_change(self):
        self.assertEqual(ch.diff([self.A, radar(-23.5, -46.6)], [radar(-23.5, -46.6), self.A]), [])

    def test_new_and_removed(self):
        b = radar(-23.5, -46.6, source="CET-SP")
        self.assertEqual([r["change"] for r in ch.diff([self.A], [b])], ["NEW", "REMOVED"])
        new, gone = ch.diff([self.A], [b])
        self.assertEqual((new["lat"], new["before_lat"]), ("-23.500000", ""))
        self.assertEqual((gone["lat"], gone["source"], gone["before_lat"]), ("-16.680000", "DNIT", ""))

    def test_a_new_limit_or_situation_is_a_change(self):
        for other in (dict(self.A, limit_kmh="40"), dict(self.A, active="0"), dict(self.A, direction_deg="90"),
                      dict(self.A, kind="RED_LIGHT", source="DNIT+OSM")):
            (row,) = ch.diff([self.A], [other])
            self.assertEqual(row["change"], "CHANGED", other)
            self.assertEqual(row["before_limit_kmh"], "60")

    def test_a_new_confirmation_or_a_few_metres_is_not_news(self):
        self.assertEqual(ch.diff([self.A], [dict(self.A, source="DNIT+OSM", lat="-16.680100")]), [])

    def test_moved_needs_the_same_kind_and_a_source_in_common(self):
        moved = dict(self.A, lat="-16.681500")                                   # ~167 m
        (row,) = ch.diff([self.A], [moved])
        self.assertEqual((row["change"], row["lat"], row["before_lat"]), ("MOVED", "-16.681500", "-16.680000"))
        other = dict(moved, source="OSM")
        self.assertEqual([r["change"] for r in ch.diff([self.A], [other])], ["NEW", "REMOVED"])
        far = dict(self.A, lat="-16.690000")                                     # ~1,1 km
        self.assertEqual([r["change"] for r in ch.diff([self.A], [far])], ["NEW", "REMOVED"])

    def test_two_radars_on_the_same_pole_keep_their_pairs(self):
        speed, light = self.A, dict(self.A, kind="RED_LIGHT", limit_kmh="")
        self.assertEqual(summary([speed, light], [light, dict(speed, limit_kmh="50")]),
                         [("CHANGED", "-16.680000", "-16.680000", "50", "60")])

    def test_a_repeated_row_that_goes_away_counts_once(self):
        self.assertEqual([r["change"] for r in ch.diff([self.A, self.A], [self.A])], ["REMOVED"])


class Files(unittest.TestCase):
    def _csv(self, folder, rows, name="radares.csv"):
        path = os.path.join(folder, name)
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, _HEADER)
            w.writeheader()
            w.writerows(rows)
        return path

    def test_reads_the_csv_loose_or_inside_the_release_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._csv(tmp, [radar(-16.68, -49.25)])
            packed = os.path.join(tmp, "pardal-brasil-radares.zip")
            with zipfile.ZipFile(packed, "w") as z:
                z.write(path, "brasil/radares.csv")
            self.assertEqual(ch.read_radars(path), ch.read_radars(packed))

    def test_a_page_of_error_is_not_an_empty_edition(self):
        """Lida como lista vazia, ela daria 20 mil radares novos."""
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("radares.csv", "<html>Not Found</html>\n"), ("vazio.csv", "")):
                with open(os.path.join(tmp, name), "w") as f:
                    f.write(text)
                with self.assertRaises(ValueError):
                    ch.read_radars(os.path.join(tmp, name))

    def test_state_column_and_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            outlines = os.path.join(tmp, "ufs.geojson")

            def square(w, s, e, n):
                return {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}
            with open(outlines, "w", encoding="utf-8") as f:
                json.dump({"type": "FeatureCollection", "features": [
                    {"type": "Feature", "properties": {"uf": "GO"}, "geometry": square(-53, -19, -46, -12)},
                    {"type": "Feature", "properties": {"uf": "SP"}, "geometry": square(-53, -25, -45, -20)}]}, f)
            changes = ch.diff([radar(-16.68, -49.25)], [radar(-23.5, -46.6), radar(-17.5, -50.0, source="DNIT")])
            ch.assign_states(changes, outlines)
            self.assertEqual([(r["change"], r["uf"]) for r in changes], [("NEW", "SP"), ("NEW", "GO"), ("REMOVED", "GO")])
            text = "\n".join(ch.notes(changes, "31/12/2026"))
            self.assertIn("Desde a edição de 31/12/2026: 2 novos, 1 retirado, 0 mudaram de lugar", text)
            self.assertIn("| GO | 1 | 1 | 0 | 0 |", text)
            path = os.path.join(tmp, ch.NAME)
            ch.write(path, changes)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.readline().strip(), ",".join(ch.COLUMNS))
                self.assertEqual(len(f.read().splitlines()), 3)

    def test_without_the_outlines_the_state_stays_empty(self):
        changes = ch.diff([], [radar(-23.5, -46.6)])
        ch.assign_states(changes, "nao-existe.geojson")
        self.assertEqual(changes[0]["uf"], "")
        self.assertIn("Nenhum radar", "\n".join(ch.notes([], "31/12/2026")))


if __name__ == "__main__":
    unittest.main()
