"""Os formatos de GPS (scripts/gps.py): o que cada aparelho lê, conferido byte a byte."""
import csv
import importlib.util
import io
import os
import struct
import tempfile
import unittest
import zipfile

_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "gps.py"))
_spec = importlib.util.spec_from_file_location("gps", _PATH)
assert _spec is not None and _spec.loader is not None
gps = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gps)

ROWS = [
    {"lat": "-16.680000", "lng": "-49.250000", "kind": "FIXED", "limit_kmh": "60", "source": "DNIT+OSM", "active": "1",
     "direction_deg": "92"},
    {"lat": "-23.500000", "lng": "-46.600000", "kind": "RED_LIGHT", "limit_kmh": "", "source": "OSM", "active": "1",
     "direction_deg": ""},
    {"lat": "-10.000000", "lng": "-40.000000", "kind": "FIXED", "limit_kmh": "80", "source": "OSM", "active": "0",
     "direction_deg": ""},
]


def ov2_records(data):
    """Lê o OV2 como o aparelho: [(tipo, tamanho, lng, lat, nome)]."""
    out, at = [], 0
    while at < len(data):
        kind, size, lng, lat = struct.unpack_from("<Biii", data, at)
        out.append((kind, size, lng, lat, data[at + 13:at + size]))
        at += size
    return out


class Formats(unittest.TestCase):
    def test_igo_speedcam(self):
        lines = gps.igo(ROWS).decode("ascii").split("\r\n")
        self.assertEqual(lines, ["X,Y,TYPE,SPEED,DIRTYPE,DIRECTION",
                                 "-49.250000,-16.680000,1,60,0,92",      # longitude primeiro
                                 "-46.600000,-23.500000,3,0,0,0",
                                 ""])

    def test_garmin_csv(self):
        rows = list(csv.reader(io.StringIO(gps.garmin(ROWS).decode("ascii"))))
        self.assertEqual(rows, [["-49.250000", "-16.680000", "Radar 60 km/h@60", "Fonte: DNIT+OSM, sentido leste"],
                                ["-46.600000", "-23.500000", "Avanco de sinal", "Fonte: OSM"]])

    def test_tomtom_ov2(self):
        records = ov2_records(gps.ov2(ROWS))
        self.assertEqual(records, [(2, 13 + 14, -4925000, -1668000, b"Radar 60 km/h\0"),
                                   (2, 13 + 16, -4660000, -2350000, b"Avanco de sinal\0")])
        # o primeiro registro por extenso: tipo 2, 27 bytes, e os três inteiros do byte menos significativo ao mais
        self.assertEqual(gps.ov2(ROWS)[:5], b"\x02\x1b\x00\x00\x00")

    def test_inactive_radars_stay_out(self):
        for data in (gps.igo(ROWS), gps.garmin(ROWS)):
            self.assertNotIn(b"-40.000000", data)
        self.assertEqual(len(ov2_records(gps.ov2(ROWS))), 2)


class Zip(unittest.TestCase):
    def _repo(self, tmp, rows):
        for folder in ("brasil", os.path.join("estados", "GO"), os.path.join("estados", "AC")):
            os.makedirs(os.path.join(tmp, folder))
        for folder, some in (("brasil", rows), (os.path.join("estados", "GO"), rows[:1])):
            with open(os.path.join(tmp, folder, "radares.csv"), "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, list(ROWS[0]))
                w.writeheader()
                w.writerows(some)

    def test_one_folder_per_area_with_readme_and_license(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(tmp, ROWS)
            path = gps.build(tmp, os.path.join(tmp, gps.NAME), "a licença")
            with zipfile.ZipFile(path) as z:
                self.assertEqual(z.namelist(), ["LEIA-ME.txt", "LICENCA-DADOS.txt",
                                                "brasil/speedcam.txt", "brasil/pardal-brasil-garmin.csv",
                                                "brasil/pardal-brasil.ov2", "GO/speedcam.txt",
                                                "GO/pardal-GO-garmin.csv", "GO/pardal-GO.ov2"])
                self.assertEqual(z.read("LICENCA-DADOS.txt").decode(), "a licença")
            with open(path, "rb") as f:
                first = f.read()
            gps.build(tmp, path, "a licença")
            with open(path, "rb") as f:
                self.assertEqual(f.read(), first)

    def test_without_an_active_radar_there_is_no_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._repo(tmp, ROWS[2:])
            self.assertIsNone(gps.build(tmp, os.path.join(tmp, gps.NAME), ""))
            self.assertFalse(os.path.exists(os.path.join(tmp, gps.NAME)))


if __name__ == "__main__":
    unittest.main()
