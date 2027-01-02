"""Os exemplos de exemplos/: o que dá para conferir sem rede."""
import contextlib
import hashlib
import importlib.util
import io
import os
import unittest
import zipfile
from unittest import mock

_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "exemplos", "radares_perto.py"))
_spec = importlib.util.spec_from_file_location("radares_perto", _PATH)
assert _spec is not None and _spec.loader is not None
ex = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ex)

CSV = ("lat,lng,kind,limit_kmh,source,active,end_lat,end_lng,direction_deg\n"
       "-16.690000,-49.255000,FIXED,60,DNIT,1,,,\n"          # ~1,1 km
       "-16.680500,-49.255000,RED_LIGHT,,OSM,1,,,\n"         # ~56 m
       "-16.680000,-49.255000,FIXED,40,OSM,0,,,\n"           # inativo
       "-17.000000,-49.255000,FIXED,80,DNIT,1,,,\n")         # longe


class Near(unittest.TestCase):
    def _run(self, sums=None):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as z:
            z.writestr("GO/radares.csv", CSV)
        data = packed.getvalue()
        files = {"pardal-GO.zip": data,
                 "SHA256SUMS.txt": (sums or f"{hashlib.sha256(data).hexdigest()}  pardal-GO.zip\n").encode()}
        out = io.StringIO()
        with mock.patch.object(ex, "download", files.__getitem__), contextlib.redirect_stdout(out):
            ex.main(["go", "-16.68", "-49.255", "1.5"])
        return out.getvalue().splitlines()

    def test_lists_the_active_radars_from_the_nearest(self):
        lines = self._run()
        self.assertEqual(len(lines), 3)
        self.assertIn("avanço de sinal, sem limite informado", lines[0])
        self.assertIn("radar, 60 km/h  (DNIT)", lines[1])
        self.assertEqual(lines[2], "2 radares ativos a até 1.5 km")

    def test_a_file_that_does_not_match_is_refused(self):
        with self.assertRaisesRegex(SystemExit, "não confere"):
            self._run(sums="00  pardal-GO.zip\n")


if __name__ == "__main__":
    unittest.main()
