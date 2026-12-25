"""Conferência da coordenada pela rua que a fonte cita (street_check.py). Os pontos são linhas reais das listas de Santo André
e de São Luís, e as vias, trechos do OSM das duas cidades (novembro de 2026).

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

from datakit import street_check
from datakit.common import Camera, EnforcementCamera
from datakit.common.address import cited_streets, same_street, street_key
from datakit.street_check import StreetCheck

ESTADOS = ({"highway": "trunk", "name": "Avenida dos Estados", "maxspeed": "60"},
           [(-23.65009, -46.523729), (-23.652004, -46.521203), (-23.652547, -46.519928), (-23.6521, -46.5162)])
ESTADOS_EAST = ({"highway": "trunk", "name": "Avenida dos Estados"}, [(-23.648415, -46.489005), (-23.649725, -46.490124)])
ORATORIO = ({"highway": "primary", "name": "Rua Oratório"}, [(-23.625373, -46.498692), (-23.62582, -46.50124)])
DARDANELOS = ({"highway": "residential", "name": "Rua Dardanelos"}, [(-23.632478, -46.499342), (-23.626142, -46.50116)])
FREITAS = ({"highway": "residential", "name": "Rua Plínio Dionísio de Freitas"}, [(-23.6236, -46.5013), (-23.6231, -46.5009)])
PIRELLI = ({"highway": "trunk", "name": "Rua Giovanni Battista Pirelli"}, [(-23.664783, -46.499902), (-23.665495, -46.498714)])
AVAMILENO = ({"highway": "trunk", "name": "Viaduto Salvador Avamileno"}, [(-23.65927, -46.498291), (-23.661601, -46.497384)])
RIBAMAR = ({"highway": "primary", "name": "Estrada de São José de Ribamar"}, [(-2.5529, -44.2194), (-2.553014, -44.220124)])
GUAJAJARAS = ({"highway": "primary", "name": "Avenida Guajajaras"}, [(-2.5544, -44.2213), (-2.5569, -44.2233)])

ITATINGA = (-23.6521, -46.516166, "AV. DOS ESTADOS, 45 METROS APÓS A RUA ITATINGA, SENTIDO MAUÁ/S.A")
TELAVIVE = (-23.682143, -46.539697, "AV. DOS ESTADOS, 90 METROS APÓS RUA TELAVIVE SENT. SCS/S.A")
SENNA = (-23.641749, -46.493093, "AV. DOS ESTADOS X AV. AYRTON SENNA DA SILVA SENT. B/C")
ORATORIO_4037 = (-23.6258, -46.501222, "RUA ORATÓRIO, ALT. Nº 4.037 SENT. B/C")
ORATORIO_DARDANELOS = (-23.623618, -46.501288, "RUA ORATÓRIO X RUA DARDANELOS, SENTIDO C/B")
PIRELLI_ACESSO = (-23.6656, -46.498461, "RUA GIOVANNI B. PIRELLI X ROT. ACESSO VIAD. SALVADOR AVAMILENO SENT. C/B")
FORQUILHA = (-2.55255, -44.219853, "Av. Guajajaras x Estrada de Ribamar")


def camera(spot):
    lat, lng, local = spot
    return Camera(lat, lng, source="SANTO-ANDRE", streets=cited_streets(local))


def misplaced(spots, ways):
    """Os locais fora do lugar, com a distância arredondada, pelas vias dadas."""
    check = StreetCheck(street_check.cited(map(camera, spots)))
    for tags, pts in ways:
        check.way(tags, pts)
    by_point = {(s[0], s[1]): s[2] for s in spots}
    return {by_point[p[:2]]: round(d) for p, d in check.misplaced().items()}


class CitedStreets(unittest.TestCase):
    def test_the_streets_of_the_place(self):
        for text, want in (
                ("AV. DOS ESTADOS. Nº 1211, SENTIDO SA/SCS", ("DOS ESTADOS",)),
                ("AV. DOS ESTADOS, 90 METROS APÓS RUA TELAVIVE SENT. SCS/S.A", ("DOS ESTADOS",)),
                ("AV. CESÁRIO BASTOS, ALT. N.º 217 (OPOSTO), SENTIDO CENTRO/BAIRRO", ("CESARIO BASTOS",)),
                ("RUA GUAPIRA ALT. DO Nº 68 SENT. B/C", ("GUAPIRA",)),
                ("AV. DOS ESTADOS X RUA SÃO JOSÉ - SENTIDO SANTO ANDRÉ/SCS", ("DOS ESTADOS", "SAO JOSE")),
                ("RUA ADELINO FONTOURA X AV. QUEIRÓS FILHO SENT.B/C", ("ADELINO FONTOURA", "QUEIROS FILHO")),
                ("Avenida Guajajaras Nº 416, Em frente ao Centro Elétrico - Sentido C/B,", ("GUAJAJARAS",)),
                ("Av. Jerônimo de Albuquerque( Em frente o terminal de integração)", ("JERONIMO DE ALBUQUERQUE",)),
                ("Avenida Colares Moreira x Rua Monção (Em frente Banco do Brasil)", ("COLARES MOREIRA", "MONCAO")),
                ("", ())):
            self.assertEqual(cited_streets(text), want, text)

    def test_the_same_street_written_in_two_ways(self):
        for a, b in (("BARAO DO RIO BRANCO", "RIO BRANCO"), ("PRESIDENTE JUSCELINO KUBITSCHEK", "JUSCELINO KUBITSCHECK"),
                     ("ENGENHEIRO GENTIL FORN", "GENTIL FORN"), ("GARCIA RODRIGUES PAES", street_key("AV. GARCIA R. PAES")),
                     ("ENGENHEIRO JOSE CARLOS MORAES SARMENTO", "ENGENHEIRO JOSE CARLOS DE MORAES SARMENTO"),
                     ("HATSUEY MONTOMURA", "HATSUEY MOTOMURA"), ("MONCOES", "DAS MONCOES"), ("CESARIO BASTOS", "DOUTOR CESARIO BASTOS"),
                     ("GIOVANNI B PIRELLI", "GIOVANNI BATTISTA PIRELLI"), ("PROFESSOR M MEIRELES", "PROFESSOR MARIO MEIRELES")):
            self.assertTrue(same_street(a, b) and same_street(b, a), (a, b))
        for a, b in (("BARAO DO RIO BRANCO", "BRASIL"), ("PRESIDENTE ITAMAR FRANCO", "PRESIDENTE JUSCELINO KUBITSCHEK"),
                     ("BARAO DO RIO BRANCO", "BARAO DO RIO NEGRO"), ("DOM PEDRO I", "DOM PEDRO II"), ("BRASIL", "B"), ("BRASIL", "")):
            self.assertFalse(same_street(a, b) or same_street(b, a), (a, b))
        self.assertFalse(same_street("BRASIL", "BRASIL MD"))
        self.assertTrue(same_street("BRASIL", "BRASIL MD", skip=("MD", "ME")))


class Misplaced(unittest.TestCase):
    def test_a_point_far_from_its_street_is_wrong(self):
        """Dentro da cidade, mas noutro bairro: a Av. dos Estados na Rua Piramboia e na Rua Ilíria."""
        got = misplaced([ITATINGA, TELAVIVE, SENNA], [ESTADOS, ESTADOS_EAST])
        self.assertEqual(got, {TELAVIVE[2]: 3844, SENNA[2]: 850})

    def test_a_crossing_needs_one_of_the_two_streets(self):
        """Na Forquilha o OSM desenha a Guajajaras só a 250 m do ponto, e a estrada que ela cruza passa ao lado: vale. Na Rua
        Oratório nenhuma das duas passa perto."""
        self.assertEqual(misplaced([FORQUILHA], [GUAJAJARAS, RIBAMAR]), {})
        self.assertEqual(list(misplaced([FORQUILHA], [GUAJAJARAS])), [FORQUILHA[2]])
        self.assertEqual(misplaced([ORATORIO_4037, ORATORIO_DARDANELOS], [ORATORIO, DARDANELOS, FREITAS]), {ORATORIO_DARDANELOS[2]: 241})

    def test_a_street_the_map_does_not_have_proves_nothing(self):
        """Sem a rua do radar no OSM não há o que conferir, mesmo com a outra do cruzamento longe; e a de mesmo nome a mais de
        10 km é a de outra cidade."""
        self.assertEqual(misplaced([PIRELLI_ACESSO], [AVAMILENO]), {})
        self.assertEqual(misplaced([PIRELLI_ACESSO], [AVAMILENO, PIRELLI]), {})
        self.assertEqual(misplaced([TELAVIVE], [({"name": "Avenida dos Estados"}, [(-23.55, -46.60), (-23.551, -46.60)])]), {})
        self.assertEqual(misplaced([], [ESTADOS]), {})

    def test_the_other_names_of_the_street_count(self):
        for tag, name in (("alt_name", "Avenida dos Estados"), ("old_name", "Rua Um;Avenida dos Estados"), ("official_name", "Av. dos Estados")):
            here = ({"name": "Avenida Industrial", tag: name}, [(-23.6821, -46.5397), (-23.6822, -46.5398)])
            self.assertEqual(misplaced([TELAVIVE], [ESTADOS, here]), {}, tag)

    def test_drop_keeps_the_rest_and_says_which(self):
        good, bad = camera(ITATINGA), camera(TELAVIVE)
        other = EnforcementCamera(bad.lat, bad.lng, "STOP_ON_CROSSWALK", "SANTO-ANDRE:CAM", streets=bad.streets)
        unnamed = Camera(bad.lat, bad.lng, source="OSM")          # no mesmo ponto, mas a fonte não cita rua
        wrong = {(bad.lat, bad.lng, bad.streets): 3842.0}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(street_check.drop("SP", [good, bad, unnamed], wrong), [good, unnamed])
            self.assertEqual(street_check.drop("SP", [other], wrong), [])
            self.assertEqual(street_check.drop("SP", [good, bad], {}), [good, bad])
        self.assertIn("SANTO-ANDRE em -23.682143,-46.539697 fica a 3842 m da rua que a fonte cita (DOS ESTADOS)", out.getvalue())

    @unittest.skipIf(osmium is None, "pyosmium não instalado")
    def test_reads_the_streets_in_the_same_pass_of_the_extract(self):
        from datakit.sources import osm_pbf
        path_way = ({"highway": "footway", "name": "Avenida dos Estados"}, [(-23.6821, -46.5397), (-23.6822, -46.5398)])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.osm.pbf")
            with osmium.SimpleWriter(path) as w:
                nid, ways = 1, []
                for tags, pts in (ESTADOS, ESTADOS_EAST, path_way):
                    ids = []
                    for lat, lng in pts:
                        w.add_node(Node(id=nid, location=(lng, lat)))
                        ids.append(nid)
                        nid += 1
                    ways.append((tags, ids))
                for i, (tags, ids) in enumerate(ways):
                    w.add_way(Way(id=100 + i, nodes=ids, tags=tags))
            check = StreetCheck(street_check.cited(map(camera, (ITATINGA, TELAVIVE, SENNA))))
            _, lims, _ = osm_pbf.load(path, streets=check)
        self.assertTrue(lims)
        self.assertEqual(sorted((lat, lng) for lat, lng, _ in check.misplaced()), sorted((TELAVIVE[:2], SENNA[:2])))


if __name__ == "__main__":
    unittest.main()
