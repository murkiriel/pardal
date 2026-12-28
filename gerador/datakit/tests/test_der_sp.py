"""DER-SP: o limite de cada radar pelo radares.xml da página "Localização de radares".

Os registros são reais (radares.xml, radares.xlsx e recursos.xlsx da Artesp, baixados em 2026-12-24; os
medidores, da cópia do Inmetro de 2026-11-08).

    python -m unittest discover -s datakit/tests -t .
"""
import io
import unittest
from unittest import mock

import openpyxl

from datakit import failures, inmetro_status
from datakit.common import Camera, CameraKind
from datakit.common.lrs import SnvRoutes
from datakit.common.model import absorb_osm, merge_cross_agency
from datakit.sources import der_sp

# Um registro inteiro, como vem no arquivo; os outros só mudam os campos que a leitura usa.
RECORD = """
  <radares>
    <RAD_CODIGO>4039</RAD_CODIGO>
    <KmInicial>{km}</KmInicial>
    <KmFinal>{km}</KmFinal>
    <Orientacao>{way}</Orientacao>
    <Latitude>{lat}</Latitude>
    <Longitude>{lng}</Longitude>
    <Municipio>Bragança Paulista</Municipio>
    <Regional>CGR-01</Regional>
    <TipoRadar>{kind}</TipoRadar>
    <Rodovia>{road}</Rodovia>
    <Denominacao>Pedro Astenori Marigliani (Capitão Bardoíno)</Denominacao>
    <TRECHO1 />
    <NUMERO_DER>1707</NUMERO_DER>
    <tra_numero_der>{code}</tra_numero_der>
    <rad_vel_regul>{speed}</rad_vel_regul>
    <RAD_horario>24h</RAD_horario>
    <trc_serie>1804</trc_serie>
    <trc_em_operacao>{working}</trc_em_operacao>
    <rad_ativo>Ativo</rad_ativo>
    <rad_arquivo>SP008Km096,860Ass.2025.pdf</rad_arquivo>
    <rad_dt_cadastro>2025-08-12T16:36:38.99-03:00</rad_dt_cadastro>
  </radares>"""


def _record(code, road, km, way, lat, lng, speed, working="true", kind="Controlador"):
    return RECORD.format(code=code, road=road, km=km, way=way, lat=lat, lng=lng, speed=speed, working=working, kind=kind)


def _xml(*records):
    return ('<?xml version="1.0" standalone="yes"?>\n<NewDataSet>' + "".join(records) + "\n</NewDataSet>").encode()


BRAGANCA = _record("CEV250003", "SP 008", "96.860", "Norte e Sul", "-22.9102930", "-46.5464380", "060/060 Km/h")
ACCESS = _record("CEC250026", "SPA 009/010", "8.410", "Leste e Oeste", "-22.9340000", "-46.5110990", "060/060 Km/h")
JANDIRA = _record("17634", "SPA 032/280", "0.300", "Oeste", "-23.5151354", "-46.9261481", "060/060 Km/h")
# SP 255 km 78,95: o equipamento de 2025 saiu, e o que entrou no lugar em dezembro de 2026 tem outro limite
ARARAQUARA_OLD = _record("17573", "SP 255", "78.950", "Sul", "-21.7999637", "-48.1434861", "100/080 Km/h", "false")
ARARAQUARA_NEW = _record("CEV260527", "SP 255", "78.950", "Sul", "-21.8000090", "-48.1436620", "090/080 Km/h")
# o medidor de mesma série está no Inmetro com 40 (e o estudo técnico do DER diz 40)
JANDIRA_BUMP = _record("REV250063", "SP 274", "34.764", "Leste e Oeste", "-23.5530340", "-46.8983440", "060/060 Km/h",
                       kind="Redutor")
# o medidor de mesma série está no Inmetro com 90, o limite do veículo pesado
VERA_CRUZ = _record("17377", "SP 294", "434.000", "Leste", "-22.1358338", "-49.4950100", "110/090 Km/h")
# a praça de pedágio de Dobrada: o limite do radar de lá é 40, e o medidor válido mais perto (km 307,87) é de 100
TOLL_S = _record("17608", "SP 326", "307.600", "Sul", "-21.5576640", "-48.3326930", "040/040 Km/h", kind="Redutor")
TOLL_N = _record("17609", "SP 326", "307.600", "Norte", "-21.5576640", "-48.3326930", "040/040 Km/h", kind="Redutor")
PORTABLE = _record("", "SP 019", "1.800", "Norte", "", "", "080/080 km/h", "", "Portátil")
RED_LIGHT = _record("20394", "SP 326", "307.600", "Sul", "-21.5576640", "-48.3326930", "000/000 Km/h", "false",
                    "Equipamento Não metrológico")

OWN_HEADER = ("Tipo", "Código", "Rodovia", "Tipo da Rodovia", "Km", "Faixas", "Município", "Cancelamento", "Coordenadas")
ARTESP_HEADER = ("Desc_Componente", "Rodovia", "Localizacao", "Sentido", "Latitude", "Longitude", "Cod_Status")
FIXED = "Medidor de Velocidade (Radar Fixo)"


def _xlsx(header, *rows):
    wb = openpyxl.Workbook()
    for row in (header, *rows):
        wb.active.append(row)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


class RegulatedSpeed(unittest.TestCase):
    def test_light_and_heavy_vehicle(self):
        self.assertEqual([der_sp.regulated_speed(t) for t in ("090/080 Km/h", "120/090 Km/h", "080/080 km/h")],
                         [(90, 80), (120, 90), (80, 80)])

    def test_blank_zero_and_impossible_values_are_no_limit(self):
        """No arquivo de 2026-12-24: 352 vazios e 55 "000/000" (equipamento que não mede velocidade), e um "100/800"."""
        for text in (None, "", "000/000 Km/h", "100/800 Km/h", "080/090 Km/h", "095/080 Km/h", "80 km/h"):
            self.assertEqual(der_sp.regulated_speed(text), (None, None), text)


class ParseListing(unittest.TestCase):
    def test_reads_the_fixed_radars_only(self):
        """Radar portátil (local sem coordenada) e equipamento que não mede velocidade ficam de fora."""
        got = der_sp.parse_listing(_xml(BRAGANCA, ARARAQUARA_OLD, PORTABLE, RED_LIGHT))
        self.assertEqual(got, [
            der_sp.Listed("CEV250003", "SP008", 96.86, (-22.910293, -46.546438), None, 60, 60, True),
            der_sp.Listed("17573", "SP255", 78.95, (-21.7999637, -48.1434861), "S", 100, 80, False),
        ])

    def test_position_outside_brazil_is_dropped(self):
        """Longitude sem o sinal: o equipamento fica, mas não casa com nenhum radar."""
        got = der_sp.parse_listing(_xml(_record("1", "SP 318", "237.072", "Sul", "-21.9753", "47.8889", "080/080 Km/h")))
        self.assertIsNone(got[0].pos)

    def test_listing_without_the_speeds_is_an_error(self):
        """Campo que mudou de nome não pode apagar os limites em silêncio."""
        with self.assertRaises(ValueError):
            der_sp.parse_listing(_xml(BRAGANCA, ACCESS).replace(b"rad_vel_regul", b"velocidade"))
        with self.assertRaises(ValueError):
            der_sp.parse_listing(_xml())


class LimitOfAPoint(unittest.TestCase):
    def _limit(self, records, *args):
        return der_sp.only_limit(der_sp.Listing(der_sp.parse_listing(_xml(*records))).at(*args))[0]

    def test_names_are_the_same_in_every_list(self):
        self.assertEqual([der_sp.equipment_code(c) for c in ("00017549", 17549, 17549.0, "CEV250003", None)],
                         ["17549", "17549", "17549", "CEV250003", ""])
        self.assertEqual([der_sp.road_name(r) for r in ("SP 255", "SP255", "SPA 009/010", "SPA009/010", None)],
                         ["SP255", "SP255", "SPA009010", "SPA009010", ""])
        self.assertEqual([der_sp.km_value(k) for k in ("km 060+550", 96.86, 73, "0.3", None, "")],
                         [60.55, 96.86, 73.0, 0.3, None, None])

    def test_same_code_road_km_and_position(self):
        here = (-22.910293, -46.546438)
        self.assertEqual(self._limit([BRAGANCA], "CEV250003", "SP008", 96.86, here, None), 60)
        self.assertIsNone(self._limit([BRAGANCA], "CEV250003", "SP008", 97.2, here, None))      # outro km
        self.assertIsNone(self._limit([BRAGANCA], "CEV250003", "SP063", 96.86, here, None))     # outra rodovia
        self.assertIsNone(self._limit([BRAGANCA], "CEV250003", "SP008", None, here, None))

    def test_wrong_position_does_not_bring_the_limit(self):
        """A planilha põe o radar do acesso SPA 032/280 (60 km/h) a 3,4 km dele, em cima da SP-280, que é de 120."""
        self.assertIsNone(self._limit([JANDIRA], "17634", "SPA032280", 0.3, (-23.51698, -46.959774), "O"))

    def test_replaced_equipment_gives_the_new_limit(self):
        args = ("SP255", 78.95, (-21.799659, -48.142533), "S")   # a posição da lista da Artesp
        self.assertEqual(self._limit([ARARAQUARA_OLD, ARARAQUARA_NEW], "17573", *args), 90)
        self.assertEqual(self._limit([ARARAQUARA_OLD, ARARAQUARA_NEW], "", *args), 90)
        self.assertEqual(self._limit([ARARAQUARA_OLD], "17573", *args), 100)   # sem o novo, o que se sabe

    def test_two_possible_limits_are_no_limit(self):
        other = ARARAQUARA_NEW.replace("090/080", "110/090").replace("CEV260527", "CEV260999")
        self.assertIsNone(self._limit([ARARAQUARA_NEW, other], "", "SP255", 78.95, (-21.799659, -48.142533), "S"))

    def test_heavy_vehicle_limit_goes_along(self):
        """O do pesado só serve para reconhecer o medidor do Inmetro; dois diferentes: o menor."""
        listing = der_sp.parse_listing(_xml(VERA_CRUZ, VERA_CRUZ.replace("110/090", "110/080")))
        self.assertEqual(der_sp.only_limit(listing[:1]), (110, 90))
        self.assertEqual(der_sp.only_limit(listing), (110, 80))
        self.assertEqual(der_sp.only_limit([]), (None, None))

    def test_without_the_code_the_direction_has_to_match(self):
        here = ("SP326", 307.6, (-21.55758, -48.33308))
        self.assertEqual(self._limit([TOLL_S], "", *here, "S"), 40)
        self.assertIsNone(self._limit([TOLL_S], "", *here, "N"))
        self.assertEqual(self._limit([TOLL_S, TOLL_N], "", *here, None), 40)   # "Interno", "Central": os dois, se concordam

    def test_radar_without_a_speed_does_not_hide_the_one_beside_it(self):
        blank = _record("17607", "SP 326", "307.600", "Sul", "-21.5576640", "-48.3326930", "100/800 Km/h")
        self.assertEqual(self._limit([blank] + [TOLL_S] * 5, "", "SP326", 307.6, (-21.55758, -48.33308), "S"), 40)


class Load(unittest.TestCase):
    OWN = _xlsx(OWN_HEADER,
                ("CEV", "CEV250003", "SP 008", "Eixo", 96.86, "N-1, S-1", "BRAGANCA PAULISTA", None, "-22.910293, -46.546438"),
                ("CEC", "CEC250026", "SPA 009/010", "Acesso", 8.41, "L-1, O-1", "BRAGANCA PAULISTA", None, "-22.934000, -46.511099"),
                ("CEV", "00017634", "SPA 032/280", "Acesso", 0.3, "O-1, O-2", "JANDIRA", None, "-23.516980, -46.959774"),
                ("REV", "REV250063", "SP 274", "Eixo", 34.764, "L-1, O-1", "JANDIRA", None, "-23.553034, -46.898344"),
                ("CEV", "00017377", "SP 294", "Eixo", 434, "L-1", "VERA CRUZ", None, "-22.135834, -49.495010"))
    ARTESP = _xlsx(ARTESP_HEADER,
                   ("Pedágio", "SP326", "km 307+600", "Central", "-21.55758", "-48.33308", "Ativo"),
                   (FIXED, "SP326", "km 307+600", "Norte", "-21.55758", "-48.33308", "Ativo"),
                   (FIXED, "SP255", "km 078+950", "Sul", "-21.799659", "-48.142533", "Inativo"))
    LISTING = _xml(BRAGANCA, ACCESS, JANDIRA, ARARAQUARA_OLD, ARARAQUARA_NEW, JANDIRA_BUMP, VERA_CRUZ, TOLL_S, TOLL_N,
                   PORTABLE, RED_LIGHT)

    def _load(self, listing=LISTING, artesp=ARTESP):
        files = {der_sp.ARTESP_XLSX: artesp, der_sp.DER_SP_OWN_XLSX: self.OWN, der_sp.DER_SP_LISTING_XML: listing}

        def get(url):
            if files[url] is None:
                raise ConnectionError("fora do ar")
            return files[url]
        with mock.patch.object(der_sp, "get_bytes", get):
            return der_sp.load("/nada")

    def test_both_lists_take_the_limit(self):
        cams, limits = self._load()
        self.assertEqual([(c.lat, c.limit_kmh, c.road_km, c.active, c.source) for c in cams], [
            (-21.55758, 40, (("SP", 326), 307.6), True, "DER-SP"),
            (-21.799659, 90, (("SP", 255), 78.95), True, "DER-SP"),   # "Inativo", mas com radar novo: ver Situation
            (-22.910293, 60, (("SP", 8), 96.86), True, "DER-SP"),
            (-22.934, 60, None, True, "DER-SP"),                    # acesso: não casa com o Inmetro, mas casa aqui
            (-23.51698, None, None, True, "DER-SP"),                # posição errada na planilha
            (-23.553034, 60, (("SP", 274), 34.764), True, "DER-SP"),
            (-22.135834, 110, (("SP", 294), 434.0), True, "DER-SP"),
        ])
        self.assertEqual(limits, [])

    def test_valid_meter_with_another_limit_takes_it_away(self):
        """O medidor válido do mesmo km é a segunda fonte oficial. Se ele mostra o limite do veículo leve ou o do
        pesado, o da lista fica; se mostra um terceiro número, uma das duas errou, e sai sem limite."""
        cams, _ = self._load()
        meters = {(("SP", 274), "SP"): [(34.764, True, 40)], (("SP", 294), "SP"): [(434.0, True, 90)],
                  (("SP", 326), "SP"): [(307.87, True, 100)],          # outro radar, 270 m adiante: não desmente
                  (("SP", 8), "SP"): [(96.86, False, 40)]}             # aferição vencida: não desmente
        out, stats = inmetro_status.apply(cams, "SP", meters, SnvRoutes({}), {})
        self.assertEqual([(c.road_km[0][1], c.limit_kmh) for c in out if c.road_km],
                         [(326, 40), (255, 90), (8, 60), (274, None), (294, 110)])
        self.assertEqual([c.active for c in out], [c.active for c in cams])
        self.assertEqual((stats["limits_dropped"], stats["limits_filled"]), (1, 0))
        # no DER-SP o radar do OSM não desempata: quem decide é o estudo técnico, à mão (correcoes.csv)
        jandira = next(c for c in cams if c.road_km and c.road_km[0] == ("SP", 274))
        beside = inmetro_status.Witnesses([Camera(jandira.lat, jandira.lng, limit_kmh=60)])
        self.assertIsNone(inmetro_status.apply([jandira], "SP", meters, SnvRoutes({}), {}, beside)[0][0].limit_kmh)

    def test_limit_from_another_source_is_not_taken_away(self):
        """O limite herdado do OSM não vem com o do pesado: o medidor não o tira (como já era). O da própria fonte
        segue com ela na mescla."""
        plain = Camera(-23.553034, -46.898344, CameraKind.FIXED, None, "DER-SP", True, road_km=(("SP", 274), 34.764))
        osm = Camera(-23.55304, -46.89835, CameraKind.FIXED, 60, "OSM")
        meters = {(("SP", 274), "SP"): [(34.764, True, 40)]}
        (merged,), _, _ = absorb_osm([plain], [osm])
        self.assertEqual((merged.limit_kmh, merged.heavy_kmh), (60, None))
        self.assertEqual(inmetro_status.apply([merged], "SP", meters, SnvRoutes({}), {})[0][0].limit_kmh, 60)
        own = Camera(-23.553034, -46.898344, CameraKind.FIXED, 60, "DER-SP", True, road_km=plain.road_km, heavy_kmh=60)
        other = Camera(-23.55304, -46.89835, CameraKind.FIXED, None, "CET-SP", True, direction_deg=90)
        (joined,), n = merge_cross_agency([own, other])
        self.assertEqual((n, joined.limit_kmh, joined.heavy_kmh), (1, 60, 60))
        self.assertIsNone(inmetro_status.apply([joined], "SP", meters, SnvRoutes({}), {})[0][0].limit_kmh)

    def test_missing_listing_is_a_failure_of_the_source(self):
        """Falha com o nome da fonte na frente: source_cache.load troca tudo pela última leitura boa, que tem os
        limites. Sem cópia nem edição, os radares seguem sem eles e a publicação é barrada."""
        mark = failures.mark()
        cams, _ = self._load(listing=None)
        got = failures.since(mark)
        failures.discard(got)
        self.assertEqual([m.split(":")[0] for m in got], ["DER-SP (radares.xml, limites)"])
        self.assertEqual({c.limit_kmh for c in cams}, {None})
        self.assertEqual(len(cams), 7)


class Situation(unittest.TestCase):
    """A situação na lista da Artesp, com as linhas de 2026-12-24."""
    PLACE = "Ponto Inativo de Operação de Radar Fixo"
    CATANDUVA = _record("CEV260549", "SP 323", "40.260", "Sul", "-21.0943200", "-48.6765300", "100/080 Km/h")

    def _load(self, *rows, listing):
        files = {der_sp.ARTESP_XLSX: _xlsx(ARTESP_HEADER, *rows), der_sp.DER_SP_OWN_XLSX: _xlsx(OWN_HEADER),
                 der_sp.DER_SP_LISTING_XML: _xml(*listing)}
        with mock.patch.object(der_sp, "get_bytes", files.__getitem__):
            return [(c.active, c.limit_kmh) for c in der_sp.load("/nada")[0]]

    def test_place_that_had_a_radar_is_inactive(self):
        """"Sem Telemetria" é também a situação de radar que funciona: quem diz que não há mais radar é a descrição."""
        got = self._load((self.PLACE, "SP127", "km 131+000", "Sul", "-23.4474", "-47.9533", "Sem Telemetria"),
                         (FIXED, "SP326", "km 307+600", "Norte", "-21.55758", "-48.33308", "Sem Telemetria"),
                         listing=[BRAGANCA, TOLL_N])
        self.assertEqual(got, [(False, None), (True, 40)])

    def test_place_with_a_working_radar_is_active(self):
        """A lista do DER, mais nova, tem radar em operação no ponto: o lugar inativo e o radar "Inativo" voltam."""
        rows = ((self.PLACE, "SP323", "km 040+260", "Sul", "-21.0951", "-48.6763", "Sem Telemetria"),
                (FIXED, "SP255", "km 078+950", "Sul", "-21.799659", "-48.142533", "Inativo"))
        self.assertEqual(self._load(*rows, listing=[self.CATANDUVA, ARARAQUARA_OLD, ARARAQUARA_NEW]),
                         [(True, 100), (True, 90)])
        # só o equipamento que saiu: continua inativo
        self.assertEqual(self._load(*rows, listing=[ARARAQUARA_OLD]), [(False, None), (False, 100)])

    def test_active_radar_missing_from_the_listing_stays_active(self):
        """A falta na lista do DER não desliga radar nenhum."""
        row = (FIXED, "SP021", "km 010+000", "Sul", "-23.50", "-46.80", "Ativo")
        self.assertEqual(self._load(row, listing=[BRAGANCA]), [(True, None)])


if __name__ == "__main__":
    unittest.main()
