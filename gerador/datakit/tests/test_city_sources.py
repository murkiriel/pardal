"""Testes das prefeituras que entraram em dezembro de 2026. Os dados são trechos das publicações reais de cada uma (e,
em Juiz de Fora, dos registros do Inmetro de 08/11/2026).

    python -m unittest discover -s datakit/tests -t .
"""
import contextlib
import tempfile
import unittest
from datetime import date
from unittest import mock

from datakit import failures, inmetro_addresses
from datakit.common import CameraKind
from datakit.context import BuildContext
from datakit.sources import inmetro, juiz_de_fora


def _listed(ponto, tipo, limite, logradouro, numero, sentido, y, x):
    """Um registro da camada `mob_radares`, só com os campos usados."""
    return {"attributes": {"ponto": ponto, "tipo": tipo, "velocidade_max_permitida": limite, "endereco_logradouro": logradouro,
                           "endereco_numero": numero, "endereco_sentido": sentido}, "geometry": {"x": x, "y": y}}


def _meter(local, validade, resultado, *faixas, municipio="JUIZ DE FORA"):
    """Um registro do medidores.json; faixas = (sentido, velocidade)."""
    return {"SiglaUf": "MG", "Municipio": municipio, "LocalVerificacao": local, "TipoMedidor": "Fixo", "DataValidade": validade,
            "UltimoResultado": resultado, "Faixas": [{"Sentido": s, "VelocidadeNominal": v} for s, v in faixas]}


@contextlib.contextmanager
def quiet_failures():
    """As falhas e os avisos deste trecho não passam para os outros testes."""
    recorded, warned, stale = list(failures._FAILURES), list(failures._WARNINGS), dict(failures._STALE)
    try:
        yield
    finally:
        failures._FAILURES[:], failures._WARNINGS[:] = recorded, warned
        failures._STALE.clear()
        failures._STALE.update(stale)


class JuizDeFora(unittest.TestCase):
    LAYER = [
        _listed("49", "Faixa Exclusiva", "N/A", "Avenida Brasil (Margem Direita)", "6095", "Centro - Bairro", -21.740398, -43.368721),
        _listed("S/I", "Restrição de Tipologia de Veículo", "N/A", "Alameda Ilva Melo Reis", "Interseção com Av. Fernando Senra", "Ambos",
                -21.770898, -43.298156),
        _listed("02", "Velocidade", "60 km/h", "Avenida Brasil (Margem Esquerda)", "248", "Centro - Bairro", -21.75619, -43.343597),
        _listed("03", "Velocidade", "60 km/h", "Avenida Brasil (Margem Direita)", "669", "Bairro - Centro", -21.765165, -43.332276),
        _listed("10", "Velocidade", "60 km/h", "Avenida Presidente Juscelino Kubitschek", "4951", "Bairro - Centro", -21.70479, -43.418639),
        _listed("12", "Velocidade", "60 km/h", "Rua Paracatu", "1250", "Centro - Bairro", -21.725235, -43.352911),
        _listed("16", "Velocidade", "50 km/h", "Avenida Presidente Itamar Franco", "4001", "Bairro - Centro", -21.781208, -43.364024),
        _listed("19", "Velocidade", "60 km/h", "Avenida Presidente Juscelino Kubitschek", "8040", "Bairro - Centro", -21.676389, -43.43282),
        _listed("22", "Velocidade", "60 km/h", "Avenida Barão do Rio Branco", "4395", "Bairro - Centro", -21.780797, -43.344586),
        _listed("29", "Velocidade", "60 km/h", "Avenida Brasil (Margem Direita)", "S/N (Atrás do Museu)", "Bairro - Centro",
                -21.744514, -43.360083),
        _listed("33", "Velocidade/Avanço", "60 km/h", "Avenida Paulo Japiassu Coelho", "Interseção com Rua Tom Fagundes", "Centro - Bairro",
                -21.784923, -43.364602),
        _listed("39", "Velocidade/Avanço", "50 km/h", "Avenida dos Andradas",
                "Interseção com Rua Engenheiro José Carlos Moraes Sarmento", "Bairro - Centro", -21.749113, -43.355972),
        _listed("39b", "Velocidade/Avanço", "50 km/h", "Avenida dos Andradas",
                "Interseção com Rua Engenheiro José Carlos Moraes Sarmento", "Centro - Bairro", -21.749355, -43.355438),
        _listed("44b", "Velocidade/Avanço", "50 km/h", "Avenida Barão do Rio Branco", "Interseção com Rua Benjamin Constant",
                "Centro - Bairro", -21.756123, -43.350856),
        _listed("45", "Velocidade/Avanço", "50 km/h", "Avenida Barão do Rio Branco", "1181", "Centro - Bairro", -21.749937, -43.352489),
        _listed("46", "Velocidade/Avanço", "50 km/h", "Avenida Barão do Rio Branco", "1192", "Bairro - Centro", -21.749751, -43.352795),
    ]
    RECORDS = [
        _meter("AV. BRASIL, Nº 248", "27/04/2027", "Aprovado", *[("CENTRO/BAIRRO", "60")] * 3),
        _meter("AV. BRASIL, Nº 669", "", "Reparado", ("CENTRO/BAIRRO", "60"), ("BAIRRO/CENTRO", "60")),
        _meter("AV. JUSCELINO KUBITSCHEK, Nº 4.951", "23/02/2027", "Aprovado", ("Centro/Bairro", "60"), ("Bairro/Centro", "60")),
        _meter("RUA PARACATU, Nº 1250", "11/08/2027", "Aprovado", *[("CENTRO/BAIRRO", "50")] * 2),
        _meter("Rua Paracatu, Nº 1250", "06/04/2023", "Aprovado", *[("Centro/Bairro", "60")] * 2),
        _meter("AV. ITAMAR FRANCO, 4000", "10/08/2027", "Aprovado", *[("BAIRRO/CENTRO", "50")] * 2),
        _meter("AV. JUSCELINO KUBITSCHECK, Nº 8040", "11/08/2027", "Aprovado", ("BAIRRO/CENTRO", "60"), ("CENTRO/BAIRRO", "60")),
        _meter("AV. BARÃO DO RIO BRANCO, Nº 4395", "20/09/2024", "Aprovado", *[("BAIRRO/CENTRO", "60")] * 2),
        _meter("AV. BARÃO DO RIO BRANCO, N° 4466", "12/08/2027", "Aprovado", ("CENTRO/BAIRRO", "50")),
        _meter("AV. BRASIL,115M APÓS A RUA SEN. FELICIANO PENA", "10/08/2027", "Aprovado", *[("BAIRRO/CENTRO", "60")] * 2),
        _meter("AV. PAULO JAPIASSU COELHO X RUA TOM FAGUNDES", "23/06/2027", "Aprovado", ("Centro/Bairro", "60"), ("Bairro/Centro", "60")),
        _meter("AV. DOS ANDRADAS X ENG. JOSÉ CARLOS DE MORAES SARMENTO", "12/08/2027", "Aprovado", ("CENTRO/BAIRRO", "50")),
        _meter("AV. BARÃO DO RIO BRANCO X RUA BENJAMIN CONSTANT", "16/03/2027", "Aprovado", ("CENTRO/BAIRRO", "50"),
               ("CENTRO/BAIRRO", "50"), ("CENTRO/BAIRRO", "40")),
        _meter("AV. BARÃO DO RIO BRANCO", "23/06/2027", "Aprovado", ("AV. BARÃO DO RIO BRANCO, 1192 - BAIRRO/CENTRO", "50"),
               ("AV. BARÃO DO RIO BRANCO, 1181 - CENTRO/BAIRRO", "50")),
        _meter("BR040 km 783,9", "30/03/2027", "Aprovado", ("Sul/Crescente", "70")),
    ]

    def meters(self, *extra):
        return inmetro.parse([*self.RECORDS, *extra], "MG", date(2026, 11, 8))

    def confirmed(self, *extra):
        return {c.source_ref[1]: c for c in juiz_de_fora.confirm(juiz_de_fora.parse(self.LAYER), self.meters(*extra))[0]}

    def test_reads_only_the_speed_cameras_with_an_address(self):
        """Faixa exclusiva e restrição de caminhões não medem velocidade; "S/N" não tem com o que casar."""
        got = {c.ref: c for c in juiz_de_fora.parse(self.LAYER)}
        self.assertEqual(sorted(got), ["02", "03", "10", "12", "16", "19", "22", "33", "39", "39b", "44b", "45", "46"])
        self.assertEqual((got["02"].place, got["02"].way, got["02"].limit_kmh),
                         (juiz_de_fora.Place("BRASIL", number=248), "CENTRO/BAIRRO", 60))
        self.assertEqual(got["39b"].place, juiz_de_fora.Place("DOS ANDRADAS", crossing="ENGENHEIRO JOSE CARLOS MORAES SARMENTO"))
        self.assertEqual((got["02"].lat, got["02"].lng), (-21.75619, -43.343597))
        self.assertEqual([c.ref for c in juiz_de_fora.parse(self.LAYER, bbox=(-21.71, -43.45, -21.67, -43.41))], ["10", "19"])

    def test_only_with_a_valid_meter_at_the_same_address_and_direction(self):
        """Ficam de fora: em conserto (03), aferição vencida (22), medidor válido só no outro sentido (39)."""
        got = self.confirmed()
        self.assertEqual(sorted(got), ["02", "10", "12", "16", "19", "33", "39b", "44b", "45", "46"])
        c = got["02"]
        self.assertEqual((c.lat, c.lng, c.kind, c.limit_kmh, c.source, c.active, c.direction_deg, c.source_ref),
                         (-21.75619, -43.343597, CameraKind.FIXED, 60, "JUIZ-DE-FORA", True, None, ("JUIZ-DE-FORA", "02")))
        self.assertEqual((c.streets, got["39b"].streets), (("BRASIL",), ("DOS ANDRADAS", "ENGENHEIRO JOSE CARLOS MORAES SARMENTO")))

    def test_a_repaired_camera_comes_back_with_its_new_calibration(self):
        again = _meter("AV. BRASIL MD, Nº 669", "20/11/2027", "Aprovado", ("BAIRRO/CENTRO", "60"))
        self.assertIn("03", self.confirmed(again))

    def test_a_meter_of_another_city_confirms_nothing(self):
        other = _meter("AV. BRASIL, Nº 669", "20/11/2027", "Aprovado", ("BAIRRO/CENTRO", "60"), municipio="BELO HORIZONTE")
        self.assertNotIn("03", self.confirmed(other))

    def test_the_meter_corrects_an_old_limit(self):
        """O cadastro ainda diz 60 na Rua Paracatu; a aferição de 2023 era de 60 e a de hoje é de 50."""
        got = self.confirmed()
        self.assertEqual(got["12"].limit_kmh, 50)
        self.assertEqual(got["44b"].limit_kmh, 50)     # 50, 50 e 40 na pista central: o do cadastro está entre eles
        for limit, speeds, want in (("60 km/h", ("40", "50"), None), ("N/A", ("50", "50"), 50), ("60 km/h", ("0", "0"), 60)):
            listed = juiz_de_fora.parse([_listed("01", "Velocidade", limit, "Avenida Barão do Rio Branco", "190", "Bairro - Centro",
                                                 -21.740954, -43.354946)])
            meters = inmetro.parse([_meter("AV. BARÃO DO RIO BRANCO, Nº 190", "12/08/2027", "Aprovado",
                                           *[("BAIRRO/CENTRO", v) for v in speeds])], "MG", date(2026, 11, 8))
            self.assertEqual([c.limit_kmh for c in juiz_de_fora.confirm(listed, meters)[0]], [want], (limit, speeds))

    def test_the_meter_stays_where_the_city_says(self):
        """O medidor confirmado não é procurado pelo endereço (o cadastro do IBGE erra a Rua Coronel Vidal por 1,5 km): fica
        no ponto da prefeitura, só confirma aquele radar e não cria outro. Vale também no dia em que o servidor da cidade
        falha e a fonte vem da cópia guardada. O Inmetro é lido uma vez só."""
        asked = []

        def geocode(meters, uf, raw_dir):
            asked[:] = [m.local for m in meters]
            return []
        raw = tempfile.mkdtemp()
        for layer in ({"return_value": self.LAYER}, {"side_effect": OSError("fora do ar")}):
            with mock.patch.object(juiz_de_fora, "query_all", **layer), \
                    mock.patch.object(inmetro, "load", return_value=self.meters()) as read, \
                    mock.patch.object(inmetro_addresses, "geocode", geocode), quiet_failures():
                ctx = BuildContext(raw, sources={"JUIZ-DE-FORA": juiz_de_fora})
                cams = ctx.official()["JUIZ-DE-FORA"].cameras
                ctx._national = {"meter_list": ctx.meters()}
                points = ctx.inmetro_points("MG")
            self.assertEqual(read.call_count, 1)
            self.assertEqual(len(cams), 10)
            self.assertEqual(sorted((p.lat, p.lng) for p in points), sorted((c.lat, c.lng) for c in cams))
            self.assertNotIn("RUA PARACATU, Nº 1250", asked)
            self.assertIn("AV. BARÃO DO RIO BRANCO, N° 4466", asked)     # não está no cadastro: segue pelo endereço
            joined, stats = inmetro_addresses.apply(cams, points)
            self.assertEqual((stats["confirmed"], stats["new"], stats["limits_filled"]), (10, 0, 0))
            self.assertEqual({c.source for c in joined}, {"JUIZ-DE-FORA+INMETRO"})

    def test_a_spot_the_street_check_refused_is_not_a_radar(self):
        """Coordenada errada na lista: o medidor preso a ela não vira radar do Inmetro ali, e volta ao endereço."""
        cams, spots = juiz_de_fora.confirm(juiz_de_fora.parse(self.LAYER), self.meters())
        asked = []

        def geocode(meters, uf, raw_dir):
            asked[:] = [m.local for m in meters]
            return []
        bad = next(c for c in cams if (c.lat, c.lng) == (-21.75619, -43.343597))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(inmetro_addresses, "geocode", geocode):
            ctx = BuildContext(tmp)
            ctx._national, ctx.meter_spots = {"meter_list": self.meters()}, spots     # sem ler o SNV nem a ANTT
            ctx.misplaced = {(bad.lat, bad.lng, bad.streets): 900.0}
            points = ctx.inmetro_points("MG")
        self.assertNotIn((bad.lat, bad.lng), [(p.lat, p.lng) for p in points])
        self.assertEqual(len(points), len(cams) - 1)
        self.assertTrue([local for local in asked if "BRASIL" in local.upper() and "669" in local], asked)

    def test_nothing_read_or_nothing_confirmed_is_an_error(self):
        """Sem o Inmetro a fonte não inventa: falha, e o build usa a cópia guardada."""
        for layer, meters in (([], self.meters()), (self.LAYER, [])):
            with mock.patch.object(juiz_de_fora, "query_all", return_value=layer):
                with self.assertRaises(RuntimeError):
                    juiz_de_fora.load(meters)


if __name__ == "__main__":
    unittest.main()
