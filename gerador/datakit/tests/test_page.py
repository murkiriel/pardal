"""A página do mapa (docs/): o que ela lê dos dados e o que ela preenche no formulário de dado errado."""
import os
import re
import unittest

from datakit.common.model import Camera

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def _read(name):
    with open(os.path.join(_ROOT, *name.split("/")), encoding="utf-8") as f:
        return f.read()


class Page(unittest.TestCase):
    def test_it_reads_only_columns_the_radar_file_has(self):
        used = set(re.findall(r"\br\.([a-z_]+)\b", _read("docs/mapa.js")))
        self.assertIn("limit_kmh", used)
        self.assertLessEqual(used, set(Camera.HEADER))
        line = re.search(r"arquivo: \[([^\]]+)\]", _read("docs/mapa.js"))
        assert line is not None
        self.assertEqual(tuple(x.strip()[2:] for x in line.group(1).split(",")), Camera.HEADER)

    def test_the_error_link_fills_fields_the_form_has(self):
        script = _read("docs/mapa.js")
        template = re.search(r'template: "([^"]+)"', script)
        assert template is not None
        form = _read(f".github/ISSUE_TEMPLATE/{template.group(1)}")
        ids = set(re.findall(r"^\s+id: (\S+)$", form, re.M))
        self.assertLessEqual({"lugar", "arquivo"}, ids)
        for name in ("lugar", "arquivo"):
            self.assertIn(f"{name}:", script)

    def test_outside_files_are_checked_and_data_never_becomes_html(self):
        page = _read("docs/index.html")
        outside = re.findall(r"<(?:script|link)\b[^>]*(?:src|href)=\"https://[^>]*>", page)
        self.assertEqual(len(outside), 2)
        for tag in outside:
            self.assertRegex(tag, r'integrity="sha256-[A-Za-z0-9+/=]{44}"')
        self.assertIn("Content-Security-Policy", page)
        self.assertNotIn("innerHTML", _read("docs/mapa.js"))


if __name__ == "__main__":
    unittest.main()
