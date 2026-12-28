"""Radares do OSM: o nó sozinho e as relações type=enforcement (wiki do OSM, Relation:enforcement). O radar fica no
aparelho (`device`); `from` é a placa de aviso, antes dele, e `to`, onde a fiscalização acaba."""
import os
import tempfile
import unittest

try:
    import osmium
    from osmium.osm.mutable import Node, Relation
except ImportError:  # pragma: no cover
    osmium = None  # type: ignore[assignment]

SIGN, DEVICE, END = 1, 2, 3                          # a placa, o aparelho ~270 m depois e o fim da fiscalização
AT = {SIGN: (-28.3000, -52.7800), DEVICE: (-28.3024, -52.7800), END: (-28.3026, -52.7800), 4: (-28.5, -52.5)}
CAMERA = {"highway": "speed_camera"}


def _load(tags, rels):
    """tags: {nó: tags}; rels: [(tags da relação, [(papel, nó)])] -> os radares do osm_pbf.load."""
    from datakit.sources import osm_pbf
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "t.osm.pbf")
        with osmium.SimpleWriter(path) as w:
            for nid, (lat, lng) in AT.items():
                w.add_node(Node(id=nid, location=(lng, lat), tags=tags.get(nid, {})))
            for i, (t, members) in enumerate(rels):
                w.add_relation(Relation(id=100 + i, tags={"type": "enforcement", **t},
                                        members=[("n", nid, role) for role, nid in members]))
        return osm_pbf.load(path)[0]


def _seen(cams):
    """[(nó em que o radar está, tipo, limite)]"""
    where = {at: nid for nid, at in AT.items()}
    return [(where[(round(c.lat, 6), round(c.lng, 6))], c.kind.value, c.limit_kmh) for c in cams]


ALL = [("from", SIGN), ("device", DEVICE), ("to", END)]


@unittest.skipIf(osmium is None, "pyosmium não instalado")
class Relations(unittest.TestCase):
    def test_a_speed_relation_is_one_fixed_radar_at_the_device(self):
        # como estão quase todas do Brasil: o nó do aparelho é o radar, e a placa e o fim são marcadores sem tag
        cams = _load({DEVICE: CAMERA}, [({"enforcement": "maxspeed", "maxspeed": "60"}, ALL)])
        self.assertEqual(_seen(cams), [(DEVICE, "FIXED", 60)])
        self.assertIsNone(cams[0].end_lat)

    def test_the_limit_of_the_node_wins_over_the_one_of_the_relation(self):
        cams = _load({DEVICE: {**CAMERA, "maxspeed": "40"}}, [({"enforcement": "maxspeed", "maxspeed": "60"}, ALL)])
        self.assertEqual(_seen(cams), [(DEVICE, "FIXED", 40)])

    def test_a_device_without_a_tag_still_becomes_a_radar(self):
        cams = _load({}, [({"enforcement": "maxspeed", "maxspeed": "60"}, ALL)])
        self.assertEqual(_seen(cams), [(DEVICE, "FIXED", 60)])
        self.assertEqual(cams[0].source_ref, ("OSM", f"node/{DEVICE}"))

    def test_without_a_device_the_radar_is_where_the_enforcement_ends(self):
        rel = {"enforcement": "maxspeed", "maxspeed": "60"}
        self.assertEqual(_seen(_load({}, [(rel, [("from", SIGN), ("to", END)])])), [(END, "FIXED", 60)])
        self.assertEqual(_seen(_load({}, [(rel, [("from", SIGN)])])), [(SIGN, "FIXED", 60)])

    def test_the_tagged_end_is_the_radar_when_the_device_is_not(self):
        cams = _load({SIGN: CAMERA}, [({"enforcement": "maxspeed", "maxspeed": "60"}, ALL)])
        self.assertEqual(_seen(cams), [(SIGN, "FIXED", 60)])

    def test_speed_and_red_light_on_the_same_device_is_a_speed_radar(self):
        for order in ((0, 1), (1, 0)):
            rels = [({"enforcement": "maxspeed", "maxspeed": "50"}, ALL), ({"enforcement": "traffic_signals"}, ALL)]
            cams = _load({DEVICE: CAMERA}, [rels[i] for i in order])
            self.assertEqual(_seen(cams), [(DEVICE, "FIXED", 50)])
        cams = _load({}, [({"enforcement": "maxspeed;traffic_signals", "maxspeed": "50"}, ALL)])
        self.assertEqual(_seen(cams), [(DEVICE, "FIXED", 50)])

    def test_red_light_alone(self):
        only = [({"enforcement": "traffic_signals"}, ALL)]
        self.assertEqual(_seen(_load({DEVICE: CAMERA}, only)), [(DEVICE, "RED_LIGHT", None)])
        self.assertEqual(_seen(_load({DEVICE: {"highway": "traffic_signals"}}, only)), [(DEVICE, "RED_LIGHT", None)])
        # o nó de radar que já traz um limite mede velocidade também
        self.assertEqual(_seen(_load({DEVICE: {**CAMERA, "maxspeed": "50"}}, only)), [(DEVICE, "FIXED", 50)])

    def test_each_device_of_the_relation_is_a_radar(self):
        cams = _load({DEVICE: CAMERA}, [({"enforcement": "maxspeed", "maxspeed": "60"}, [*ALL, ("device", 4)])])
        self.assertEqual(sorted(_seen(cams)), [(DEVICE, "FIXED", 60), (4, "FIXED", 60)])

    def test_only_average_speed_is_a_section(self):
        cams = _load({}, [({"enforcement": "average_speed", "maxspeed": "80"}, [("from", SIGN), ("to", 4)])])
        self.assertEqual(_seen(cams), [(SIGN, "SECTION", 80)])
        self.assertAlmostEqual(cams[0].end_lat, AT[4][0], places=6)
        self.assertAlmostEqual(cams[0].end_lng, AT[4][1], places=6)

    def test_other_enforcement_and_removed_devices_are_not_radars(self):
        self.assertEqual(_load({DEVICE: {"man_made": "surveillance"}}, [({"enforcement": "access"}, ALL)]), [])
        self.assertEqual(_load({DEVICE: {"disused:highway": "speed_camera", "maxspeed": "60"}},
                               [({"enforcement": "maxspeed", "maxspeed": "60"}, ALL)]), [])
        self.assertEqual(_load({}, [({"type": "disused:enforcement", "enforcement": "maxspeed"}, ALL)]), [])


@unittest.skipIf(osmium is None, "pyosmium não instalado")
class Nodes(unittest.TestCase):
    def _one(self, **tags):
        return [(c.kind.value, c.limit_kmh) for c in _load({DEVICE: tags}, [])]

    def test_kind_of_a_node(self):
        self.assertEqual(self._one(highway="speed_camera", maxspeed="60"), [("FIXED", 60)])
        self.assertEqual(self._one(highway="speed_camera", enforcement="average_speed"), [("SECTION", None)])
        self.assertEqual(self._one(highway="traffic_signals", enforcement="traffic_signals"), [("RED_LIGHT", None)])
        self.assertEqual(self._one(highway="speed_camera", enforcement="red_light_camera"), [("RED_LIGHT", None)])
        self.assertEqual(self._one(enforcement="red_light_camera;pedestrian_crossing"), [("RED_LIGHT", None)])
        # com o limite no nó de radar, mede velocidade também
        self.assertEqual(self._one(highway="speed_camera", enforcement="red_light_camera", maxspeed="50"), [("FIXED", 50)])

    def test_a_node_that_checks_something_else_is_not_a_radar(self):
        for what in ("maxheight", "maxweight", "access", "toll", "mindistance"):
            self.assertEqual(self._one(enforcement=what), [], what)


if __name__ == "__main__":
    unittest.main()
