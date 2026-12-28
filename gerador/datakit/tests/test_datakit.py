"""Testes puros do datakit — stdlib unittest (esta máquina não tem pytest).

    python -m unittest discover -s datakit/tests    # da raiz do repo
"""
import unittest

from datakit.common import Camera, CameraKind, Limit, merge_cameras, merge_limits
from datakit.common.geo import haversine_m, parse_maxspeed, rdp, sample_polyline
from datakit.build_pack import tile_of, tile_bbox
from datakit.sources.osm_pbf import _limit_points, _zone_limit, _struct_kind


class Geo(unittest.TestCase):
    def test_parse_maxspeed(self):
        self.assertEqual(parse_maxspeed("60"), 60)
        self.assertEqual(parse_maxspeed("50 mph"), 80)
        self.assertIsNone(parse_maxspeed("none"))
        self.assertEqual(parse_maxspeed("80;60 @ (22:00-06:00)"), 80)
        self.assertIsNone(parse_maxspeed("BR:urban"))

    def test_rdp_drops_collinear(self):
        line = [(-16.0, -49.0), (-16.0, -48.99), (-16.0, -48.98), (-16.0, -48.97)]
        self.assertEqual(rdp(line, 5.0), [line[0], line[-1]])

    def test_rdp_keeps_corner(self):
        bent = [(-16.0, -49.0), (-16.0, -48.9), (-15.9, -48.9)]
        self.assertEqual(len(rdp(bent, 5.0)), 3)

    def test_sample_polyline_spacing(self):
        pts = sample_polyline([(-16.0, -49.0), (-16.0, -48.9)], 250.0)
        self.assertGreaterEqual(len(pts), 2)
        for a, b in zip(pts, pts[1:]):
            self.assertLess(haversine_m(a, b), 400.0)

    def test_limit_points_keeps_vertices_fills_only_long_gaps(self):
        # dois vértices ~1 km: nenhum ponto extra
        near = _limit_points([(-16.0, -49.0), (-16.0, -48.99)], 1500.0)
        self.assertEqual(len(near), 2)
        # dois vértices ~11 km: enche até <= 1.5 km
        far = _limit_points([(-16.0, -49.0), (-16.0, -48.9)], 1500.0)
        self.assertGreater(len(far), 5)
        for a, b in zip(far, far[1:]):
            self.assertLessEqual(haversine_m(a, b), 1600.0)


class Merge(unittest.TestCase):
    def test_official_wins_tie_when_first(self):
        osm = Camera(-16.0, -49.0, CameraKind.FIXED, None, "OSM", True)
        der = Camera(-16.0, -49.0, CameraKind.FIXED, 60, "DER-GO", True)
        self.assertEqual(merge_cameras([der], [osm])[0].source, "DER-GO")

    def test_section_outranks_fixed(self):
        a = Camera(-16.0, -49.0, CameraKind.FIXED, 80, "OSM", True)
        b = Camera(-16.0, -49.0, CameraKind.SECTION, None, "OSM", True)
        self.assertEqual(merge_cameras([a], [b])[0].kind, CameraKind.SECTION)

    def test_speed_radar_wins_over_red_light_at_the_same_point(self):
        # a CET-Rio lista um equipamento por função, com o mesmo endereço (logo, o mesmo ponto)
        red = Camera(-22.9, -43.2, CameraKind.RED_LIGHT, None, "RIO", True)
        speed = Camera(-22.9, -43.2, CameraKind.FIXED, 60, "RIO", True)
        for group in ([red, speed], [speed, red]):
            got = merge_cameras(group)
            self.assertEqual([(c.kind, c.limit_kmh) for c in got], [(CameraKind.FIXED, 60)])
        no_limit = Camera(-22.9, -43.2, CameraKind.FIXED, None, "RIO", True)
        self.assertEqual(merge_cameras([red, no_limit])[0].kind, CameraKind.FIXED)

    def test_the_one_that_works_wins_over_the_one_that_was_there(self):
        gone = Camera(-22.9, -43.2, CameraKind.FIXED, 60, "DER-SP", False)
        for on in (Camera(-22.9, -43.2, CameraKind.RED_LIGHT, None, "OSM", True),
                   Camera(-22.9, -43.2, CameraKind.FIXED, None, "OSM", True)):
            for got in (merge_cameras([gone], [on]), merge_cameras([on], [gone])):
                self.assertEqual([(c.kind, c.active, c.source) for c in got], [(on.kind, True, "OSM")])

    def test_two_limits_of_the_same_source_at_the_same_point_give_the_lowest(self):
        # ANTT: um equipamento por sentido, 100 num e 110 no outro, na mesma coordenada
        up = Camera(-23.0, -45.0, CameraKind.FIXED, 110, "ANTT", True, direction_deg=224)
        down = Camera(-23.0, -45.0, CameraKind.FIXED, 100, "ANTT", True, direction_deg=44)
        for group in ([up, down], [down, up]):
            got = merge_cameras(group)
            self.assertEqual([(c.limit_kmh, c.direction_deg) for c in got], [(100, None)])
        osm = Camera(-23.0, -45.0, CameraKind.FIXED, 80, "OSM", True)
        self.assertEqual(merge_cameras([up], [osm])[0].limit_kmh, 110)   # de fontes diferentes, vale a oficial

    def test_merge_limits_last_group_wins(self):
        a = Limit(-16.0, -49.0, 60, "OSM")
        b = Limit(-16.0, -49.0, 40, "CET-SP")
        self.assertEqual(merge_limits([a], [b])[0].limit_kmh, 40)


class Tiles(unittest.TestCase):
    def test_tile_roundtrip(self):
        t = tile_of(-16.68, -49.25)
        mnla, mnlo, mxla, mxlo = tile_bbox(*t)
        self.assertTrue(mnla <= -16.68 <= mxla and mnlo <= -49.25 <= mxlo)


class Pack(unittest.TestCase):
    """O pacote sai direto das listas da UF: nada gravado fora de packs/<UF>/, mesmo formato."""

    def test_pack_from_memory(self):
        import csv
        import json
        import os
        import tempfile
        from datakit.build_pack import build as build_pack
        from datakit.common import Struct

        cams = [Camera(-16.0, -49.0, CameraKind.FIXED, 60, "DER-GO", True, direction_deg=90),
                Camera(-16.0, -49.0, CameraKind.FIXED, None, "OSM", True),       # mesmo ponto: um só
                Camera(-16.1, -49.1, CameraKind.SECTION, 80, "OSM", True, end_lat=-16.2, end_lng=-49.1)]
        lims = [Limit(-16.0, -49.0, 60, "OSM"), Limit(-16.3, -49.3, 40, "OSM", True, 30)]
        structs = [Struct(-16.0, -49.0, -16.001, -49.0, "BRIDGE")] * 2
        with tempfile.TemporaryDirectory() as d:
            m = build_pack("GO", d, cams, lims, structs, sources=[{"name": "teste"}],
                           built_at="2026-09-30T00:00:00Z")
            self.assertEqual(os.listdir(d), ["GO"])
            self.assertEqual(sorted(os.listdir(os.path.join(d, "GO"))),
                             ["acidentes_moto.csv", "buracos.csv", "cameras_fiscalizacao.csv", "estruturas.csv", "limites.csv",
                              "limites_trechos.csv", "lombadas.csv", "manifesto.json", "pardal.sqlite", "pedagios.csv",
                              "pontos_atencao.csv", "radar_portatil.csv", "radares.csv"])
            # + lombadas (3), pedágios (4), radar portátil (5), buracos (6), acidentes com moto (8), pontos de atenção
            # (9), limites como trechos (10), câmeras de fiscalização (11), banco SQLite (12)
            with open(os.path.join(d, "GO", "radares.csv"), encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            with open(os.path.join(d, "GO", "manifesto.json"), encoding="utf-8") as f:
                on_disk = json.load(f)
        self.assertEqual(on_disk, m)
        self.assertEqual([(r["source"], r["direction_deg"]) for r in rows], [("OSM", ""), ("DER-GO", "90")])
        self.assertEqual(set(m), {"schema", "uf", "bbox", "built_at", "artifact_built_at", "sources",
                                  "tiles", "counts", "files", "sqlite"})
        self.assertEqual(m["counts"], {"cameras": 2, "cameras_with_limit": 2, "cameras_inactive": 0,
                                       "sections": 1, "red_lights": 0, "limits": 2, "structs": 1, "bumps": 0, "hazards": 0, "tolls": 0,
                                       "portable_radar": 0, "potholes": 0, "moto_accidents": 0, "limit_lines": 0,
                                       "enforcement_cameras": 0})
        self.assertEqual((m["schema"], m["artifact_built_at"], m["sources"]), (12, "2026-09-30T00:00:00Z",
                                                                             [{"name": "teste"}]))
        want = {tile_of(-16.0, -49.0), tile_of(-16.1, -49.1), tile_of(-16.3, -49.3)}
        self.assertEqual(m["tiles"], [list(t) for t in sorted(want)])


class Tags(unittest.TestCase):
    def test_zone_limit(self):
        # (típico, lado baixo)
        self.assertEqual(_zone_limit({"zone:maxspeed": "BR:urban"}), (60, 50))
        self.assertEqual(_zone_limit({"maxspeed:type": "BR:rural"}), (100, 80))
        self.assertEqual(_zone_limit({"source:maxspeed": "BR:motorway"}), (110, 110))
        self.assertIsNone(_zone_limit({"zone:maxspeed": "sign"}))
        self.assertIsNone(_zone_limit({}))

    def test_struct_kind(self):
        self.assertEqual(_struct_kind({"bridge": "yes"}), "BRIDGE")
        self.assertEqual(_struct_kind({"bridge": "viaduct"}), "BRIDGE")
        self.assertEqual(_struct_kind({"tunnel": "yes"}), "TUNNEL")
        self.assertIsNone(_struct_kind({"bridge": "no"}))
        self.assertIsNone(_struct_kind({}))


if __name__ == "__main__":
    unittest.main()
