"""Endereços do Inmetro localizados pelo cadastro de endereços do IBGE (CNEFE) e juntados aos radares.

    python -m unittest discover -s datakit/tests -t .     # de dentro de gerador/
"""
import os
import tempfile
import unittest
import zipfile
from unittest import mock

from datakit import failures, inmetro_addresses
from datakit.common import Camera, CameraKind, haversine_m
from datakit.common.address import (
    after_street, crossing_types, parse_crossing, parse_door, parse_number, street_key, street_type,
)
from datakit.sources import _http, cnefe
from datakit.sources.inmetro import Meter

HEADER = ("COD_UNICO_ENDERECO;DSC_LOCALIDADE;NOM_TIPO_SEGLOGR;NOM_TITULO_SEGLOGR;NOM_SEGLOGR;NUM_ENDERECO;"
          "LATITUDE;LONGITUDE;NV_GEO_COORD")


def _zip(folder, name, rows):
    """Um .zip do CNEFE de mentira: rows = (tipo, título, nome, número, lat, lng, nível[, bairro])."""
    path = os.path.join(folder, name)
    body = "\n".join([HEADER, *(";".join(map(str, ("1", *(r[7:] or [""]), *r[:7]))) for r in rows)]) + "\n"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(name.replace(".zip", ".csv"), body)
    return path


def _meter(city, local, limit=60, valid=True, fixed=True, road=None, uf="PB"):
    return Meter(uf=uf, municipality=city, local=local, fixed=fixed, valid=valid, road=road, km=None, limit_kmh=limit)


# Uma avenida leste-oeste (números crescem para leste, 10 m por número) e uma rua norte-sul que a
# cruza na altura do número 200 da avenida. 0,0001° de longitude ~ 11 m perto do Equador.
AVENUE = [("AVENIDA", "", "CABO BRANCO", n, -7.1000, -34.8000 + n * 0.00001, 1) for n in range(100, 301, 10)]
STREET = [("RUA", "MAJOR", "CABOCLO", n, -7.1000 + (n - 50) * 0.00001, -34.7980, 1) for n in range(10, 91, 10)]


class Addresses(unittest.TestCase):
    def test_street_key_ignores_type_accents_and_abbreviations(self):
        self.assertEqual(street_key("AV. PROF. João Antônio"), street_key("AVENIDA PROFESSOR JOAO ANTONIO"))
        self.assertEqual(street_key("R. Cel. Gonzaga"), "CORONEL GONZAGA")

    def test_street_and_number(self):
        self.assertEqual(parse_number("AV. CABO BRANCO, Nº 2300"), ("CABO BRANCO", 2300))
        self.assertEqual(parse_number("ANEL RODOVIÁRIO CELSO MELLO AZEVEDO, N° 1.480"),
                         ("ANEL RODOVIARIO CELSO MELLO AZEVEDO", 1480))
        self.assertEqual(parse_number("ALAMEDA DOS NHAMBIQUARAS (BAIRRO/CENTRO), NUMERO 614"), ("DOS NHAMBIQUARAS", 614))
        self.assertEqual(parse_number("AV. ANTONIO DE GOÉS, EM FRENTE AO N. 124"), ("ANTONIO DE GOES", 124))
        self.assertEqual(parse_number("Rua Posse, 184, Bairro Nossa Sra. de Fatima"), ("POSSE", 184))

    def test_decimals_and_distances_are_not_door_numbers(self):
        # medido em São Paulo: lidos como número 5 ou 7, punham o radar a centenas de metros
        self.assertEqual(parse_number("AV JOAO DIAS (C/B), A MAIS 24,7 METROS DO NUMERO 966"), ("JOAO DIAS", 966))
        self.assertEqual(parse_number("R. ADALGISA CARNEIRO CAVALCANTI, 110 METRO ANTES DO Nº1431"),
                         ("ADALGISA CARNEIRO CAVALCANTI", 1431))
        for local in ("AV JOSÉ PINHEIRO BORGES, A MAIS 147,5 m DO VIADUTO MILTON LEÃO",
                      "AV DAS NACOES UNIDAS, PISTA CENTRAL (INTERLAGOS/C BRANCO), A MENOS 8M DO KM 9,5",
                      "AV. ENG. SANTANA JÚNIOR, 2 METROS APÓS A AV. ANTONIO SALES", "MGC356 km 5,30"):
            self.assertIsNone(parse_number(local), local)

    def test_the_other_ways_the_number_is_written(self):
        # locais reais do Inmetro que saíam sem ponto: o acento, o "N.º", o "NR" e o número sem "nº" nenhum
        for local, want in {
            "AVENIDA BRAZ LEME, NÚMERO 1315": ("BRAZ LEME", 1315),
            "R. DOUTOR ASSIS RIBEIRO, OPOSTO AO NÚMERO 10170": ("DOUTOR ASSIS RIBEIRO", 10170),
            "Av. Getulio Vargas próximo ao nº 2838": ("GETULIO VARGAS", 2838),
            "AV. RAJA GABAGLIA, N.° 2.271": ("RAJA GABAGLIA", 2271),
            "RUA SÃO TIAGO, OPOSTO AO N.º301": ("SAO TIAGO", 301),
            "AV. BLUMENAU PROX. AO NR.1334": ("BLUMENAU", 1334),
            "R. CARLOS EGGERT, PRÓX. 1944 / R. DONA MATILDE": ("CARLOS EGGERT", 1944),
            "EST MATO ALTO PX3482": ("MATO ALTO", 3482),
            "AV. BENTO GONÇALVES DEFRONTE 9515": ("BENTO GONCALVES", 9515),
            "AV. JUCA BATISTA 3156, FAIXA ESQUERDA": ("JUCA BATISTA", 3156),
            "Av. Padre Cacique - 1800": ("PADRE CACIQUE", 1800),
            "AV. COM. CAMILLO JULIO, N° 2511": ("COMENDADOR CAMILLO JULIO", 2511),
        }.items():
            self.assertEqual(parse_number(local), want, local)

    def test_text_without_a_door_number(self):
        for local in ("GO-469, KM 027+244M", "VIA M2 QNM 20 PROX. CONJ. A CEILANDIA NORTE.",
                      "Av. Laguna, em frente a Congregação Cristã do Brasil, Parque Amazônia",
                      "Rodovia Presidente Castelo Branco - SPA 307/330 - km 002 + 230m", "VIA W5 NORTE SEPN 914 - CRUZ 341",
                      "R. JOSE TOMASI PX 23 BPM", "AV. DO ESTADO PROX. 25 DE MARCO", "AV. GOV. AGAMENON MAGALHÃES, SEMÁFORO 049",
                      "RUA SÃO MANOEL S/N"):
            self.assertIsNone(parse_number(local), local)

    def test_the_number_belongs_to_the_street_written_before_it(self):
        # Chapecó: o 1332 é da São Pedro (a 14 m da esquina com a Israel); o da Israel fica a 2,8 km dali
        door = parse_door("RUA ISRAEL, LATERAL DO MERCADO SUPERPASSOS / AVENIDA SÃO PEDRO, 1332")
        self.assertEqual((door.street, door.number, door.kind), ("SAO PEDRO", 1332, "AVENIDA"))
        # a rua que só serve de referência não fica com ele
        self.assertEqual(parse_number("AV. CAETÉ - PRÓX. A RUA ROSALINO MASSIROLI, Nº 241"), ("CAETE", 241))
        # depois de um cruzamento, não se sabe de qual das duas é
        local = "AV. OSVALDO JÚLIO WERLANG X AV. FERNANDO FERRARI, PRÓX. Nº706"
        self.assertIsNone(parse_number(local))
        self.assertEqual(parse_crossing(local), ("OSVALDO JULIO WERLANG", "FERNANDO FERRARI"))

    def test_crossing(self):
        self.assertEqual(parse_crossing("AV ALM HENRIQUE SABÓIA X RUA CAROLINA SUCUPIRA"),
                         ("ALMIRANTE HENRIQUE SABOIA", "CAROLINA SUCUPIRA"))
        self.assertEqual(parse_crossing("AV. CRUZ DAS ARMAS, ESQUINA COM A R. MAJOR CABOCLO"),
                         ("CRUZ DAS ARMAS", "MAJOR CABOCLO"))
        self.assertEqual(parse_crossing("Av. Goiás X Av. Brasil Norte - Vila Santana"), ("GOIAS", "BRASIL NORTE"))
        self.assertIsNone(parse_crossing("AV. CABO BRANCO, Nº 2300"))

    def test_the_other_ways_a_crossing_is_written(self):
        for local, want in {
            "AV. DEZ DE DEZEMBRO CRUZ. R. FINLANDIA": ("DEZ DE DEZEMBRO", "FINLANDIA"),
            "Rua Dom Bosco, cruzamento c/ Rua Ademar Vicente Ferreira - St. Centro": ("DOM BOSCO", "ADEMAR VICENTE FERREIRA"),
            "Av. Afonso Pena cruzamento com Rua Prata": ("AFONSO PENA", "PRATA"),
            "AV. RUI BARBOSA INTERSEÇÃO R. PEDRO RACHID": ("RUI BARBOSA", "PEDRO RACHID"),
            "AVENIDA CENTENÁRIO, ESQ. RUA PERNAMBUCO - PRAÇA DA CHAMINÉ": ("CENTENARIO", "PERNAMBUCO"),
            "AV. TOCANTINS C/ RUA JOÃO PESSOA": ("TOCANTINS", "JOAO PESSOA"),
            "Av. Pedro Teixeira / Rua Salinas - Dom Pedro I, sentido Leste": ("PEDRO TEIXEIRA", "SALINAS"),
            # o sentido pelas iniciais e a faixa não são do nome da rua
            "AV. IPIRANGA L/O X RUA SILVA SÓ - FX. 5 DIREITA - PORTO ALEGRE - RS": ("IPIRANGA", "SILVA SO"),
            "AV SÃO PAULO X RUA LORENA -SENTIDO BAIRRO CENTRO": ("SAO PAULO", "LORENA"),
            "AV. BRASIL SENTIDO CENTRO X RUA B": ("BRASIL", "B"),
            "Av. Octávio Mangabeira x Prox. a Rua Padre Silveira Sales": ("OCTAVIO MANGABEIRA", "PADRE SILVEIRA SALES"),
            "AV COM FRANCO X R AUGUSTO ZIBARTH": ("COMENDADOR FRANCO", "AUGUSTO ZIBARTH"),
        }.items():
            self.assertEqual(parse_crossing(local), want, local)
        # nem todo "cruz" e nem toda barra são um cruzamento
        for local in ("RUA OSWALDO CRUZ, 100", "AV. SANTA CRUZ", "AVENIDA BRASIL (CENTRO/RUA B)", "AV. BRASIL C/B"):
            self.assertIsNone(parse_crossing(local), local)

    def test_type_of_the_street_as_written(self):
        self.assertEqual([street_type(t) for t in ("Av. LONDRES", "Rua: Pedro Schmitt Junior", "PCA. INDEPENDENCIA", "CABO BRANCO", "")],
                         ["AVENIDA", "RUA", "PRACA", "", ""])
        self.assertEqual(crossing_types("AVENIDA BRASIL (PINHEIROS/IBIRAPUERA) X RUA COLOMBIA"), ("AVENIDA", "RUA"))
        self.assertEqual(crossing_types("AV. T 7 X CASTELO BRANCO"), ("AVENIDA", ""))
        self.assertEqual(crossing_types("AV. CABO BRANCO, Nº 2300"), ("AVENIDA", ""))

    def test_what_comes_after_the_street_is_where_the_neighbourhood_is(self):
        self.assertEqual(after_street("RUA S, 329 - PARQUE DOM PEDRO"), "329 PARQUE DOM PEDRO")
        self.assertEqual(after_street("AV. CEL. MARTINIANO, PENEDO, EM FRENTE AO IMÓVEL N° 1309"),
                         "PENEDO EM FRENTE AO IMOVEL NOSSA 1309")
        # o sentido da via não é o bairro
        self.assertEqual(after_street("RUA DA GLORIA (CENTRO/BAIRRO), NUMERO 200 FX 2"), "NUMERO 200 FX 2")
        self.assertEqual(after_street("AV. BRASIL, 1500 - SENTIDO CENTRO"), "1500")
        self.assertEqual(after_street("AV. BRASIL"), "")


class Homonyms(unittest.TestCase):
    """Duas ruas de mesmo nome no município: o ponto sai de uma delas, nunca do meio. Endereços reais do cadastro."""

    def _locate(self, local, rows):
        key, number = parse_number(local)
        streets = cnefe.read_streets(_zip(tempfile.mkdtemp(), "x.zip", rows), [key])
        return cnefe.locate_number(streets[key], number, street_type(local), after_street(local))

    def assertNear(self, point, lat, lng, metres):
        self.assertIsNotNone(point)
        self.assertLess(haversine_m(point, (lat, lng)), metres)

    # São Bernardo do Campo: a Avenida Londres e a Praça Londres, a 7 km uma da outra, têm as duas um número 20
    LONDRES = [("AVENIDA", "", "LONDRES", 19, -23.723457, -46.523978, 1, "JARDIM DOS QUIMICOS"),
               ("AVENIDA", "", "LONDRES", 20, -23.723715, -46.52431, 1, "MONTANHAO"),
               ("AVENIDA", "", "LONDRES", 21, -23.72346, -46.524058, 1, "JARDIM DOS QUIMICOS"),
               ("PRACA", "", "LONDRES", 18, -23.666046, -46.563391, 1, "VILA CAMINHO DO MAR"),
               ("PRACA", "", "LONDRES", 20, -23.665753, -46.563473, 1, "VILA CAMINHO DO MAR"),
               ("PRACA", "", "LONDRES", 22, -23.666112, -46.563543, 1, "VILA CAMINHO DO MAR")]

    def test_the_type_written_in_the_text_tells_the_streets_apart(self):
        self.assertNear(self._locate("Av. LONDRES, próx. ao nº 20", self.LONDRES), -23.723715, -46.52431, 1)
        self.assertNear(self._locate("PCA. LONDRES, 20", self.LONDRES), -23.665753, -46.563473, 1)

    def test_the_neighbourhood_in_the_text_tells_the_streets_apart(self):
        # Itaitinga tem duas Ruas S, a 2,7 km uma da outra, as duas com casas de 316 a 334
        rows = [("RUA", "", "S", n, lat, lng, 1, hood) for n, lat, lng, hood in (
            (317, -3.887832, -38.531649, "ANCURI"), (326, -3.887892, -38.531726, "ANCURI"), (329, -3.88792, -38.531717, "ANCURI"),
            (323, -3.904428, -38.514027, "PARQUE DOM PEDRO"), (329, -3.904412, -38.513929, "BARROCAO"),
            (334, -3.904695, -38.51406, "PARQUE DOM PEDRO"))]
        self.assertNear(self._locate("RUA S, 329 - PARQUE DOM PEDRO", rows), -3.904412, -38.513929, 1)
        self.assertIsNone(self._locate("RUA S, 329", rows))              # sem o bairro, nada diz qual das duas

    def test_the_only_street_with_the_exact_number_or_with_numbers_on_both_sides(self):
        east = [("RUA", "", "DAS FLORES", n, -7.1, -34.8 + n * 0.00001, 1) for n in (90, 104, 110)]
        west = [("RUA", "", "DAS FLORES", n, -7.1, -34.9 + n * 0.00001, 1) for n in (80, 95)]
        exact = [("RUA", "", "DAS FLORES", 100, -7.1, -34.9 + 100 * 0.00001, 1)]
        self.assertNear(self._locate("RUA DAS FLORES, 100", east + west), -7.1, -34.799, 1)            # entre o 90 e o 104
        self.assertNear(self._locate("RUA DAS FLORES, 100", east + west + exact), -7.1, -34.899, 1)

    def test_the_same_number_in_two_places_without_proof_is_no_point(self):
        # Rio: a Rua Primeiro de Março do Centro e a da Babilônia, em Copacabana. O radar saía no meio das duas
        rows = [("RUA", "", "PRIMEIRO DE MARCO", n, lat, lng, 1, hood) for n, lat, lng, hood in (
            (35, -22.902283, -43.175956, "CENTRO"), (36, -22.902455, -43.176033, "CENTRO"), (37, -22.902292, -43.175925, "CENTRO"),
            (32, -22.962129, -43.171728, "BABILONIA"), (36, -22.962204, -43.171617, "BABILONIA"), (37, -22.96223, -43.171673, "BABILONIA"))]
        self.assertIsNone(self._locate("RUA PRIMEIRO DE MARCO PROXIMO AO Nº 36 - - SENTIDO PRACA MAUA", rows))

    def test_a_far_number_does_not_pull_the_point_away_from_the_street(self):
        # Uberlândia: depois do 118, o número seguinte da lista é o 193 da rua homônima de um distrito a 25 km
        rows = [("RUA", "", "SAO FRANCISCO DE ASSIS", n, lat, lng, 1, hood) for n, lat, lng, hood in (
            (98, -18.931724, -48.270065, "LAGOINHA"), (118, -18.93153, -48.269742, "LAGOINHA"),
            (193, -18.728987, -48.367653, "CRUZEIRO DOS PEIXOTOS"))]
        self.assertNear(self._locate("Rua São Francisco de Assis, nº 130", rows), -18.93153, -48.269742, 1)

    def test_one_building_with_many_homes_is_one_place(self):
        rows = [("RUA", "", "DAS FLORES", 100, -7.1, -34.8, 1)] * 400 + [("RUA", "", "DAS FLORES", 100, -7.1001, -34.8, 1)]
        self.assertNear(self._locate("RUA DAS FLORES, 100", rows), -7.1, -34.8, 0.1)

    def test_crossing_of_the_streets_of_the_written_types(self):
        # São Paulo: o par mais próximo de "BRASIL" e "COLOMBIA" é o das vielas do Jardim Esmeralda, a 12 km da avenida
        rows = [("VIELA", "", "BRASIL", 11, -23.604647, -46.790864, 1, "JD ESMERALDA"),
                ("VIELA", "", "COLOMBIA", 2, -23.604915, -46.791342, 1, "JD ESMERALDA"),
                ("AVENIDA", "", "BRASIL", 1472, -23.569465, -46.671665, 1, "JARDIM PAULISTA"),
                ("RUA", "", "COLOMBIA", 368, -23.568837, -46.671627, 1, "JARDIM PAULISTA")]
        local = "AVENIDA BRASIL (PINHEIROS/IBIRAPUERA) X RUA COLOMBIA"
        streets = cnefe.read_streets(_zip(tempfile.mkdtemp(), "x.zip", rows), parse_crossing(local))
        self.assertNear(inmetro_addresses._resolve(local, streets), -23.56915, -46.671646, 5)
        # tipo que o cadastro não tem perto: vale o cruzamento que existe
        self.assertNear(inmetro_addresses._resolve("PRACA BRASIL X RUA COLOMBIA", streets), -23.56915, -46.671646, 5)


class Register(unittest.TestCase):
    """Leitura do arquivo do município e os dois jeitos de achar o ponto."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.zip = _zip(self.tmp, "2507507_JOAO_PESSOA.zip", [
            *AVENUE, *STREET,
            ("AVENIDA", "", "CABO BRANCO", 999, -7.3, -34.9, 4),        # coordenada da face de quadra: fora
            ("RUA", "", "OUTRA QUALQUER", 5, -7.2, -34.7, 1),
            ("RUA", "", "SEM NUMERO BRANCO", 0, -7.2, -34.7, 1),
        ])

    def test_reads_only_the_streets_that_can_match(self):
        streets = cnefe.read_streets(self.zip, ["CABO BRANCO", "MAJOR CABOCLO"])
        self.assertEqual(sorted(streets), ["CABO BRANCO", "MAJOR CABOCLO"])
        self.assertEqual([p[0] for p in streets["CABO BRANCO"]], list(range(100, 301, 10)))   # sem o 999 (nível 4)

    def test_street_by_the_same_or_a_similar_name(self):
        streets = {"MINISTRO JOSE AMERCO DE ALMEIDA": [], "MINISTRO JOSE AMERICO DE MELO": [], "CABO BRANCO": []}
        self.assertEqual(cnefe.match_street("CABO BRANCO", streets), "CABO BRANCO")
        self.assertEqual(cnefe.match_street("MINISTRO JOSE AMERICO DE ALMEIDA", streets), "MINISTRO JOSE AMERCO DE ALMEIDA")
        self.assertIsNone(cnefe.match_street("PRESIDENTE EPITACIO PESSOA", streets))

    def test_number_exact_interpolated_and_too_far(self):
        pts = cnefe.read_streets(self.zip, ["CABO BRANCO"])["CABO BRANCO"]
        lat, lng = cnefe.locate_number(pts, 200)
        self.assertAlmostEqual(lng, -34.7980, places=6)
        lat, lng = cnefe.locate_number(pts, 205)                      # entre o 200 e o 210
        self.assertAlmostEqual(lng, -34.79795, places=6)
        lat, lng = cnefe.locate_number(pts, 315)                      # 15 depois do último: o último
        self.assertAlmostEqual(lng, -34.7970, places=6)
        self.assertIsNone(cnefe.locate_number(pts, 400))              # o cadastro não tem nada perto do 400
        self.assertEqual(cnefe.MAX_NUMBER_GAP, 20)

    def test_crossing_is_where_the_two_streets_come_closest(self):
        streets = cnefe.read_streets(self.zip, ["CABO BRANCO", "MAJOR CABOCLO"])
        lat, lng = cnefe.crossing_point(streets["CABO BRANCO"], streets["MAJOR CABOCLO"])
        self.assertLess(haversine_m((lat, lng), (-7.1000, -34.7980)), 15)
        far = [cnefe.Point(1, -7.2, -34.7)]
        self.assertIsNone(cnefe.crossing_point(streets["CABO BRANCO"], far))

    def test_folder_listing_and_download_once(self):
        html = ('<a href="2507507_JO%c3%83O_PESSOA.zip">2507507_JOÃO_PESSOA.zip</a>'
                '<a href="2504009_CAMPINA_GRANDE.zip">2504009_CAMPINA_GRANDE.zip</a>')
        with mock.patch.object(cnefe, "get_text", return_value=html) as listing:
            files = cnefe.municipality_files("PB")
        self.assertIn("/25_PB/", listing.call_args[0][0])
        self.assertEqual(cnefe.file_for("JOÃO PESSOA", files), "2507507_JO%c3%83O_PESSOA.zip")
        self.assertEqual(cnefe.file_for("Campina Grande", files), "2504009_CAMPINA_GRANDE.zip")
        self.assertIsNone(cnefe.file_for("PATOS", files))
        # o arquivo guarda o nome antigo do município
        self.assertEqual(cnefe.file_for("EMBU DAS ARTES", {"EMBU": "3515004_EMBU.zip"}), "3515004_EMBU.zip")
        self.assertEqual(cnefe.file_for("MOGI MIRIM", {"MOJIMIRIM": "3530805_MOJI-MIRIM.zip"}), "3530805_MOJI-MIRIM.zip")
        raw = tempfile.mkdtemp()
        with open(self.zip, "rb") as f, mock.patch.object(_http, "get_bytes", return_value=f.read()) as get:
            path = cnefe.ensure("PB", "2507507_JO%c3%83O_PESSOA.zip", raw)
            self.assertEqual(cnefe.ensure("PB", "2507507_JO%c3%83O_PESSOA.zip", raw), path)
        self.assertEqual(get.call_count, 1)                           # o cadastro do Censo não muda: baixa uma vez
        self.assertTrue(path.endswith(os.path.join("cnefe", "2507507_JOÃO_PESSOA.zip")))


class Geocode(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.zip = _zip(self.tmp, "x.zip", [*AVENUE, *STREET])

    def _run(self, meters, uf="PB", files=None, ensure=None):
        files = {"JOAOPESSOA": "x.zip"} if files is None else files
        with mock.patch.object(cnefe, "municipality_files", return_value=files) as listing, \
                mock.patch.object(cnefe, "ensure", ensure or (lambda uf, href, raw: self.zip)):
            return inmetro_addresses.geocode(meters, uf, self.tmp), listing

    def test_one_camera_per_place_with_the_lowest_speed(self):
        cams, _ = self._run([
            _meter("JOÃO PESSOA", "AV. CABO BRANCO, Nº 200", 60), _meter("JOÃO PESSOA", "AV.  CABO BRANCO, Nº 200", 50),
            _meter("JOÃO PESSOA", "AV. CABO BRANCO, ESQUINA COM A R. MAJOR CABOCLO", 40),
            _meter("JOÃO PESSOA", "AV. CABO BRANCO, EM FRENTE À PADARIA"),             # sem número nem cruzamento
            _meter("JOÃO PESSOA", "AV. CABO BRANCO, Nº 250", valid=False),              # aferição vencida
            _meter("JOÃO PESSOA", "BR-230 KM 12", road=("BR", 230)),                    # rodovia + km: outro caminho
        ])
        self.assertEqual([(c.source, c.kind, c.active) for c in cams], [("INMETRO", CameraKind.FIXED, True)] * 2)
        self.assertEqual(sorted(c.limit_kmh for c in cams), [40, 50])
        # o do número leva a rua dele, para a montagem o pôr nela; o do cruzamento já está entre as duas
        self.assertEqual(sorted((c.limit_kmh, c.streets) for c in cams), [(40, ()), (50, ("CABO BRANCO",))])
        for c in cams:
            self.assertLess(haversine_m((c.lat, c.lng), (-7.1000, -34.7980)), 15)

    def test_number_that_cannot_be_located_falls_back_to_the_crossing(self):
        for local in ("AV. CABO BRANCO X R. MAJOR CABOCLO, N 900", "AV. CABO BRANCO, PRÓX. 900 / R. MAJOR CABOCLO"):
            cams, _ = self._run([_meter("JOÃO PESSOA", local)])
            self.assertEqual(len(cams), 1, local)
            self.assertLess(haversine_m((cams[0].lat, cams[0].lng), (-7.1000, -34.7980)), 15)

    def test_the_city_of_rio_keeps_only_the_addresses_already_read(self):
        meters = [_meter("RIO DE JANEIRO", local, uf="RJ") for local in ("AV. CABO BRANCO PX 150", "AV. CABO BRANCO PX NR. 170",
                                                                         "AV. CABO BRANCO PROXIMO AO Nº 250")]
        cams, _ = self._run(meters, uf="RJ", files={"RIODEJANEIRO": "x.zip"})
        self.assertEqual([round(c.lng, 5) for c in cams], [-34.7975])                 # só o Nº 250
        elsewhere = [_meter("NITERÓI", m.local, uf="RJ") for m in meters]
        self.assertEqual(len(self._run(elsewhere, uf="RJ", files={"NITEROI": "x.zip"})[0]), 3)

    def test_city_without_a_file_is_a_warning_and_a_failed_download_a_failure(self):
        f0, w0 = len(failures.recorded()), len(failures.warnings())
        cams, _ = self._run([_meter("PATOS", "RUA TAL, Nº 10")])
        self.assertEqual((cams, len(failures.warnings()) - w0, len(failures.recorded()) - f0), ([], 1, 0))

        def boom(uf, href, raw):
            raise ConnectionError("fora do ar")
        cams, _ = self._run([_meter("JOÃO PESSOA", "AV. CABO BRANCO, Nº 200")], ensure=boom)
        self.assertEqual((cams, len(failures.recorded()) - f0), ([], 1))
        self.assertIn("CNEFE JOÃO PESSOA/PB", failures.recorded()[-1])

    def test_brasilia_comes_in_the_goias_file_and_its_addresses_in_the_df_folder(self):
        _, listing = self._run([_meter("BRASÍLIA", "AV. CABO BRANCO, Nº 200", uf="GO")], uf="GO", files={})
        listing.assert_called_once_with("DF", self.tmp)

    def test_city_with_nothing_addressable_downloads_nothing(self):
        _, listing = self._run([_meter("JOÃO PESSOA", "PRÓXIMO AO SHOPPING")])
        listing.assert_not_called()


class Apply(unittest.TestCase):
    """Perto de um radar conhecido, só confirma; longe de todos, radar novo."""
    P = Camera(-7.1000, -34.8000, CameraKind.FIXED, 50, "INMETRO", True)

    def _at(self, metres_east, **kw):
        return Camera(-7.1000, -34.8000 + metres_east / 110_000, **kw)

    def test_known_radar_nearby_keeps_its_position_and_is_confirmed(self):
        osm = self._at(60, source="OSM")                                  # a ~60 m, sem limite
        cams, st = inmetro_addresses.apply([osm], [self.P])
        self.assertEqual(cams, [Camera(osm.lat, osm.lng, CameraKind.FIXED, 50, "INMETRO+OSM", True)])
        self.assertEqual(st, {"confirmed": 1, "limits_filled": 1, "limits_lowered": 0, "reactivated": 0, "new": 0})

    def test_known_limit_is_kept(self):
        cams, st = inmetro_addresses.apply([self._at(10, source="CET-SP", limit_kmh=40)], [self.P])
        self.assertEqual((cams[0].limit_kmh, cams[0].source, st["limits_filled"]), (40, "CET-SP+INMETRO", 0))

    def test_the_lower_limit_when_only_osm_gives_another(self):
        # Av. Aguanambi, em Fortaleza: 60 na relação do OSM, 50 nos medidores em dia dos números 1637 e 1686
        for source, known, limit, lowered in (("OSM", 60, 50, 1), ("OSM", 40, 40, 0), ("PMF+OSM", 60, 60, 0)):
            cams, st = inmetro_addresses.apply([self._at(10, source=source, limit_kmh=known)], [self.P, self.P])
            self.assertEqual(cams[0].limit_kmh, limit, source)
            self.assertEqual((st["limits_lowered"], st["confirmed"]), (lowered, 1), source)

    def test_far_from_every_radar_is_a_new_one(self):
        cams, st = inmetro_addresses.apply([self._at(150, source="OSM")], [self.P])
        self.assertEqual((len(cams), cams[-1], st["new"]), (2, self.P, 1))

    def test_red_light_camera_is_another_device(self):
        cams, st = inmetro_addresses.apply([self._at(10, source="OSM", kind=CameraKind.RED_LIGHT)], [self.P])
        self.assertEqual((len(cams), st["new"], st["confirmed"]), (2, 1, 0))

    def test_active_radar_is_preferred_and_only_sources_without_own_status_come_back(self):
        dead_osm = self._at(10, source="OSM", active=False)
        alive = self._at(80, source="OSM")
        cams, st = inmetro_addresses.apply([dead_osm, alive], [self.P])
        self.assertEqual(([c.source for c in cams], [c.active for c in cams]), (["OSM", "INMETRO+OSM"], [False, True]))
        cams, st = inmetro_addresses.apply([dead_osm], [self.P])          # só o inativo por perto: volta a ativo
        self.assertEqual((cams[0].active, st["reactivated"]), (True, 1))
        cancelled = self._at(10, source="DER-SP", active=False)           # o órgão disse que cancelou: fica
        cams, st = inmetro_addresses.apply([cancelled], [self.P])
        self.assertEqual((cams[0].active, cams[0].source, st["reactivated"]), (False, "DER-SP+INMETRO", 0))

    def test_two_places_at_the_same_spot_are_one_new_radar(self):
        other = Camera(self.P.lat, self.P.lng + 10 / 110_000, CameraKind.FIXED, 40, "INMETRO", True)
        cams, st = inmetro_addresses.apply([], [self.P, other])
        self.assertEqual((len(cams), cams[0].limit_kmh, st["new"]), (1, 40, 1))


class ContextPoints(unittest.TestCase):
    def test_df_uses_the_goias_file_and_each_file_is_geocoded_once(self):
        from datakit.context import BuildContext
        ctx = BuildContext(tempfile.mkdtemp())
        ctx._national = {"meter_list": [_meter("BRASÍLIA", "X", uf="GO"), _meter("RECIFE", "Y", uf="PE")]}
        seen = []

        def fake(meters, uf, raw_dir):
            seen.append((uf, [m.municipality for m in meters]))
            return [Camera(-15.8, -47.9, source="INMETRO")]
        with mock.patch.object(inmetro_addresses, "geocode", fake):
            self.assertEqual(len(ctx.inmetro_points("DF")), 1)
            ctx.inmetro_points("GO")
            ctx.inmetro_points("PE")
        self.assertEqual(seen, [("GO", ["BRASÍLIA"]), ("PE", ["RECIFE"])])

    def test_the_point_moves_to_the_street_the_extract_shows(self):
        """A passada do extrato, uma só por região, recebe os endereços das UFs deste build; o radar sai na rua que ela acha, e
        na casa quando ela não acha."""
        from datakit.context import BuildContext
        ctx = BuildContext(tempfile.mkdtemp(), ufs=["DF", "GO", "PE"])
        ctx._national = {"meter_list": [_meter("BRASÍLIA", "X", uf="GO"), _meter("RECIFE", "Y", uf="PE"),
                                        _meter("CUIABÁ", "Z", uf="MT")]}
        seen = []

        def fake(meters, uf, raw_dir):
            seen.append(uf)
            return [Camera(-15.8, -47.9, limit_kmh=60, source="INMETRO", streets=("BRASIL",)), Camera(-15.9, -47.9, source="INMETRO")]
        with mock.patch.object(inmetro_addresses, "geocode", fake):
            self.assertEqual([c.streets for c in ctx.inmetro_doors("centro-oeste")], [("BRASIL",), ()])
            self.assertEqual(seen, ["GO"])                            # sem o MT, que não é deste build
            ctx.fronts = {(-15.8, -47.9, ("BRASIL",)): (-15.8004, -47.9001)}
            points = ctx.inmetro_points("DF")
        self.assertEqual(seen, ["GO"])
        self.assertEqual([(c.lat, c.lng, c.limit_kmh) for c in points], [(-15.8004, -47.9001, 60), (-15.9, -47.9, None)])


if __name__ == "__main__":
    unittest.main()
