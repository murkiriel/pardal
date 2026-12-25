"""Testes das prefeituras que entraram em dezembro de 2026. Os dados são trechos das publicações reais de cada uma (e,
em Juiz de Fora, dos registros do Inmetro de 08/11/2026).

    python -m unittest discover -s datakit/tests -t .
"""
import contextlib
import io
import tempfile
import unittest
from datetime import date
from unittest import mock

from datakit import failures, inmetro_addresses
from datakit.common import CameraKind
from datakit.context import BuildContext
from datakit.sources import inmetro, joinville, juiz_de_fora, santo_andre


def _listed(ponto, tipo, limite, logradouro, numero, sentido, y, x):
    """Um registro da camada `mob_radares`, só com os campos usados."""
    return {"attributes": {"ponto": ponto, "tipo": tipo, "velocidade_max_permitida": limite, "endereco_logradouro": logradouro,
                           "endereco_numero": numero, "endereco_sentido": sentido}, "geometry": {"x": x, "y": y}}


def _meter(local, validade, resultado, *faixas, municipio="JUIZ DE FORA", uf="MG"):
    """Um registro do medidores.json; faixas = (sentido, velocidade)."""
    return {"SiglaUf": uf, "Municipio": municipio, "LocalVerificacao": local, "TipoMedidor": "Fixo", "DataValidade": validade,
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


def _study(local, where, flow):
    """O começo de um estudo técnico de Joinville, como o PDF vira texto (com as marcas e as quebras de linha)."""
    return (f"2.1 \n●  Local (fixo):  {local} \n ●  Latitude / Longitude:  {where} \n ●  Sentido do fluxo fiscalizado: "
            f" {flow} \n ●  Faixas de trânsito fiscalizadas:  02 (duas) \n3 – VELOCIDADE \n(km/h) :  60km/h – 19/01/2021 \n")


class Joinville(unittest.TestCase):
    B = "https://www.joinville.sc.gov.br/wp-content/uploads/2026/08/Estudo-Tecnico-"
    REDUCER = ("Local (fixo): Rua Albano Schmidt nº 5.164 (E.M. Pe. Valente Simione)\n2.2 Sentido do fluxo fiscalizado: Sul / Norte\n"
               "2.3 Classificação viária (art. 60 do CTB): Via Urbana Arterial\n3.2 Redução dos Limites de Velocidade: 60km/h para 40km/h\nMUNICÍPIO/UF; OBSERVAÇÕES:\nRua Albano Schmidt, n° 5164 "
               "– E.M. Padre Valente \nSimione - Joinville - SC - Sentido: Sul / Norte -26.272993° -48.811507°\n")
    STUDIES = {
        "Av.-Marques-de-Olinda-n_-2.795": _study("Av. Marquês de Olinda, n° 2795",
                                                 "N/S -26.289040° -48.864387°  e  S/N  -26.288998° -48.864270°",
                                                 "Norte/Sul e Sul/Norte"),
        "Rua-Sao-Paulo-no-4.434": _study("Rua São Paulo, nº 4434", "N/S -26.346843° -48.842247°", "Norte/Sul"),
        "Rua-Helmuth-Fallgatter-no-3.605": _study("Rua Helmuth Fallgatter, nº 3.605", "-26.286687° -48.810687°", "Leste/Oeste"),
        "Rua-Monsenhor-Gercino-com-Rua-Fatima-L-O": _study("Rua Monsenhor Gercino x Rua Fátima- Leste / Oeste",
                                                           "-26.340541° -48.816834°", "Leste/ Oeste"),
        "Rua-XV-de-Novembro-no-7.558": _study("Rua Quinze de Novembro, nº 7558", "-26.286818° -48.908545°", "Leste/Oeste"),
        "Rua-Marques-de-Olinda-com-Rua-XV-N-S": _study("Rua Marquês de Olinda – Evaristo da Veiga x Rua XV de Novembro",
                                                       "-26.296292° -48.864744°", "Norte/Sul"),
        "Rua-Florianopolis-prox.-ao-no-1.754": _study("Rua Florianópolis, próx. nº 1754", "-26.331332, -48.828381",
                                                      "Noroeste/Sudeste"),
        "Rua-Florianopolis-prox.-ao-no-2.171": _study("Rua Florianópolis, próx. nº 2171", "-26.333000, -48.829000",
                                                      "Noroeste/Sudeste"),
    }
    RECORDS = [
        _meter(local, validade, resultado, *[(way, "60")], municipio="JOINVILLE", uf="SC") for local, validade, resultado, way in (
            ("AV. MARQUÊS DE OLINDA, N°2795", "16/08/2027", "Aprovado", "NORTE/SUL"),
            ("AV. MARQUÊS DE OLINDA, N°2795", "", "Reparado", "SUL/NORTE"),
            ("RUA SÃO PAULO, N°4434", "15/01/2025", "Aprovado", "NORTE / SUL"),
            ("RUA SÃO PAULO, N°4434", "02/03/2027", "Aprovado", "SUL/NORTE"),
            ("RUA PREF. HELMUTH FALLGATTER, N°3605", "05/01/2027", "Aprovado", "NORTE/SUL"),
            ("RUA MONSENHOR GERCINO X RUA FÁTIMA", "14/06/2027", "Aprovado", "LESTE / OESTE"),
            ("RUA XV DE NOVEMBRO, N°7558", "04/05/2027", "Aprovado", "LESTE/OESTE"),
            ("RUA MARQUÊS DE OLINDA ¿ EVARISTO DA VEIGA X RUA XV DE NOVEMBRO", "01/07/2027", "Aprovado", "NORTE/SUL"),
            ("RUA FLORIANÓPOLIS, PRÓX. 1754", "07/01/2027", "Aprovado", "NOROESTE/SUDESTE"),
            ("RUA FLORIANÓPOLIS, PRÓX. 2171", "07/01/2025", "Aprovado", "NOROESTE/SUDESTE"))]

    def study(self, name, text=None):
        return joinville.parse_study(f"{self.B}Controlador-de-Velocidade-60km-h-{name}.pdf",
                                     joinville.clean(text or self.STUDIES[name]))

    def confirmed(self):
        meters = inmetro.parse(self.RECORDS, "SC", date(2026, 11, 8))
        return joinville.confirm([self.study(n) for n in self.STUDIES], meters)

    def test_links_only_the_studies(self):
        """Os resumos bienais, na mesma página, não têm coordenada."""
        page = (f'<a href="{self.B}Redutor-de-Velocidade-40-kmh-Rua-X.pdf">x</a> <a href="{self.B}A.pdf">a</a> '
                f'<a href="{self.B}A.pdf">de novo</a> <a href="https://x.br/Atualizacao-Bienal-2025.pdf">b</a>')
        self.assertEqual(joinville.links(page), [self.B + "Redutor-de-Velocidade-40-kmh-Rua-X.pdf", self.B + "A.pdf"])

    def test_a_point_for_each_direction_or_one_for_both(self):
        s = self.study("Av.-Marques-de-Olinda-n_-2.795")
        self.assertEqual(s.local, "Av. Marquês de Olinda, n° 2795")
        self.assertEqual(s.points, ((-26.28904, -48.864387, "NORTE/SUL"), (-26.288998, -48.86427, "SUL/NORTE")))
        self.assertEqual((s.limit_kmh, s.flows), (60, ("NORTE/SUL", "SUL/NORTE")))
        self.assertEqual(self.study("Rua-Sao-Paulo-no-4.434").points, ((-26.346843, -48.842247, None),))

    def test_a_speed_reducer_takes_the_lower_speed_and_the_table_coordinate(self):
        s = joinville.parse_study(self.B + "Redutor-de-Velocidade-40-kmh-Rua-Albano-Schmidt-no-5.164.pdf",
                                  joinville.clean(self.REDUCER))
        self.assertEqual(s, joinville.Study("Rua Albano Schmidt nº 5.164 (E.M. Pe. Valente Simione)",
                                            ((-26.272993, -48.811507, None),), 40, ("SUL/NORTE",)))

    def test_without_coordinate_or_address_there_is_no_study(self):
        self.assertIsNone(self.study("x", _study("Rua São Paulo, nº 2622", "", "Sul/Norte")))
        self.assertIsNone(self.study("x", "Atualização bienal -26.286687° -48.810687°"))

    def test_only_with_a_valid_meter_at_the_same_address_and_direction(self):
        """Ficam de fora: o sentido em conserto (Olinda S/N), o de aferição vencida quando só o oposto vale (São Paulo) e o
        local todo vencido (Florianópolis 2171). Ficam: o que o Inmetro chama por outro sentido (Fallgatter), o cruzamento com
        o sentido escrito junto, "Quinze de Novembro", o traço que o Inmetro perdeu e o "próx." sem "nº"."""
        cams, spots = self.confirmed()
        self.assertEqual(sorted((c.lat, c.lng) for c in cams), sorted([
            (-26.28904, -48.864387), (-26.286687, -48.810687), (-26.340541, -48.816834), (-26.286818, -48.908545),
            (-26.296292, -48.864744), (-26.331332, -48.828381)]))
        first = cams[0]
        self.assertEqual((first.kind, first.limit_kmh, first.source, first.active, first.direction_deg, first.source_ref),
                         (CameraKind.FIXED, 60, "JOINVILLE", True, None, None))
        self.assertEqual(first.streets, ("MARQUES DE OLINDA",))
        self.assertEqual(spots[("SC", "JOINVILLE", "AV. MARQUÊS DE OLINDA, N°2795")], [(-26.28904, -48.864387)])
        self.assertNotIn(("SC", "JOINVILLE", "RUA SÃO PAULO, N°4434"), spots)

    def test_a_limit_the_meter_does_not_confirm_is_left_out(self):
        meters = inmetro.parse([_meter("RUA XV DE NOVEMBRO, N°7558", "04/05/2027", "Aprovado", ("LESTE/OESTE", "40"),
                                       municipio="JOINVILLE", uf="SC")], "SC", date(2026, 11, 8))
        cams, _ = joinville.confirm([self.study("Rua-XV-de-Novembro-no-7.558")], meters)
        self.assertEqual([c.limit_kmh for c in cams], [None])
        meters += inmetro.parse([_meter("RUA XV DE NOVEMBRO, Nº 7558", "04/05/2027", "Aprovado", ("LESTE/OESTE", "60"),
                                        municipio="JOINVILLE", uf="SC")], "SC", date(2026, 11, 8))
        cams, _ = joinville.confirm([self.study("Rua-XV-de-Novembro-no-7.558")], meters)
        self.assertEqual([c.limit_kmh for c in cams], [None])     # uma faixa diz 40 e outra 60

    def test_the_text_of_each_study_is_downloaded_only_once(self):
        asked = []

        def fetch(url):
            asked.append(url)
            return f"estudo {url}".encode()

        def read(urls, today, fetch=fetch, **kw):
            return joinville.texts(urls, raw, today, fetch=fetch, sleep=lambda _: None, **kw)

        def broken(url):
            raise OSError("fora do ar")

        urls = [f"{self.B}{i}.pdf" for i in range(12)]
        with tempfile.TemporaryDirectory() as raw, mock.patch.object(joinville, "pdf_text", lambda b: b.decode()), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(len(read(urls, date(2026, 12, 1))), 12)
            self.assertEqual(read(urls, date(2026, 12, 2))[urls[0]], f"estudo {urls[0]}")
            self.assertEqual(len(asked), 12)
            # um novo que falha é tolerado; os guardados há um mês voltam a ser pedidos, poucos por vez
            del asked[:]
            self.assertEqual(len(read(urls + [self.B + "novo.pdf"], date(2027, 1, 1), fetch=broken)), 12)
            read(urls, date(2027, 1, 1))
            self.assertEqual(len(asked), joinville.REFRESH_PER_RUN)

    def test_too_many_unread_studies_fail_the_source_and_keep_what_was_read(self):
        def fetch(url):
            if url.endswith(("0.pdf", "1.pdf")):
                return b"lido"
            raise OSError("fora do ar")

        urls = [f"{self.B}{i}.pdf" for i in range(20)]
        with tempfile.TemporaryDirectory() as raw, mock.patch.object(joinville, "pdf_text", lambda b: b.decode()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "18 de 20"):
                joinville.texts(urls, raw, date(2026, 12, 1), fetch=fetch, sleep=lambda _: None)
            self.assertEqual(len(joinville.texts(urls[:2], raw, date(2026, 12, 2), fetch=None)), 2)

    def test_stops_asking_a_server_that_is_down_or_after_the_time_budget(self):
        asked = []

        def broken(url):
            asked.append(url)
            raise OSError("fora do ar")

        urls = [f"{self.B}{i}.pdf" for i in range(20)]
        with tempfile.TemporaryDirectory() as raw, mock.patch.object(joinville, "pdf_text", lambda b: b.decode()), \
                contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError):
                joinville.texts(urls, raw, fetch=broken, sleep=lambda _: None)
            self.assertEqual(len(asked), joinville.MAX_FAILURES_IN_A_ROW)
            ticks = iter(range(0, 100000, 200))
            with self.assertRaises(RuntimeError):
                joinville.texts(urls, raw, fetch=lambda u: asked.append(u) or b"t", clock=lambda: next(ticks),
                                sleep=lambda _: None)
            self.assertLessEqual(len(asked), joinville.MAX_FAILURES_IN_A_ROW + 3)


class SantoAndre(unittest.TestCase):
    """Linhas reais da lista de setembro de 2026 (texto no desenho da página, com os espaços encurtados) e registros do
    Inmetro de 08/11/2026."""

    TEXT = """
     Equipamento Fixo de Velocidade:     Latitude:     Longitude:     Faixas     km/h     Registro Inmetro     Série Fabricante     LOCAL
   01     AV. DOM PEDRO II, ALT. Nº 2517 SENTIDO B/C     -23.635123     -46.544184     02     50     5856232     000133     8067057
   03     AV. DOS ESTADOS, 45 METROS APÓS A RUA ITATINGA, SENTIDO MAUÁ/S.A     -23.652100     -46.516166     04     60     14376060     4000015     60107057
   05     AV. DOS ESTADOS. Nº 1211, SENTIDO SA/SCS     -23.610441     -46.544691     04     60     14372958     NR010004     80007057
   06     AV. CESÁRIO BASTOS, ALT. N.º 217 (OPOSTO), SENTIDO CENTRO/BAIRRO     -23.660664     46.534796     01     50     14372319     4000016     60147057
   07     AV. CESÁRIO BASTOS, ALT. N.º 217, SENTIDO BAIRRO/CENTRO     -23.660664     -46.534796     01     50     14372319     4000016     60157057
   16     RUA ORATÓRIO X RUA DARDANELOS, SENTIDO C/B     -23.623618     -46.501288     02     50     12521654     000116     3197057
   18     ESTRADA DO PEDROSO, A 70M DA RUA PINTASSILVA SENTIDO B/C     -23.730291     -46.495517     01     40     14389637     ST00000046     2017057
   19     ESTRADA DO PEDROSO, A 70M DA RUA PINTASSILVA SENTIDO C/B     -23.730291     -46.495517     01     40     14389637     ST00000046     2027057
     Equipamento Fixo de Velocidade: (Lombada Eletrônica)     Latitude:     Longitude:     Faixas     km/h     Registro Inmetro     Série Fabricante     LOCAL
   30     RUA JORGE BERETTA, PRÓX. AO Nº 212 SENTIDO CENTRO/BAIRRO     -23.638976     -46.504419     02     40     14373163     4000019     90177057
Equipamento Fixo de avanço de semáforo vermelho, parada sobre a faixa de pedestes e velocidade     Latitude:     Longitude:     Faixas     km/h     Registro Inmetro     Série Fabricante     LOCAL
   31     AV. CAPITÃO MÁRIO TOLEDO DE CAMARGO X RUA DO AMARO SENT. C/B     -23692717     46.507112     03     50     14373014     NR010001     3507057
   37     RUA ANA NERI X ALAMEDA MÉXICO, SENTIDO BAIRRO/CENTRO     -23627637     46.532052     01     40     10562288     000214     3157057
   41     RUA ANA NERI X ALAMEDA MÉXICO, SENTIDO CENTRO/BAIRRO     -23627637     46.532052     01     40     10562288     000214     3167057
   45     AV. SANTOS DUMONT X RUA TAMOIOS SENT. B/C     -23.666253     -46.520745     03     60     14390011     4000003     60027057
     03     60     14390012     4000004     60037057
Equipamento Fixo de avanço de semáforo vermelho e parada sobre a faixa de pedestres     Latitude:     Longitude:     Faixas     Série Fabricante     LOCAL
   50     VIADUTO PRES. CASTELO BRANCO X AV. DOS ESTADOS SENT. C/B     -23.638339     -46.535186     03     000494     7047057
   59     AV. SANTOS DUMONT X AV. FIRESTONE SENT. MAUÁ/S.A     -23.665200     -46.517041     03     011357     40307057
   67     RUA LUÍS PINTO FLÁQUER X RUA GAL. GLICÉRIO - SENTIDO: C/B     -23.656790     46.524150     03     100025     40387077
   69     AV. SANTOS DUMONT X AV. FIRESTONE - SENTIDO: C/B     -23.665470     -46.571560     02     100022     40397057
     02     100023     40407057
Equipamento Fixo não metrológico para restrição de caminhões     Latitude:     Longitude:     Faixas     Série Fabricante     LOCAL
   75     AV. ENG. OLAVO ALAYSIO DE LIMA, ALT. DO Nº 44 SENT. C/B     -23632369     -46.536719     01     000007     5027057
   76     RUA ADELINO FONTOURA X AV. QUEIRÓS FILHO SENT.B/C     -23685114     -46.499179     01     000375     50047057
   77     RUA ADELINO FONTOURA X AV. QUEIRÓS FILHO SENT.C/B     -23685114     -46.499179     01     000375     50047057
Ponto de coletas de imagens - PCLI (MURALHA)     Latitude:     Longitude:     Faixas
   01     VIADUTO ROTARY (AV. LIONS) X AV. PRESTES MAIA – SENT. SBC/SA     -23.660105     -46.555830     04
   02     AV. PRESTES MAIA X VIADUTO ROTARY (AV. LIONS) – SENT. AS/SBC     -23.659989     -46.555855     03
"""

    PAGE = ('<a href="https://portais.santoandre.sp.gov.br/observatoriomob/wp-content/uploads/sites/14/2026/09/'
            'Portal-do-Transito-Equipamentos-de-Fiscalizacao-Eletronica.pdf">Lista</a>')

    def rows(self):
        return {r.number: r for r in santo_andre.parse_rows(self.TEXT)}

    def test_the_link_of_the_list(self):
        self.assertTrue(santo_andre.pdf_link(self.PAGE).endswith("/2026/09/Portal-do-Transito-Equipamentos-de-Fiscalizacao-Eletronica.pdf"))
        for page in ("<a href='x'>nada</a>", self.PAGE + self.PAGE.replace("/09/", "/10/")):
            with self.assertRaises(RuntimeError):
                santo_andre.pdf_link(page)

    def test_each_section_says_what_the_equipment_does(self):
        rows = self.rows()
        self.assertEqual(len(rows), 20)                                      # os pontos da muralha não entram
        self.assertEqual({n: (r.kind, r.limit_kmh, r.serials, r.code) for n, r in rows.items() if n in ("01", "30", "45", "50", "75")}, {
            "01": (santo_andre.SPEED, 50, ("000133",), "8067057"),
            "30": (santo_andre.SPEED, 40, ("4000019",), "90177057"),
            "45": (santo_andre.SPEED_AND_LIGHT, 60, ("4000003", "4000004"), "60027057"),   # duas linhas no PDF
            "50": (santo_andre.LIGHT, None, (), "7047057"),
            "75": (santo_andre.TRUCK, None, (), "5027057")})

    def test_coordinates_typed_without_the_sign_or_the_point(self):
        rows = self.rows()
        self.assertEqual([(rows[n].lat, rows[n].lng) for n in ("06", "31", "01")],
                         [(-23.660664, -46.534796), (-23.692717, -46.507112), (-23.635123, -46.544184)])

    def test_a_list_read_short_is_an_error(self):
        for text in (self.TEXT + "Total de locais fiscalizados: 79", "Equipamento Fixo de Velocidade:"):
            text = text.replace("Ponto de coletas de imagens - PCLI (MURALHA)", "")
            with self.assertRaises(RuntimeError):
                santo_andre.parse_rows(text)

    def test_one_radar_per_point_and_the_other_offences_apart(self):
        rows = santo_andre.parse_rows(self.TEXT)
        radars = {c.source_ref[1]: (c, serials) for c, serials in santo_andre.radars(rows)}
        self.assertEqual(len(radars), 14)
        self.assertNotIn("60157057", radars)                                 # o outro sentido da Cesário Bastos
        self.assertNotIn("2027057", radars)
        camera, serials = radars["3157057"]                                  # os dois sentidos da Ana Neri num ponto só
        self.assertEqual((camera.kind, camera.limit_kmh, serials, camera.streets),
                         (CameraKind.FIXED, 40, ("000214",), ("ANA NERI", "MEXICO")))
        self.assertEqual((radars["7047057"][0].kind, radars["7047057"][0].limit_kmh), (CameraKind.RED_LIGHT, None))
        others = santo_andre.enforcement(rows)
        self.assertEqual(sorted((e.kind, e.source_ref[1]) for e in others if e.kind == "TRUCK_RESTRICTION"),
                         [("TRUCK_RESTRICTION", "50047057"), ("TRUCK_RESTRICTION", "5027057")])
        self.assertEqual(sum(e.kind == "STOP_ON_CROSSWALK" for e in others), 7)          # 31, 37+41, 45, 50, 59, 67 e 69
        self.assertEqual({e.source for e in others}, {"SANTO-ANDRE:CAM"})

    def test_reads_the_list_and_keeps_only_what_the_inmetro_confirms(self):
        """A Dom Pedro II (01) tem a aferição vencida em 2023 e fica de fora; a da Itatinga (03) está em dia."""
        def record(local, until, serial):
            return {"SiglaUf": "SP", "Municipio": "SANTO ANDRÉ", "LocalVerificacao": local, "TipoMedidor": "Fixo",
                    "DataValidade": until, "UltimoResultado": "Aprovado",
                    "Faixas": [{"Sentido": "BAIRRO/CENTRO", "VelocidadeNominal": "60", "NumeroSerie": serial}]}
        meters = inmetro.parse([record("AV. DOM PEDRO II, ALT. DO Nº 2.517", "20/09/2023", "000133"),
                                record("AV. DOS ESTADOS, À 45M. APÓS A RUA ITATINGA", "02/07/2027", "4000015")],
                               "SP", date(2026, 11, 8))
        santo_andre._rows.cache_clear()
        self.addCleanup(santo_andre._rows.cache_clear)
        with mock.patch.object(santo_andre, "get_text", return_value=self.PAGE), \
                mock.patch.object(santo_andre, "get_bytes", return_value=b"pdf") as pdf, \
                mock.patch.object(santo_andre, "pdf_layout_text", return_value=self.TEXT):
            ctx = BuildContext(tempfile.mkdtemp())
            ctx._meters = meters
            data = santo_andre.fetch(ctx)
            self.assertTrue(santo_andre.load_other_cameras())
        self.assertEqual(pdf.call_count, 1)
        refs = {c.source_ref[1] for c in data.cameras}
        self.assertNotIn("8067057", refs)
        self.assertIn("60107057", refs)
        self.assertEqual(len(data.cameras), 13)
        self.assertEqual(list(data.meter_spots.values()), [[(-23.6521, -46.516166)]])


if __name__ == "__main__":
    unittest.main()
