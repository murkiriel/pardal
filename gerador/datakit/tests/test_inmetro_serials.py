"""O medidor do Inmetro pela série que a lista da prefeitura traz (inmetro_serials.py). As linhas são das listas de Santo André
(setembro de 2026) e de São Luís (fevereiro de 2026; o caso do medidor registrado na cidade vizinha), e os medidores, registros
do Inmetro de 08/11/2026.

    python -m unittest discover -s datakit/tests -t .
"""
import contextlib
import io
import unittest
from datetime import date

from datakit import inmetro_serials
from datakit.common import Camera
from datakit.common.address import cited_streets
from datakit.sources import inmetro


def _record(uf, city, local, until, serial, *speeds):
    return {"SiglaUf": uf, "Municipio": city, "LocalVerificacao": local, "TipoMedidor": "Fixo", "DataValidade": until,
            "UltimoResultado": "Aprovado", "Faixas": [{"Sentido": "BAIRRO/CENTRO", "VelocidadeNominal": v, "NumeroSerie": serial}
                                                      for v in speeds]}


SP = [
    _record("SP", "SANTO ANDRÉ", "AV. DOS ESTADOS, À 45M. APÓS A RUA ITATINGA", "02/07/2027", "4000015", "60", "60", "60", "60"),
    _record("SP", "SANTO ANDRÉ", "AV. DOM PEDRO II, ALT. DO Nº 2.517", "20/09/2023", "000133", "0", "0"),
    _record("SP", "JAÚ", "SP 225 KM 199 + 400 METROS", "10/11/2026", "00133", "40", "40", "40"),
    _record("SP", "SANTO ANDRÉ", "Av. SANTOS DUMONT X Rua TAMOIOS", "04/12/2026", "4000003", "0", "0", "0"),
    _record("SP", "SANTO ANDRÉ", "AV. SANTOS DUMONT X RUA TAMOIOS", "15/03/2024", "4000003", "60", "60", "60"),
    _record("SP", "SANTO ANDRÉ", "RUA JORGE BERETTA, PRÓX nº 212", "19/07/2027", "4000019", "50", "50"),
    _record("SP", "SANTO ANDRÉ", "AV. DR. CESÁRIO BASTOS", "09/12/2026", "4000016", "50", "50"),
]
MA = [
    _record("MA", "SÃO JOSÉ DE RIBAMAR", "Av. Guajajaras x Estrada de Ribamar (Forquilha)", "22/04/2026", "D0278", "60", "60", "60"),
    _record("MA", "SÃO LUÍS", "Av. Jerônimo de Albuq. - Cohab Próx. Terminal Cohab", "19/03/2027", "D0259", "60", "60", "60"),
]


def camera(local, lat, lng, limit):
    return Camera(lat, lng, limit_kmh=limit, source="LISTA", streets=cited_streets(local))


ITATINGA = (camera("AV. DOS ESTADOS, 45 METROS APÓS A RUA ITATINGA, SENTIDO MAUÁ/S.A", -23.6521, -46.516166, 60), ["4000015"])
PEDRO_II = (camera("AV. DOM PEDRO II, ALT. Nº 2517 SENTIDO B/C", -23.635123, -46.544184, 50), ["000133"])
TAMOIOS = (camera("AV. SANTOS DUMONT X RUA TAMOIOS SENT. B/C", -23.666253, -46.520745, 60), ["4000003"])
BERETTA = (camera("RUA JORGE BERETTA, PRÓX. AO Nº 212 SENTIDO CENTRO/BAIRRO", -23.638976, -46.504419, 40), ["4000019"])
FORQUILHA = (camera("Av. Guajajaras x Estrada de Ribamar", -2.55255, -44.219853, 60), ["D0278"])
COHAB = (camera("Av. Jerônimo de Albuquerque( Em frente o terminal de integração)", -2.543243, -44.217568, 60), ["D0259"])


class Serials(unittest.TestCase):
    def check(self, listed, records=SP, uf="SP", cities=("SANTO ANDRE",), today=date(2026, 11, 8)):
        """(o limite de cada radar da lista que entra, ou "fora"; pontos dos medidores; o que saiu no registro)."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cams, spots = inmetro_serials.check(listed, inmetro.parse(records, uf, today), uf, cities)
        self.assertTrue(all(c.active for c in cams))
        got = {(c.lat, c.lng): c.limit_kmh for c in cams}
        return [got.get((c.lat, c.lng), "fora") for c, _ in listed], spots, out.getvalue()

    def test_the_serial_is_the_same_with_or_without_zeros_and_marks(self):
        self.assertEqual([inmetro.serial_key(s) for s in ("000369", " 369", "NR010004", "00460-e", "FLSSD2206A00599", "0")],
                         ["369", "369", "NR010004", "460E", "FLSSD2206A00599", ""])
        meters = inmetro.parse([_record("SP", "SANTO ANDRÉ", "RUA A", "", "", "50"), SP[0]], "SP", date(2026, 11, 8))
        self.assertEqual([(m.city, m.serials) for m in meters], [("SANTO ANDRE", ()), ("SANTO ANDRE", ("4000015",))])

    def test_only_a_meter_in_date_lets_the_radar_in(self):
        """O medidor de mesma série em Jaú é outro. Com a aferição nova, o radar volta sozinho; sem velocidade no
        registro ("0"), o limite fica o da lista. Vencido, fica de fora, e não como inativo."""
        got, spots, _ = self.check([ITATINGA, PEDRO_II, TAMOIOS])
        self.assertEqual(got, [60, "fora", 60])
        self.assertEqual(spots, {("SP", "SANTO ANDRÉ", "AV. DOS ESTADOS, À 45M. APÓS A RUA ITATINGA"): [(-23.6521, -46.516166)],
                                 ("SP", "SANTO ANDRÉ", "Av. SANTOS DUMONT X Rua TAMOIOS"): [(-23.666253, -46.520745)]})
        renewed = _record("SP", "SANTO ANDRÉ", "AV. DOM PEDRO II, ALT. DO Nº 2.517", "20/11/2027", "133", "50", "50")
        self.assertEqual(self.check([PEDRO_II], [*SP, renewed])[0], [50])

    def test_a_limit_the_valid_meter_denies_is_dropped(self):
        got, _, log = self.check([BERETTA])
        self.assertEqual(got, [None])
        self.assertIn("a lista diz 40 km/h e o medidor do Inmetro, 50; sai sem limite", log)
        self.assertEqual(self.check([BERETTA], today=date(2027, 12, 1))[0], ["fora"])
        two = _record("SP", "SANTO ANDRÉ", "RUA JORGE BERETTA, PRÓX nº 212", "19/07/2027", "4000019", "50", "40")
        self.assertEqual(self.check([BERETTA], [two])[0], [40])

    def test_without_its_meter_the_list_stands(self):
        """Série que o Inmetro não tem, e o medidor registrado noutra rua: o equipamento mudou de lugar, e a leitura
        dele não vale para o endereço antigo nem o põe ali."""
        moved = _record("SP", "SANTO ANDRÉ", "AV. PRESTES MAIA X RUA DAS FIGUEIRAS", "02/07/2027", "4000015", "50")
        for records in ([], [moved]):
            self.assertEqual(self.check([ITATINGA], records)[:2], ([60], {}))

    def test_the_two_directions_of_one_meter(self):
        """O medidor da Cesário Bastos lê os dois sentidos, em duas linhas da lista com a mesma coordenada."""
        both = [(camera(f"AV. CESÁRIO BASTOS, ALT. N.º 217{x}", -23.660664, -46.534796, 50), ["4000016"])
                for x in (" (OPOSTO), SENTIDO CENTRO/BAIRRO", ", SENTIDO BAIRRO/CENTRO")]
        got, spots, _ = self.check(both)
        self.assertEqual((got, list(spots.values())), ([50] * 2, [[(-23.660664, -46.534796)]]))

    def test_the_meter_may_be_registered_in_the_next_town(self):
        """A Forquilha fica na divisa: o Inmetro a põe em São José de Ribamar."""
        cities = ("SAO LUIS", "SAO JOSE DE RIBAMAR")
        self.assertEqual(self.check([FORQUILHA, COHAB], MA, "MA", cities)[0], ["fora", 60])
        self.assertEqual(self.check([FORQUILHA, COHAB], MA, "MA", ("SAO LUIS",))[0], [60, 60])


if __name__ == "__main__":
    unittest.main()
