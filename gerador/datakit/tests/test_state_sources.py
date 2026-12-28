"""Testes puros das fontes de 2026-11-08 (AGETO-TO, Detran-MA, DER-SE, SEINFRA-BA, Transalvador,
SEMTRAN Porto Velho), da de 2026-11-17 (Mogi das Cruzes) e da reserva da CET pelo CSV do GitHub. Os
textos são trechos das publicações reais (o dos PDFs, como o pypdf os extrai).

    python -m unittest discover -s datakit/tests -t .
"""
import json
import os
import tempfile
import unittest
from datetime import date
from unittest import mock

import requests

from datakit import source_cache
from datakit.common import Camera, CameraKind
from datakit.context import SourceData
from datakit.sources import ageto_to, cet_sp, der_se, detran_ma, mogi_sp, seinfra_ba, semtran_pvh, transalvador


def _rows(cams):
    return [(c.lat, c.lng, c.kind, c.limit_kmh, c.source, c.active) for c in cams]


class AgetoTo(unittest.TestCase):
    TEXT = (
        "LOCAL Km COORDENADAS MUNICÍPIO TIPO DE \nEQUIPAMENTO VELOC. FAIXAS N° Série Nº INMETRO\n"
        "TO-050  367,5 -12.641756, -47.119498 ARRAIAS BARREIRA ELETRÔNICA 60 2 0001 15.009.069\n"
        "TO-445 12,1 -9.673411, -48.389631 MIRACEMA DO \nTOCANTINS BARREIRA ELETRÔNICA 50 2 0014 00.000.369\n"
        "TO-050 17,4 -10.333256, -48.298925 PALMAS RADAR MISTO 60 2 0006 15.009.071\n"
        "TO-080 56,5 -10.132743, -48.849219PARAÍSO DO TOCANTINS RADAR FIXO 80 2 D0246 00.000.817\n"
        "TO-010    709      -5.70112° -48.140744°     ARAGUATINS          RADAR FIXO          80       2\n"
        "TO-080   119,2    -9.8140121 -49.20464                           RADAR FIXO          60       2\n"
        "TO-050 17,4 -10.333256, -48.298925 PALMAS RADAR MISTO 60 2 0006 15.009.071\n"   # repetido
    )

    def test_reads_every_row_layout(self):
        """Município quebrado em duas linhas, colado na longitude ou ausente, coordenada com "°" e
        sem vírgula: todos entram; barreira eletrônica e radar misto também medem velocidade."""
        self.assertEqual(_rows(ageto_to.parse(self.TEXT)), [
            (-12.641756, -47.119498, CameraKind.FIXED, 60, "AGETO-TO", True),
            (-9.673411, -48.389631, CameraKind.FIXED, 50, "AGETO-TO", True),
            (-10.333256, -48.298925, CameraKind.FIXED, 60, "AGETO-TO", True),
            (-10.132743, -48.849219, CameraKind.FIXED, 80, "AGETO-TO", True),
            (-5.70112, -48.140744, CameraKind.FIXED, 80, "AGETO-TO", True),
            (-9.814012, -49.20464, CameraKind.FIXED, 60, "AGETO-TO", True),
        ])

    def test_bbox(self):
        self.assertEqual(len(ageto_to.parse(self.TEXT, bbox=(-11.0, -49.0, -9.0, -48.0))), 3)

    def test_pdf_url_is_the_general_list(self):
        page = ('<a href="https://central.to.gov.br/download/482946"><i>file_open</i> 1 - CEV 003 - TO 030.pdf</a>'
                '<a href="https://central.to.gov.br/download/499999"> <i>file_open</i>\n LISTA RADARES - AGETO.rev02.pdf</a>')
        self.assertEqual(ageto_to.pdf_url(page), "https://central.to.gov.br/download/499999")
        self.assertEqual(ageto_to.pdf_url("<html></html>"), ageto_to.PDF_FALLBACK)


class DetranMa(unittest.TestCase):
    TEXT = (
        "CÓDIGO \nEQUIPAMENTO\nNº DE \nSÉRIE MARCA / MODELO ENDEREÇO SENTIDO MUNICÍPIO TIPO VELOCIDADE INMETRO LATITUDE LONGITUDE\n"
        "MA301R L0533 FOCALLE / F-LIN MA 203 - KM 012 + 400 - SÃO JOSÉ DE RIBAMAR - MA LESTE/OESTE S. J. DE RIBAMAR "
        "FIXO 60 Km/h 00.001.002  -2.478711° -44.211409°\n"
        "MA301R L0533 FOCALLE / F-LIN MA 203 - KM 012 + 400 - SÃO JOSÉ DE RIBAMAR - MA LESTE/OESTE S. J. DE RIBAMAR "
        "FIXO 60 Km/h 00.001.002  -2.478711° -44.211409°\n"
        "MA349R   L0308   FOCALLE / F-LIN     MA 026 - KM 117+673 - CODO - MA        NORTE/SUL       CODÓ      "
        "FIXO   80 Km/h   00.001.871   -4.499200°   -43.900500°\n"
    )

    def test_one_camera_per_point(self):
        """A lista repete o equipamento por faixa e sentido: um radar por ponto, com o limite."""
        self.assertEqual(_rows(detran_ma.parse(self.TEXT)), [
            (-2.478711, -44.211409, CameraKind.FIXED, 60, "DETRAN-MA", True),
            (-4.4992, -43.9005, CameraKind.FIXED, 80, "DETRAN-MA", True),
        ])

    def test_pdf_url(self):
        page = ('<a href="https://sgp5.detran.ma.gov.br/uploads/midias/outro.pdf">Resolução</a>'
                '<a href="https://sgp5.detran.ma.gov.br/uploads/midias/abc123.pdf" target="_blank">'
                'Fiscaliza&ccedil;&atilde;o Eletr&ocirc;nica</a>')
        self.assertEqual(detran_ma.pdf_url(page), "https://sgp5.detran.ma.gov.br/uploads/midias/abc123.pdf")
        with self.assertRaises(RuntimeError):
            detran_ma.pdf_url("<html></html>")


class DerSe(unittest.TestCase):
    """A lista refeita em dezembro de 2026: abas no HTML da planilha, o lugar num link curto, sem o limite."""

    SHEET = ('items.push({name: "RESUMO", pageUrl: "https:\\/\\/docs.google.com\\/x\\/sheet?headers\\x3dfalse&gid=1140064241", '
             'gid: "1140064241",initialSheet: ("1140064241" == gid)});'
             'items.push({name: "RADAR", pageUrl: "x&gid=1520993874", gid: "1520993874",initialSheet: (1)});'
             'items.push({name: "LOMBADA", pageUrl: "x&gid=796259126", gid: "796259126",initialSheet: (1)});')

    @staticmethod
    def _row(code, where, link):
        return (f'<tr style="height: 20px"><td class="s4">1</td><td class="s5">{code}</td><td class="s5">Radar Fixo</td><td>Aracaju</td>'
                f'<td>3105</td><td class="s6">{where}</td><td>2</td><td class="s7"><a target="_blank" href="https://www.google.com/url?q='
                f'https://maps.app.goo.gl/{link}&amp;sa=D&amp;source=editors">Abrir no Google Maps</a></td></tr>')

    PLACE = ("https://www.google.com/maps/place/11%C2%B003'46.0%22S+37%C2%B006'04.0%22W/@-11.062782,-37.1036779,17z/"
             "data=!3m1!4b1!4m4!3m3!8m2!3d-11.062782!4d-37.101103?entry=tts")
    CENTER = "https://www.google.com/maps/place//@-10.805755,-37.1843834,17z?entry=tts"

    def test_tabs(self):
        self.assertEqual(der_se.tabs(self.SHEET), {"RADAR": "1520993874", "LOMBADA": "796259126"})
        with self.assertRaisesRegex(RuntimeError, "LOMBADA"):
            der_se.tabs(self.SHEET.replace('"LOMBADA"', '"OUTRA"'))

    def test_point_from_place_or_center(self):
        """Sem o lugar marcado, o centro da tela mais o deslocamento do Google dá a coordenada que a lista antiga escrevia."""
        self.assertEqual(der_se.point(self.PLACE), (-11.062782, -37.101103))
        self.assertEqual(der_se.point(self.PLACE.split("/data=")[0]), der_se.point(self.PLACE))
        self.assertEqual(der_se.point(self.CENTER), (-10.805755, -37.181808))
        self.assertIsNone(der_se.point("https://www.google.com/maps"))

    def test_rows(self):
        """Código, lugar pelo redirecionamento, rodovia e km; o cabeçalho fica de fora, e o link que falha só tira o radar dele."""
        page = ("<table><tr><td>N\u00ba</td><td>C\u00d3DIGO DO EQUIPAMENTO</td></tr>" + self._row("SE001R", "SE-100 Km 115 + 600 m", "PW7PHisN6M6knrkQA")
                + self._row("SE427R", "SE425 + 1KM + 700M", "b") + self._row("SE002R", "SE-100 Km 111", "ruim") + "</table>")

        def resolve(url):
            if url.endswith("ruim"):
                raise ConnectionError("fora")
            return self.PLACE if url.endswith("PW7PHisN6M6knrkQA") else self.CENTER
        cams = der_se.parse(page, resolve)
        self.assertEqual([(c.lat, c.lng, c.limit_kmh, c.source, c.source_ref, c.road_km) for c in cams], [
            (-11.062782, -37.101103, None, "DER-SE", ("DER-SE", "SE001R"), (("SE", 100), 115.6)),
            (-10.805755, -37.181808, None, "DER-SE", ("DER-SE", "SE427R"), None)])

    def test_limit_of_the_old_list_only_in_the_same_place(self):
        cams = der_se.parse(self._row("SE001R", "SE-100 Km 115 + 600 m", "a"), lambda url: self.PLACE)

        def limit(*old):
            return der_se.with_old_limits(cams, list(old))[0].limit_kmh
        self.assertEqual(limit((-11.0628, -37.1011, 50)), 50)
        self.assertIsNone(limit((-11.0638, -37.1011, 50)))                               # a 110 m: é outro
        self.assertIsNone(limit((-11.0628, -37.1011, 50), (-11.0627, -37.1011, 40)))     # dois limites
        self.assertEqual(len(der_se.old_limits()), 129)

    def test_site_that_refuses_uses_the_last_sheet(self):
        """Página recusada: o último endereço. Página que abre sem a planilha: erro."""
        page = ('<iframe title="radares" src="https://docs.google.com/spreadsheets/d/e/2PACX-R/pubhtml?gid=19&#038;single=true">'
                '<iframe title="cameras" src="https://docs.google.com/spreadsheets/d/e/2PACX-C/pubhtml?gid=7">')
        with mock.patch.object(der_se, "get_bytes", return_value=page.encode()):
            self.assertEqual(der_se.current_sheet(), "https://docs.google.com/spreadsheets/d/e/2PACX-R/pubhtml")
        with mock.patch.object(der_se, "get_bytes", side_effect=requests.ConnectionError("recusada")):
            self.assertEqual(der_se.current_sheet(), der_se.SHEET)
        with mock.patch.object(der_se, "get_bytes", return_value=b"<html></html>"), self.assertRaises(RuntimeError):
            der_se.current_sheet()

    def test_empty_tab_is_an_error(self):
        """Uma aba que não se lê não vira meia lista."""
        with mock.patch.object(der_se, "current_sheet", return_value="https://x/pubhtml"), \
                mock.patch.object(der_se, "resolve_short", return_value=self.PLACE), \
                mock.patch.object(der_se, "get_bytes", side_effect=lambda url: (
                    self.SHEET if url.endswith("pubhtml") else self._row("SE001R", "SE-100 Km 1", "a") if "1520993874" in url else "").encode()):
            with self.assertRaisesRegex(RuntimeError, "LOMBADA"):
                der_se.load("")

    def test_the_copy_of_the_old_list_no_longer_blocks_the_new_one(self):
        """104 limites onde havia 129 é queda que a trava barra: a cópia da lista antiga não vale mais."""
        def data(limits, n):
            return SourceData([Camera(-10 - i / 1000, -37, CameraKind.FIXED, 50 if i < limits else None, "DER-SE") for i in range(n)])
        with tempfile.TemporaryDirectory() as raw:
            source_cache._write(source_cache.path_for(raw, "DER-SE"), data(129, 129))
            new = source_cache.load("DER-SE", raw, lambda: data(104, 149), SourceData())
            self.assertEqual(len(new.cameras), 149)
            again = source_cache.load("DER-SE", raw, lambda: data(50, 149), SourceData())   # daqui em diante a trava vale
            self.assertEqual(sum(c.limit_kmh is not None for c in again.cameras), 104)


class SeinfraBa(unittest.TestCase):
    TEXT = (
        "ID ANO TIPO MARCA MODELO COD. ORGAO Nº SERIE INMETRO VELOCIDADE MUNICIPIO RODOVIA KM LATITUDE LONGITUDE\n"
        "1 2026 RADAR CONSILUX CSC-II FIGCT0005 / FIGCT0006 2100006 13854596 50km SENHOR DO BONFIM BA131 9+500m -10,51770 -40,22950\n"
        "49 2026 RADAR CONSILUX CSC-II FIGCT0125 / FIGCT0126 \n"
        "FIGCT0127 / FIGCT0128 2100023 14812860 60km JUAZEIRO BA210 398+400m -9,45140 -40,51420\n"
        "62 2026 RADAR FISCAL TECNOLOGIA FSCII FIGCT0153 / FIGCT0154 FSCII6228 14751083 60km CAMAÇARI BA099 48+400m -12,60020 38,04553\n"
    )

    def test_rows_split_in_two_lines_and_lost_minus_sign(self):
        self.assertEqual(_rows(seinfra_ba.parse(self.TEXT)), [
            (-10.5177, -40.2295, CameraKind.FIXED, 50, "SEINFRA-BA", True),
            (-9.4514, -40.5142, CameraKind.FIXED, 60, "SEINFRA-BA", True),
            (-12.6002, -38.04553, CameraKind.FIXED, 60, "SEINFRA-BA", True),
        ])

    def test_pdf_url_is_the_newest_list(self):
        page = ('<a href="/infraestrutura/sites/site-seinfra/files/2026-09/Lista-Radar_15-09-2026.pdf">Tabela</a>'
                '<a href="/infraestrutura/sites/site-seinfra/files/2025-12/Lista-Radar_02-12-2025.pdf">Tabela</a>'
                '<a href="/infraestrutura/sites/site-seinfra/files/2026-09/Mapa-Radar_15-09-2026.rar">KML</a>')
        self.assertEqual(seinfra_ba.pdf_url(page),
                         "https://www.ba.gov.br/infraestrutura/sites/site-seinfra/files/2026-09/Lista-Radar_15-09-2026.pdf")


class Transalvador(unittest.TestCase):
    PAGE = (
        'var gmarker3 = new google.maps.Marker({"icon":"https://transonline.salvador.ba.gov.br/georeferenciamento/'
        'markers/radar.png","map":gmap1,"position":new google.maps.LatLng(-12.9285140000, -38.3863510000),'
        '"title":"Endereço de Pórtico"});\ngoogle.maps.event.addListener(gmarker3, \'click\', function(event)'
        '{gmap1infoWindow.setContent(\'<b><p>AV. LUÍS VIANA / SENTIDO AEROPORTO<br/><br/><u>Dados Equipamento:</u>'
        '<br/><br/>FIXO - CONTROLADOR<br/> Série: 0000030040<br/> Aferido em: 05/09/2022<br/> Velocidade: 80 Km</p></b>\');});\n'
        'var gmarker4 = new google.maps.Marker({"icon":"https://x/markers/camera.png","position":'
        'new google.maps.LatLng(-12.9, -38.4)});\n'
        'var gmarker5 = new google.maps.Marker({"icon":"https://x/markers/radar.png","position":'
        'new google.maps.LatLng(-13.0055710000, -38.5282850000)});\n'
        'var gmarker6 = new google.maps.Marker({"icon":"https://x/markers/radar.png","position":'
        'new google.maps.LatLng(-12.9285140000, -38.3863510000)});\n'   # o mesmo ponto do 3
    )

    def test_only_radar_markers_once_each(self):
        self.assertEqual(_rows(transalvador.parse(self.PAGE)), [
            (-12.928514, -38.386351, CameraKind.FIXED, 80, "TRANSALVADOR", True),
            (-13.005571, -38.528285, CameraKind.FIXED, None, "TRANSALVADOR", True),
        ])


class SemtranPvh(unittest.TestCase):
    # como o pypdf extrai: as colunas coladas, a coordenada com pontos de milhar no lugar da vírgula
    TEXT = (
        "TIPONUMERO_SERIECOD_FAIXA_CLIENTENUM_FAIXA NOME_PISTA DATA_AFERICAODATA_V ALIDADEPOSICAO_LATPOSICAO_LONSIGLA"
        "1 FSC110 448 4481 1 Rua Raimundo Cantuária x Rua Buenos Aires17/03/2026 00:0016/03/2027 23:59"
        "-876.651.999.999.999.000-6.387.977.999.999.990.000FX"
        "2 FSC110 448 4482 2 Rua Raimundo Cantuária x Rua Buenos Aires17/03/2026 00:0016/03/2027 23:59"
        "-876.651.999.999.999.000-6.387.977.999.999.990.000FX"
        "3 FSC 4066 40661 1 Avenida Mamore x Avenida Amazonas18/03/2025 00:0017/03/2026 23:59"
        "-873.760.000.000.000.000-6.387.901.000.000.000.000NI"
        "4 FSC 4067 40671 1 Fora x Fora18/03/2026 00:0017/03/2027 23:59"
        "-123.000.000.000.000.000-4.500.000.000.000.000.000FX"
    )

    def test_fixes_the_coordinate_and_uses_the_calibration_validity(self):
        """-876.651.999... -> -8,76652; -6.387.977... -> -63,87978; faixa repetida vira um ponto;
        aferição vencida -> inativo; ponto fora de Porto Velho sai."""
        self.assertEqual(_rows(semtran_pvh.parse(self.TEXT, today=date(2026, 11, 8))), [
            (-8.76652, -63.87978, CameraKind.FIXED, None, "SEMTRAN-PVH", True),
            (-8.7376, -63.87901, CameraKind.FIXED, None, "SEMTRAN-PVH", False),
        ])

    def test_pdf_url_is_the_highest_version(self):
        base = "https://semtran.portovelho.ro.gov.br/uploads/arquivos/"
        page = (f'<a href="{base}Carta_de_Servicos_SEMTRAN.pdf.pdf">Carta</a>'
                f'<a href="{base}Dados%20dos%20Radares%20fixos%20atualizados%202026.1.pdf">x</a>'
                f'<a href="{base}Planilha%20Radares%20SEMTRAN%20-%20Atualizada%20%202026.2.pdf">x</a>')
        self.assertEqual(semtran_pvh.pdf_url(page), f"{base}Planilha%20Radares%20SEMTRAN%20-%20Atualizada%20%202026.2.pdf")


class MogiSp(unittest.TestCase):
    # como a prefeitura publica: Latin-1, ";", CRLF, `justificativa` entre aspas com quebra de linha
    HEADER = "id_radar;logradouro2;numero;Logradouro;subtipo;latitude;longitude;Localizacao;Sentido;Faixas;Velocidade;Status;justificativa"
    ROWS = (
        '84;Av. Dr. Álvaro de Campos Carneiro;443 + 500m;"Av. Dr. Álvaro de Campos Carneiro, 443 + 500m";'
        'REDUTOR DE VELOCIDADE;-23.560408;-46.191597;"-23.560408, -46.191597";Centro-Bairro;2;60;Em operação;'
        '"A decisão de implantar um redutor\nfoi técnica; a consideração de pedestres, crianças e idosos.\n"\n'
        '65;Av. Dr. Álvaro de Campos Carneiro;1155;"Av. Dr. Álvaro de Campos Carneiro, 1155";FIXO;-23.555434;-46.196599;'
        '"-23.555434, -46.196599";Bairro-Centro;2;50;Em operação;\n'
        '83;Rua Dr. Ricardo Vilela;;"Rua Dr. Ricardo Vilela X Rua Dom Antônio Candido Alvarenga,";AVANÇO DE SINAL;-23.52042;-46.18594;'
        '"-23.52042, -46.18594";Bairro-Centro;4;;Em operação;\n'
        '86;Av. João XXIII;;"Av. João XXIII x Av. Júlio Perotti,";AVANÇO DE SINAL;-23.515637;-46.169386;'
        '"-23.515637, -46.169386";Bairro-Centro e Centro-Bairro;4;;Inativo;\n'
        '89;Av. Kaoru Hiramatsu;2390;"Av. Kaoru Hiramatsu, 2390";REDUTOR DE VELOCIDADE;-23.57395;-46.216021;'
        '"-23.57395, -46.216021";Centro-Bairro;2;40;Inativo;\n'
        '90;Av. Sem Coordenada;;"Av. Sem Coordenada";FIXO;;;"-23.55, -46.2";Centro-Bairro;2;;Em operação;\n'
        '91;Av. Repetida;;"Av. Repetida";FIXO;-23.555434;-46.196599;"";Centro-Bairro;2;50;Inativo;\n'
        '92;Av. Outra Cidade;;"Av. Outra Cidade";FIXO;-23.5505;-46.6333;"";Centro-Bairro;2;60;Em operação;\n'
        '93;Av. Faixa;;"Av. Faixa";FAIXA EXCLUSIVA;-23.54;-46.2;"";Centro-Bairro;2;;Em operação;\n'
        '94;Av. Lenta;;"Av. Lenta";FIXO;-23.53;-46.19;"";Centro-Bairro;2;200;Em operação;\n'
    )
    TEXT = (HEADER + "\n" + ROWS).replace("\n", "\r\n")

    def test_kinds_limits_and_status(self):
        """FIXO e REDUTOR -> FIXED com a velocidade; AVANÇO DE SINAL -> RED_LIGHT sem limite; Inativo -> inativo;
        coordenada só na coluna Localizacao vale; ponto repetido vira um (o ativo vence); subtipo que não é radar,
        ponto fora de Mogi das Cruzes e limite absurdo (200) ficam de fora ou sem limite."""
        got = mogi_sp.parse(self.TEXT)
        self.assertEqual(_rows(got), [
            (-23.560408, -46.191597, CameraKind.FIXED, 60, "MOGI-SP", True),
            (-23.555434, -46.196599, CameraKind.FIXED, 50, "MOGI-SP", True),
            (-23.52042, -46.18594, CameraKind.RED_LIGHT, None, "MOGI-SP", True),
            (-23.515637, -46.169386, CameraKind.RED_LIGHT, None, "MOGI-SP", False),
            (-23.57395, -46.216021, CameraKind.FIXED, 40, "MOGI-SP", False),
            (-23.55, -46.2, CameraKind.FIXED, None, "MOGI-SP", True),
            (-23.53, -46.19, CameraKind.FIXED, None, "MOGI-SP", True),
        ])
        self.assertEqual([c.direction_deg for c in got], [None] * 7)          # sentido só nominal
        self.assertEqual(got[0].source_ref, ("MOGI-SP", "84"))

    def test_bbox(self):
        got = mogi_sp.parse(self.TEXT, bbox=(-23.565, -46.195, -23.52, -46.185))
        self.assertEqual([(c.lat, c.lng) for c in got], [(-23.560408, -46.191597), (-23.52042, -46.18594), (-23.53, -46.19)])

    def test_decode_latin1_and_utf8(self):
        """O arquivo é Latin-1 hoje; se a prefeitura passar para UTF-8 (com ou sem BOM), lê igual."""
        want = _rows(mogi_sp.parse(self.TEXT))
        for raw in (self.TEXT.encode("latin-1"), self.TEXT.encode("utf-8"), b"\xef\xbb\xbf" + self.TEXT.encode("utf-8")):
            self.assertEqual(_rows(mogi_sp.parse(mogi_sp.decode(raw))), want)
        self.assertEqual(mogi_sp.parse(mogi_sp.decode(self.TEXT.encode("latin-1")))[2].kind, CameraKind.RED_LIGHT)

    def test_unexpected_layout_reads_nothing(self):
        self.assertEqual(mogi_sp.parse("<html>fora do ar</html>"), [])
        self.assertEqual(mogi_sp.parse(""), [])

    def test_load_without_radars_is_an_error(self):
        with mock.patch.object(mogi_sp, "get_bytes", return_value=b"<html></html>"):
            with self.assertRaises(RuntimeError):
                mogi_sp.load("raw")
        with mock.patch.object(mogi_sp, "get_bytes", return_value=self.TEXT.encode("latin-1")):
            cams, limits = mogi_sp.load("raw")
        self.assertEqual((len(cams), limits), (7, []))


class CetGithubBackup(unittest.TestCase):
    CSV = ("﻿CÓDIGO LOCAL,ATIVAÇÃO,DESATIVAÇÃO,NÚMERO DE SÉRIE,DESCRIÇÃO DO LOCAL,LATITUDE,LONGITUDE,FAIXAS,"
           "TIPO,METROLÓGICO,VELOCIDADE,FISCALIZA FAIXA AZUL,CAPTURA,REDUTOR,ENQUADRAMENTO\n"
           "2400,2024-07-10,2025-07-01,5301062,AV. INTERLAGOS (CENTRO/BAIRRO),-23.679847,-46.686833,3,FIXO,SIM,"
           "50 km/h,Não,T,N,EXD; V\n"
           "100,2024-11-19,,1,AV SANTA INES B/C,-23.4603904,-46.642978,2,FIXO,SIM,40 km/h,Não,T,N,V\n"
           "200,2026-10-20,,2,R X,-23.5,-46.6,1,FIXO,NÃO,,Não,T,N,A; CPD\n")
    # Power BI: datas em milissegundos (1793750400000 = 2026-11-04)
    PBI = [{"CÓDIGO LOCAL": "100", "LATITUDE": -23.4603904, "LONGITUDE": -46.642978, "DESCRIÇÃO DO LOCAL": "AV SANTA INES",
            "ENQUADRAMENTOS": "V", "VELOCIDADE": "40 km/h", "ATIVAÇÃO": 1731974400000, "DESATIVAÇÃO": None},
           {"CÓDIGO LOCAL": "300", "LATITUDE": -23.6, "LONGITUDE": -46.7, "DESCRIÇÃO DO LOCAL": "R Y",
            "ENQUADRAMENTOS": "V", "VELOCIDADE": "50 km/h", "ATIVAÇÃO": 1700000000000, "DESATIVAÇÃO": 1793750400000}]

    def test_csv_rows_read_like_the_power_bi(self):
        rows = cet_sp.csv_rows(self.CSV)
        self.assertEqual([r["ENQUADRAMENTOS"] for r in rows], ["EXD,V", "V", "A,CPD"])
        self.assertEqual(_rows(cet_sp.rows_to_cameras(rows)), [
            (-23.46039, -46.642978, CameraKind.FIXED, 40, "CET-SP", True),
            (-23.5, -46.6, CameraKind.RED_LIGHT, None, "CET-SP", True),
        ])
        self.assertEqual(cet_sp.rows_to_deactivated(rows), [(-23.679847, -46.686833)])

    def test_last_change_reads_both_date_formats(self):
        self.assertEqual(cet_sp.last_change(cet_sp.csv_rows(self.CSV)), date(2026, 10, 20))
        self.assertEqual(cet_sp.last_change(self.PBI), date(2026, 11, 4))
        self.assertIsNone(cet_sp.last_change([{"ATIVAÇÃO": None, "DESATIVAÇÃO": ""}]))

    def test_choose(self):
        """Power BI em dia -> Power BI; falhou ou mais velho que o CSV -> CSV do GitHub, com o motivo."""
        github = cet_sp.csv_rows(self.CSV)
        self.assertEqual(cet_sp.choose(self.PBI, github), (self.PBI, ""))
        self.assertEqual(cet_sp.choose(self.PBI, None), (self.PBI, ""))
        self.assertEqual(cet_sp.choose(None, github), (github, "Power BI falhou"))
        self.assertEqual(cet_sp.choose(None, None), (None, ""))
        old = [dict(self.PBI[0])]   # só a ativação de 2024-11-19
        rows, why = cet_sp.choose(old, github)
        self.assertIs(rows, github)
        self.assertIn("desatualizado", why)

    def _run(self, raw_dir, pbi, github):
        """_rows_with_fallback com o Power BI e o GitHub simulados (lista, ou exceção = fora do ar)."""
        from datakit.sources import _powerbi

        def table(*a):
            if isinstance(pbi, Exception):
                raise pbi
            return pbi

        def csv_bytes(url, *a, **k):
            if isinstance(github, Exception):
                raise github
            return github.encode("utf-8")
        with mock.patch.object(_powerbi, "resource_key", lambda v: "k"), \
                mock.patch.object(_powerbi, "model_id", lambda api, key: 1), \
                mock.patch.object(_powerbi, "query_table", table), \
                mock.patch("datakit.sources._http.get_bytes", csv_bytes):
            return cet_sp._rows_with_fallback(raw_dir)

    def test_fallback_order(self):
        from datakit import failures
        raw = tempfile.mkdtemp()
        self.assertEqual(self._run(raw, self.PBI, self.CSV), self.PBI)                  # Power BI em dia
        with open(os.path.join(raw, cet_sp.CACHE_FILE), encoding="utf-8") as f:
            self.assertEqual(json.load(f), self.PBI)                                    # cópia gravada
        before = len(failures._WARNINGS)
        got = self._run(raw, ConnectionError("fora"), self.CSV)                         # Power BI fora
        self.assertEqual([r["CÓDIGO LOCAL"] for r in got], ["2400", "100", "200"])
        self.assertTrue(any("Power BI falhou; usado o CSV do GitHub" in w for w in failures._WARNINGS[before:]))
        got = self._run(raw, ConnectionError("fora"), ConnectionError("fora"))          # os dois fora: cópia
        self.assertEqual([r["CÓDIGO LOCAL"] for r in got], ["2400", "100", "200"])
        with self.assertRaises(ConnectionError):                                        # sem cópia, sobe
            self._run(tempfile.mkdtemp(), ConnectionError("fora"), ConnectionError("fora"))


class Registry(unittest.TestCase):
    NEW = {"AGETO-TO": "TO", "DETRAN-MA": "MA", "DER-SE": "SE", "SEINFRA-BA": "BA",
           "TRANSALVADOR": "BA", "SEMTRAN-PVH": "RO", "MOGI-SP": "SP", "JUIZ-DE-FORA": "MG"}

    def test_new_sources_are_official_with_a_home_uf(self):
        from datakit.build import OFFICIAL
        from datakit.common.ufs import SOURCE_HOME_UF
        for name, uf in self.NEW.items():
            self.assertIn(name, OFFICIAL)
            self.assertTrue(hasattr(OFFICIAL[name], "fetch"))
            self.assertEqual(SOURCE_HOME_UF.get(name), uf)

    def test_catalog_coverage_level(self):
        from datakit.build_catalog import _coverage
        for sources, uf, level in ((["AGETO-TO", "OSM"], "TO", "state"), (["DETRAN-MA"], "MA", "state"),
                                   (["SEINFRA-BA", "TRANSALVADOR+OSM"], "BA", "state+municipal"),
                                   (["DER-SE"], "SE", "state"), (["SEMTRAN-PVH"], "RO", "municipal"),
                                   (["MOGI-SP", "DER-SP"], "SP", "state+municipal"), (["MOGI-SP"], "MG", "none"),
                                   (["JUIZ-DE-FORA+INMETRO"], "MG", "municipal"),
                                   (["AGETO-TO"], "GO", "none")):
            with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8") as f:
                f.write("lat,lng,source\n" + "".join(f"-10,-48,{s}\n" for s in sources))
            try:
                self.assertEqual(_coverage(f.name, uf)["level"], level, (sources, uf))
            finally:
                os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()
