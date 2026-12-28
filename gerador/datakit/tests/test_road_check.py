"""Conferência do radar de rodovia pela rodovia e pelo km que a fonte cita, e o que o DER-SP lista duas vezes (road_check.py).
Os radares com quilômetro e coordenada quebrados são linhas reais das listas do DER-SP, da ANTT e da PRF, e as vias, trechos do OSM
(novembro de 2026); os de números redondos são casos de borda.

    python -m unittest discover -s datakit/tests -t .
"""
import contextlib
import io
import os
import tempfile
import unittest

try:
    import osmium
    from osmium.osm.mutable import Node, Way
except ImportError:  # pragma: no cover
    osmium = None  # type: ignore[assignment]

from datakit import road_check
from datakit.common import Camera
from datakit.road_check import KmCheck, Places, RoadCheck

SP294, BR101 = ("SP", 294), ("BR", 101)

# a SP-294 do km 434 ao 440 (a via 1530407377 do OSM, com menos vértices), e pedaços das outras
WAY_294 = ({"highway": "motorway", "ref": "SP-294"}, [(-22.222624, -49.880533), (-22.215335, -49.847833), (-22.215236, -49.843533),
                                                      (-22.21631, -49.840203), (-22.218065, -49.837357), (-22.232762, -49.818115)])
WAY_225 = ({"highway": "motorway", "ref": "SP-225"}, [(-22.256118, -48.556579), (-22.256394, -48.55483)])
WAY_225_EAST = ({"highway": "motorway", "ref": "SP-225"}, [(-22.267185, -48.503464), (-22.267396, -48.501888), (-22.267583, -48.500497)])
WAY_150 = ({"highway": "motorway", "ref": "SP-150"}, [(-23.873532, -46.491578), (-23.873613, -46.492237), (-23.873639, -46.492415)])
RING = ({"highway": "motorway", "ref": "BR-101"}, [(-27.652358, -48.724224), (-27.652559, -48.72401), (-27.652703, -48.723846)])


def sp(road, km, side, lat, lng, **more):
    return Camera(lat, lng, source="DER-SP", heading_hint=side, road_km=(("SP", road), km), **more)


# a SP-294 (Marília) em cinco km da lista da Artesp, e o km 434 da do DER, que fica a 35 km dali
MARILIA = [sp(294, 434.0, "L", -22.232733, -49.818317), sp(294, 436.6, "O", -22.218442, -49.836547),
           sp(294, 438.35, "L", -22.216453, -49.852692), sp(294, 439.75, "L", -22.218825, -49.863353),
           sp(294, 440.2, "O", -22.220269, -49.870467)]
STRAY = sp(294, 434.0, "L", -22.135834, -49.49501)
# a SP-225 dentro de Jaú: o trecho urbano não tem o ref no OSM, e os km combinam entre si e com o 172,5, que está na rodovia
JAU = [sp(225, 180.05, "O", -22.275714, -48.564533), sp(225, 181.7, "O", -22.284036, -48.575583),
       sp(225, 182.28, "L", -22.287869, -48.577678)]
JAU_EAST = sp(225, 172.5, "L", -22.267547, -48.501772)


def gaps(cams, *ways):
    check = RoadCheck(road_check.spots(cams))
    for tags, pts in ways:
        check.way(tags, pts)
    return check.gaps()


def quiet(fn, *args):
    """(resultado, o que saiu no registro)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        return fn(*args), out.getvalue()


class Gap(unittest.TestCase):
    """A distância até a rodovia citada."""

    def test_only_the_road_that_the_source_cites_counts(self):
        good = MARILIA[0]
        at = (good.lat, good.lng, SP294)
        self.assertEqual(11, round(gaps([good], WAY_294)[at]))
        beside = ({"highway": "motorway", "ref": "SP-333"}, [(good.lat, good.lng), (good.lat, good.lng + 0.001)])
        self.assertEqual(11, round(gaps([good], beside, WAY_294)[at]))
        two = ({"highway": "motorway", "ref": "BR-153;SP-294"}, beside[1])          # as duas rodovias no mesmo trecho
        self.assertEqual(0, round(gaps([good], two, WAY_294)[at]))

    def test_beyond_the_reach_it_is_just_far(self):
        self.assertEqual({(STRAY.lat, STRAY.lng, SP294): float("inf")}, gaps([STRAY], WAY_294))

    def test_a_road_the_map_does_not_have_proves_nothing(self):
        self.assertEqual({}, gaps([STRAY], WAY_225, ({"highway": "primary"}, WAY_294[1])))
        self.assertIsNone(Places({}, [STRAY, *MARILIA]).gap(STRAY))
        self.assertFalse(Places({}, [STRAY, *MARILIA]).wrong(STRAY))

    @unittest.skipIf(osmium is None, "pyosmium não instalado")
    def test_measured_in_the_same_pass_of_the_extract(self):
        from datakit.sources import osm_pbf
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.osm.pbf")
            with osmium.SimpleWriter(path) as w:
                ways, nid = [], 1
                for tags, pts in (WAY_294, WAY_225):
                    ids = list(range(nid, nid + len(pts)))
                    nid += len(pts)
                    for i, (lat, lng) in zip(ids, pts):
                        w.add_node(Node(id=i, location=(lng, lat)))
                    ways.append((tags, ids))
                for i, (tags, ids) in enumerate(ways):
                    w.add_way(Way(id=100 + i, nodes=ids, tags=tags))
            check = RoadCheck(road_check.spots([MARILIA[0], STRAY, JAU[0]]))
            osm_pbf.load(path, roads=check)
        self.assertEqual([11, 2327, float("inf")], sorted(round(d) if d < 1e9 else d for d in check.gaps().values()))


class Neighbours(unittest.TestCase):
    """O km contra os vizinhos da mesma rodovia."""

    def test_two_radars_are_never_farther_apart_than_the_road_between_them(self):
        km = KmCheck([STRAY, *MARILIA])
        self.assertEqual((5, 5), km.against(STRAY))                    # a 35 km de um radar 2,6 km adiante, e do outro do mesmo km
        self.assertEqual((0, 4), KmCheck(MARILIA).against(MARILIA[0]))
        self.assertEqual((0, 2), KmCheck(JAU).against(JAU[0]))

    def test_a_near_neighbour_confirms_the_place(self):
        km = KmCheck(MARILIA)
        self.assertEqual((True, False), (km.confirmed(MARILIA[0]), km.confirmed(STRAY)))
        # a mesma coordenada digitada para outro km: a reta até o vizinho é curta demais (a SP-304 do DER, km 275)
        copied, others = sp(304, 275.0, "O", -22.403338, -48.462182), [sp(304, 277.74, "O", -22.402511, -48.459378),
                                                                       sp(304, 278.13, None, -22.403727, -48.463478)]
        self.assertEqual((0, 2), KmCheck(others).against(copied))
        self.assertIs(False, KmCheck(others).confirmed(copied))
        self.assertIs(True, KmCheck(others).confirmed(sp(304, 275.0, "O", -22.39475, -48.433069)))        # a posição da Artesp
        self.assertIsNone(KmCheck(MARILIA).confirmed(sp(294, 460.0, "O", -22.2, -50.0)))                  # nenhum a até 12 km

    def test_another_road_or_a_far_km_is_not_a_neighbour(self):
        here = sp(333, 434.0, "L", -22.232733, -49.818317)
        far = sp(294, 600.0, "L", -21.6, -51.0)
        self.assertEqual((0, 0), KmCheck([here, far, *MARILIA]).against(here))
        self.assertEqual((0, 4), KmCheck([far, *MARILIA]).against(MARILIA[0]))
        self.assertEqual((0, 0), KmCheck(MARILIA).against(Camera(-22.2, -49.8, source="DER-SP")))


class Wrong(unittest.TestCase):
    """Fora do lugar: longe da rodovia citada E desmentido por um vizinho de km."""

    def test_far_from_the_road_and_against_its_neighbours(self):
        cams = [STRAY, *MARILIA]
        places = Places(gaps(cams, WAY_294), cams)
        self.assertEqual([True] + [False] * 5, [places.wrong(c) for c in cams])

    def test_far_from_the_tagged_road_but_right_by_the_km(self):
        """Jaú: o OSM só tem o ref a 2,3 km dali. Nenhum vizinho desmente: os radares ficam."""
        cams = [*JAU, JAU_EAST]
        places = Places(gaps(cams, WAY_225, WAY_225_EAST), cams)
        self.assertEqual([2327, 15], [round(places.gap(c)) for c in (JAU[0], JAU_EAST)])
        self.assertFalse(any(map(places.wrong, cams)))

    def test_a_misplaced_neighbour_is_no_witness(self):
        """Um km digitado errado na mesma rodovia desmentiria os de Jaú, que estão certos: só vale o vizinho que está na dele."""
        typo = sp(225, 185.0, "L", -21.9, -49.4)
        cams = [*JAU, JAU_EAST, typo]
        places = Places(gaps(cams, WAY_225, WAY_225_EAST), cams)
        self.assertGreater(KmCheck(cams).against(JAU[0])[0], 0)
        self.assertEqual([False] * 4 + [True], [places.wrong(c) for c in cams])

    def test_on_the_road_with_a_km_of_its_own(self):
        """O Contorno de Florianópolis é BR-101 com km próprio: os radares de Joinville desmentem, mas ele está na rodovia."""
        ring = Camera(-27.65256, -48.724, source="ANTT", road_km=(BR101, 40.94))
        joinville = [Camera(-26.315402, -48.873726, source="ANTT", road_km=(BR101, 40.9)),
                     Camera(-26.3802, -48.8516, source="ANTT", road_km=(BR101, 48.77))]
        places = Places({**gaps([ring], RING), **{(c.lat, c.lng, BR101): 9.0 for c in joinville}}, [ring, *joinville])
        self.assertEqual((2, 2), places.km.against(ring))              # os dois, um deles no mesmo km 40,9
        self.assertFalse(places.wrong(ring))

    def test_the_same_km_on_the_road_is_a_witness(self):
        """SP-257, km 4,95: nenhum outro radar da rodovia está a até 60 km, mas a Artesp tem o mesmo radar, na rodovia."""
        artesp, der = sp(257, 4.95, "S", -21.726456, -48.10129), sp(257, 4.95, "S", -21.43595, -48.607)
        places = Places({(artesp.lat, artesp.lng, ("SP", 257)): 314.0, (der.lat, der.lng, ("SP", 257)): float("inf")}, [artesp, der])
        self.assertEqual([False, True], [places.wrong(artesp), places.wrong(der)])

    def test_drop_takes_out_the_wrong_one_and_says_it(self):
        same_point = Camera(STRAY.lat, STRAY.lng, source="OSM")
        other_source = Camera(STRAY.lat, STRAY.lng, source="DNIT", road_km=STRAY.road_km)     # o DNIT fica fora da conferência
        cams = [STRAY, *MARILIA, same_point, other_source]
        got, log = quiet(road_check.drop, "SP", cams, Places(gaps(cams, WAY_294), cams))
        self.assertEqual([*MARILIA, same_point, other_source], got)
        self.assertIn("SP: radar de DER-SP em -22.135834,-49.495010 (SP-294 km 434,000) fica a mais de 5 km da rodovia", log)
        got, log = quiet(road_check.drop, "SP", cams, Places({}, cams))
        self.assertEqual((cams, ""), (got, log))


class TwoLists(unittest.TestCase):
    """O radar que a Artesp e o DER listam vira um só, na posição que se sustenta."""

    def join(self, cams, *ways, audit=None):
        return road_check.join_lists(cams, Places(gaps(cams, *ways), cams), audit)

    def test_the_position_on_the_road_wins_over_the_misplaced_one(self):
        audit = []
        got, n = self.join([*MARILIA, STRAY], WAY_294, audit=audit)
        self.assertEqual((MARILIA, 1), (got, n))
        self.assertEqual([("same_km", 34989)], [(a["rule"], round(a["dist_m"])) for a in audit])

    def test_on_the_road_but_at_the_place_of_another_km(self):
        """SP-304, km 275: o DER repete ali, nos dois sentidos, o lugar do km 278, e as duas posições estão na rodovia."""
        way = ({"ref": "SP-304"}, [(-22.39475, -48.433069), (-22.403338, -48.462182), (-22.403727, -48.463478)])
        cams = [sp(304, 275.0, side, lat, lng) for lat, lng in ((-22.39475, -48.433069), (-22.403338, -48.462182)) for side in "LO"]
        others = [sp(304, 277.74, "O", -22.402511, -48.459378), sp(304, 278.13, None, -22.403727, -48.463478)]
        got, n = self.join([*cams, *others], way)
        self.assertEqual((2, [-22.39475, -22.39475]), (n, [c.lat for c in got[:2]]))

    def test_both_on_the_road_and_near_a_neighbour(self):
        """SP-99, km 76,9: o DER repete o lugar do 82,1. As duas posições estão na rodovia e têm um vizinho a uma distância possível
        (o km 73,94): decide quantos vizinhos cada uma deixa perto ou longe demais."""
        artesp, der = sp(99, 76.9, "S", -23.601099, -45.449664), sp(99, 76.9, "S", -23.615692, -45.431044)
        others = [sp(99, 70.94, "S", -23.586933, -45.447461), sp(99, 73.94, "S", -23.589744, -45.439864),
                  sp(99, 81.7, "N", -23.61241, -45.43056), sp(99, 82.1, "S", -23.616198, -45.431274)]
        km = KmCheck(others)
        self.assertEqual([(True, 0), (True, 2)], [(km.confirmed(c), km.misfits(c)) for c in (artesp, der)])
        got, _ = self.join([artesp, *others, der])
        self.assertEqual((artesp.lat, artesp.lng), (got[0].lat, got[0].lng))

    def test_the_hand_correction_follows_the_radar_to_its_place(self):
        """O DER diz 60 no km 275 da SP-304, o medidor do Inmetro, 100, e o estudo técnico, 100: a correção à mão (correcoes.csv)
        tem de achar o radar onde ele passou a sair, senão ele fica sem limite."""
        from datakit import corrections, inmetro_status
        from datakit.common import merge_cameras
        from datakit.common.lrs import SnvRoutes
        cams = [sp(304, 275.0, "O", -22.39475, -48.433069), sp(304, 275.0, "L", -22.39475, -48.433069),
                sp(304, 275.0, "L", -22.403338, -48.462182, limit_kmh=60, heavy_kmh=60),
                sp(304, 275.0, "O", -22.403338, -48.462182, limit_kmh=60, heavy_kmh=60),
                sp(304, 277.74, "O", -22.402511, -48.459378, limit_kmh=60, heavy_kmh=60)]
        got, _ = self.join(cams)
        got, _ = quiet(inmetro_status.apply, merge_cameras(got), "SP", {(("SP", 304), "SP"): [(275.0, True, 100)]}, SnvRoutes({}), {})[0]
        self.assertEqual({-22.39475: None, -22.402511: 60}, {c.lat: c.limit_kmh for c in got})
        fixes = [f for f in corrections.load() if "SP-304 km 275" in f.reason]
        fixed, applied, lapsed = corrections.apply(got, fixes)
        self.assertEqual(({-22.39475: 100, -22.402511: 60}, 1, []), ({c.lat: c.limit_kmh for c in fixed}, len(applied), lapsed))

    def test_near_each_other_the_one_beside_the_road(self):
        artesp, der = sp(150, 41.52, "S", -23.873618, -46.492042), sp(150, 41.52, "S", -23.87, -46.49)   # duas casas decimais
        got, _ = self.join([artesp, der], WAY_150)
        self.assertEqual([(-23.873618, -46.492042)], [(c.lat, c.lng) for c in got])

    def test_both_beside_the_road_the_last_list(self):
        artesp, der = MARILIA[0], sp(294, 434.0, "L", -22.23243, -49.818686)
        got, _ = self.join([artesp, der], WAY_294)
        self.assertEqual([(der.lat, der.lng)], [(c.lat, c.lng) for c in got])

    def test_without_the_road_on_the_map_the_neighbours_decide(self):
        got, _ = self.join([STRAY, *MARILIA])
        self.assertEqual({(c.lat, c.lng) for c in MARILIA}, {(c.lat, c.lng) for c in got})

    def test_the_two_sides_of_a_km_are_two_radars(self):
        cams = [sp(225, 199.4, side, lat, lng) for side, lat, lng in (
            ("L", -22.318317, -48.728064), ("O", -22.318317, -48.728064), ("O", -22.318626, -48.725655), ("L", -22.317976, -48.725306))]
        got, n = self.join(cams)
        self.assertEqual((["L", "O"], 2), ([c.heading_hint for c in got], n))

    def test_a_row_without_side_is_the_same_radar(self):
        """A Artesp diz um sentido e o DER não diz: um radar só, que avisa nos dois."""
        artesp = sp(304, 278.13, "L", -22.402583, -48.459744, direction_deg=85)
        der = sp(304, 278.13, None, -22.403727, -48.463478)
        got, n = self.join([artesp, der])
        self.assertEqual(([(None, None, der.lat, der.lng)], 1),
                         ([(c.heading_hint, c.direction_deg, c.lat, c.lng) for c in got], n))

    def test_a_row_without_side_lends_its_position_to_both(self):
        """SP-284, km 474,45: a Artesp dá os dois sentidos, um deles a 69 km dali, e o DER dá a linha sem sentido, no lugar certo."""
        east, west = sp(284, 474.45, "L", -22.178186, -49.972558), sp(284, 474.45, "O", -22.439546, -50.585434)
        der, near = sp(284, 474.45, None, -22.440408, -50.585102), sp(284, 475.96, "L", -22.427744, -50.589786)
        got, n = self.join([east, west, near, der])
        self.assertEqual(1, n)
        self.assertEqual([("L", der.lat), ("O", der.lat), ("L", near.lat)], [(c.heading_hint, c.lat) for c in got])

    def test_the_limit_comes_from_whoever_has_it(self):
        artesp = sp(294, 434.0, "L", -22.232733, -49.818317)
        der = sp(294, 434.0, "L", -22.135834, -49.49501, limit_kmh=110, heavy_kmh=90, direction_deg=10)
        got, _ = self.join([artesp, der, *MARILIA[1:]], WAY_294)
        self.assertEqual((artesp.lat, 110, 90), (got[0].lat, got[0].limit_kmh, got[0].heavy_kmh))
        self.assertIsNone(got[0].direction_deg)                    # o rumo é o da pista de onde o DER o pôs, a 35 km dali
        beside = sp(294, 434.0, "L", -22.2325, -49.8186, direction_deg=235)
        self.assertEqual([235], [c.direction_deg for c in self.join([beside, artesp], WAY_294)[0]])

    def test_almost_the_same_km_only_when_near(self):
        a = sp(330, 292.0, "S", -21.30, -47.60)
        near, far = sp(330, 292.1, "S", -21.301, -47.60), sp(330, 292.1, "S", -21.305, -47.60)   # 111 m e 556 m
        self.assertEqual(1, len(self.join([a, near])[0]))
        self.assertEqual(2, len(self.join([a, far])[0]))
        self.assertEqual(2, len(self.join([a, sp(330, 292.4, "S", -21.30, -47.60)])[0]))

    def test_two_sides_a_few_metres_apart_in_two_lists(self):
        """SP-257, km 4,9 Norte e 4,95 Sul: os dois da Artesp estão a 26 m, e os do DER, a 61 km dali. São dois radares."""
        cams = [sp(257, 4.9, "N", -21.726456, -48.10104), sp(257, 4.95, "S", -21.726456, -48.10129),
                sp(257, 4.9, "N", -21.4357, -48.6068), sp(257, 4.95, "S", -21.43595, -48.607)]
        places = Places({(c.lat, c.lng, ("SP", 257)): gap for c, gap in zip(cams, (312.0, 314.0, float("inf"), float("inf")))}, cams)
        self.assertEqual((cams[:2], 2), road_check.join_lists(cams, places))

    def test_a_row_of_radars_does_not_chain_into_one(self):
        """Quatro radares a cada 100 m: o quarto está a 300 m do primeiro, e nenhum tem o km do vizinho."""
        cams = [sp(330, 292 + i / 10, "S", -21.30 - i * 0.0009, -47.60) for i in range(4)]
        self.assertEqual(2, len(self.join(cams)[0]))

    def test_what_is_not_the_same_radar_stays(self):
        a = sp(330, 292.0, "S", -21.30, -47.60)
        for other in (sp(333, 292.0, "S", -21.30, -47.60), sp(330, 292.0, "S", -21.30, -47.60, active=False),
                      Camera(-21.30, -47.60, source="DER-SP"), Camera(-21.30, -47.60, source="DNIT", road_km=a.road_km)):
            self.assertEqual(([a, other], 0), self.join([a, other]))


if __name__ == "__main__":
    unittest.main()
