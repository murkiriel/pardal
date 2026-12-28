"""Build de uma UF de ponta a ponta, em segundos e sem rede: fonte oficial simulada + um
.osm.pbf minúsculo gravado aqui com o pyosmium + polígonos de UF sintéticos. Confere o pacote
que sai em data/packs/<UF>: radar na ponte (fora do polígono, a < 5 km), duplicata OSM/oficial
a 29 m juntada, sentido da fonte oficial preservado, radar em mar aberto fora, ponte/túnel e
contagens do manifest."""
import csv
import json
import math
import os
import sqlite3
import tempfile
import unittest
from collections import Counter
from unittest import mock

try:
    import osmium
    from osmium.osm.mutable import Node, Way
    from shapely.geometry import box
except ImportError:  # pragma: no cover
    osmium = None  # type: ignore[assignment]

from datakit.common import Camera, CameraKind, RadarStretch, RoughKm
from datakit.common.lrs import SnvRoutes

LAT = -22.90
INLAND = (-22.90, -43.25)                    # dentro do "RJ"
BRIDGE = (-22.87, -43.15)                    # ~3 km a leste do "RJ": na ponte
SEA = (-22.87, -43.00)                       # ~18 km: mar aberto
GONE = (-22.85, -43.27)                      # a fonte diz que há radar; quem passou lá não viu nenhum
WRONG = (-22.91, -43.24)                     # a fonte cita a via continental, que passa a ~4 km dali
LOST = (-22.93, -43.28)                      # a fonte diz que está na BR-101, 1 km depois do da ponte, e ele está a 15 km dela
HOUSE = (-22.94946, -43.245)                 # a casa do endereço de um medidor do Inmetro, 60 m ao norte da via continental


def _east(lat, lng, m):
    return lng + math.degrees(m / (6_371_000.0 * math.cos(math.radians(lat))))


def _write_pbf(path):
    with osmium.SimpleWriter(path) as w:
        # radares do OSM: um no continente (60 km/h, sem sentido), um em mar aberto
        w.add_node(Node(id=1, location=(INLAND[1], INLAND[0]), tags={"highway": "speed_camera", "maxspeed": "60"}))
        w.add_node(Node(id=2, location=(SEA[1], SEA[0]), tags={"highway": "speed_camera"}))
        # lombadas: uma no continente, uma em mar aberto (fica de fora)
        w.add_node(Node(id=3, location=(-43.26, -22.91), tags={"traffic_calming": "bump"}))
        w.add_node(Node(id=4, location=(SEA[1], SEA[0] + 0.01), tags={"traffic_calming": "hump"}))
        # uma cabine de pedágio no continente (sem praça da ANTT: a fonte federal vem vazia neste teste)
        w.add_node(Node(id=5, location=(-43.27, -22.92), tags={"barrier": "toll_booth", "name": "Pedágio Teste"}))
        # uma via com limite sinalizado no continente e uma ponte que sai do "RJ" para a baía
        w.add_node(Node(id=10, location=(-43.29, -22.95)))
        w.add_node(Node(id=11, location=(-43.20, -22.95)))
        w.add_node(Node(id=20, location=(-43.20, -22.87)))
        w.add_node(Node(id=21, location=(-43.14, -22.87)))
        w.add_way(Way(id=100, nodes=[10, 11], tags={"highway": "trunk", "maxspeed": "80", "name": "Avenida Teste"}))
        w.add_way(Way(id=101, nodes=[20, 21], tags={"highway": "trunk", "maxspeed": "80", "bridge": "yes", "ref": "BR-101"}))


class _Antt:
    """Fonte oficial simulada: o radar a 29 m a leste do do OSM (mesmo equipamento, com
    sentido), o radar da ponte, o que quem passou não viu e os dois de coordenada errada (pela rua e pela rodovia)."""

    @staticmethod
    def fetch(ctx):
        from datakit.context import SourceData
        return SourceData([Camera(INLAND[0], _east(*INLAND, 29.0), CameraKind.FIXED, None, "ANTT", True, direction_deg=90),
                           Camera(BRIDGE[0], BRIDGE[1], CameraKind.FIXED, 80, "ANTT", True, direction_deg=270,
                                  road_km=(("BR", 101), 321.0), heavy_kmh=80),
                           Camera(LOST[0], LOST[1], CameraKind.FIXED, 80, "ANTT", True, road_km=(("BR", 101), 322.0)),
                           Camera(GONE[0], GONE[1], CameraKind.FIXED, 60, "ANTT", True),
                           Camera(WRONG[0], WRONG[1], CameraKind.FIXED, 60, "ANTT", True, streets=("TESTE",))])


def _by_hand():
    """Duas correções à mão: uma vale (tira o radar que não existe), a outra venceu (a fonte já diz 80, e não 60)."""
    from datakit.corrections import REMOVE, Correction, radar_id, seen
    gone = Camera(GONE[0], GONE[1], CameraKind.FIXED, 60, "ANTT", True)
    old = Camera(BRIDGE[0], BRIDGE[1], CameraKind.FIXED, 60, "ANTT", True, direction_deg=270)
    return [Correction(radar_id(gone), "RJ", seen(gone), REMOVE, "", "não há radar", "2026-12-24", "ON_SITE"),
            Correction(radar_id(old), "RJ", seen(old), "limit_kmh", "40", "placa de 40", "2026-12-24", "ON_SITE"),
            Correction(1, "ES", seen(old), REMOVE, "", "de outro estado", "2026-12-24", "ON_SITE")]


def _concessions(record):
    """A planilha da PRF: o mesmo radar da ponte, no mesmo km, com a coordenada ~310 m ao lado."""
    return [record("ACTIVE", "RJ", 101, 321.0, False, BRIDGE[0], _east(*BRIDGE, -310.0), 80)]


def _meter(record):
    """O medidor em dia do km do radar da ponte, com outro limite: quem desempata é a planilha da PRF, que diz o da ANTT."""
    return record(uf="RJ", municipality="RIO DE JANEIRO", local="BR-101 KM 321,000", fixed=True, valid=True, road=("BR", 101),
                  km=321.0, limit_kmh=60)


def _meter_by_address(record):
    """Um medidor que só tem o endereço, na via continental do OSM (Avenida Teste)."""
    return record(uf="RJ", municipality="RIO DE JANEIRO", local="AV. TESTE, Nº 500", fixed=True, valid=True, road=None, km=None,
                  limit_kmh=50)


def _cnefe_streets(zip_path, wanted):
    """O cadastro do IBGE: a casa do número 500 da Avenida Teste."""
    from datakit.sources import cnefe
    return {"TESTE": [cnefe.Point(500, *HOUSE)]}


def _rio_street():
    """O trecho oficial do Rio sobre a via continental do OSM (nós 10-11, lat -22.95), um pouco ao lado."""
    from datakit import limit_lines
    return limit_lines.from_points([(-22.9502, -43.29), (-22.9502, -43.20)],
                                   limit_lines.make_key(40, "RIO", False, None, False, "", None))


@unittest.skipIf(osmium is None, "pyosmium/shapely não instalados")
class EndToEnd(unittest.TestCase):
    def test_build_one_state(self):
        from datakit import build, corrections, failures
        from datakit.common import lrs
        from datakit.sources import (antt_pedagio, antt_placas, cet_sp, cnefe, dnit_icm, inmetro, osm_pbf, prf_accidents, prf_concessions,
                                     prf_fines, prf_portable_radar, rio, snv)

        with tempfile.TemporaryDirectory() as tmp:
            raw = os.path.join(tmp, "raw")
            os.makedirs(raw)
            pbf = os.path.join(raw, "sudeste-latest.osm.pbf")
            _write_pbf(pbf)
            extract = osm_pbf.Extract(path=pbf, region="sudeste", file_date="Wed, 30 Sep 2026 00:00:00 GMT",
                                      sha256="0" * 64, bytes=os.path.getsize(pbf))
            polys = {"RJ": box(-43.30, -23.00, -43.18, -22.80), "ES": box(-41.0, -21.0, -40.0, -20.0)}
            before, warned = list(failures._FAILURES), list(failures._WARNINGS)
            failures._FAILURES.clear()      # o que outro teste deixou no processo não é deste build
            failures._WARNINGS.clear()

            def no_network(*a, **k):
                raise AssertionError("o teste não pode ir à rede")

            from datakit.common import ufpoly
            with mock.patch.dict(build.OFFICIAL, {"ANTT": _Antt}, clear=True), \
                    mock.patch.object(ufpoly, "polygons", lambda raw_dir: polys), \
                    mock.patch.object(corrections, "load", _by_hand), \
                    mock.patch.object(osm_pbf, "ensure_extract", lambda region, raw_dir, refresh=True: extract), \
                    mock.patch.multiple(snv, ensure=lambda raw_dir: ("rota.zip", "base.zip", "202610A"),
                                        load_routes=lambda raw_dir: SnvRoutes({})), \
                    mock.patch.object(lrs, "load_concessions", lambda path: {}), \
                    mock.patch.multiple(antt_placas, load=lambda raw_dir, routes: [], load_lines=lambda raw_dir, routes: []), \
                    mock.patch.object(antt_pedagio, "load", lambda: []), \
                    mock.patch.object(prf_portable_radar, "load",
                                      lambda: ("2026-10-03", [RadarStretch("RJ", 101, 10.0, 20.0)], 0)), \
                    mock.patch.object(prf_fines, "load", lambda raw_dir: (("2025-08", "2026-07"), Counter())), \
                    mock.patch.object(prf_accidents, "load", lambda raw_dir: (("2025-09", "2026-08"), [])), \
                    mock.patch.object(prf_concessions, "load", lambda: _concessions(prf_concessions.Record)), \
                    mock.patch.object(dnit_icm, "load",
                                      lambda: ("2026-08", [RoughKm("RJ", 101, 10.0, 11.0, False, "BAD")])), \
                    mock.patch.object(inmetro, "load", lambda raw_dir: [_meter(inmetro.Meter), _meter_by_address(inmetro.Meter)]), \
                    mock.patch.multiple(cnefe, municipality_files=lambda uf, raw_dir: {"RIODEJANEIRO": "x.zip"},
                                        ensure=lambda uf, href, raw_dir: href, read_streets=_cnefe_streets), \
                    mock.patch.multiple(rio, load_limits=lambda: [], load_limit_lines=lambda: [_rio_street()]), \
                    mock.patch.multiple(cet_sp, load_limits=lambda: [], load_limit_lines=lambda: []), \
                    mock.patch("datakit.sources._http.session", no_network):
                try:
                    code = build.main(["--uf", "RJ", "--raw", raw, "--packs", os.path.join(tmp, "packs"),
                                       "--dist", os.path.join(tmp, "dist")])
                    new_failures, new_warnings = failures.recorded(), failures.warnings()
                finally:
                    failures._FAILURES[:], failures._WARNINGS[:] = before, warned

            self.assertEqual(code, 0)
            self.assertEqual(new_failures, [])
            pack = os.path.join(tmp, "packs", "RJ")
            with open(os.path.join(pack, "radares.csv"), encoding="utf-8") as f:
                cams = list(csv.DictReader(f))
            with open(os.path.join(pack, "limites.csv"), encoding="utf-8") as f:
                lims = list(csv.DictReader(f))
            with open(os.path.join(pack, "estruturas.csv"), encoding="utf-8") as f:
                structs = list(csv.DictReader(f))
            with open(os.path.join(pack, "pedagios.csv"), encoding="utf-8") as f:
                tolls = list(csv.DictReader(f))
            with open(os.path.join(pack, "lombadas.csv"), encoding="utf-8") as f:
                bumps = list(csv.DictReader(f))
            with open(os.path.join(pack, "limites_trechos.csv"), encoding="utf-8") as f:
                limit_lines = list(csv.DictReader(f))
            with open(os.path.join(pack, "manifesto.json"), encoding="utf-8") as f:
                manifest = json.load(f)
            with open(os.path.join(tmp, "dist", "catalogo.json"), encoding="utf-8") as f:
                catalog = json.load(f)
            marker = os.path.exists(os.path.join(tmp, "dist", build.IN_PROGRESS_MARKER))
            with open(os.path.join(tmp, "audit", "juncoes_RJ.csv"), encoding="utf-8") as f:
                audit = list(csv.DictReader(f))
            db = sqlite3.connect(os.path.join(pack, "pardal.sqlite"))
            events = db.execute("SELECT type, source, source_id, source_id_from, observed_at FROM event").fetchall()
            db.close()
            zst = os.path.exists(os.path.join(tmp, "dist", "estados", "RJ", "pardal-RJ.sqlite.zst"))

        by_pos = {(round(float(c["lat"]), 5), round(float(c["lng"]), 5)): c for c in cams}
        joined = by_pos[(round(INLAND[0], 5), round(_east(*INLAND, 29.0), 5))]   # fica a posição oficial
        self.assertEqual((joined["source"], joined["limit_kmh"], joined["direction_deg"]), ("ANTT+OSM", "60", "90"))
        bridge = by_pos[(round(BRIDGE[0], 5), round(BRIDGE[1], 5))]
        self.assertEqual((bridge["source"], bridge["direction_deg"]), ("ANTT", "270"))
        # o medidor que só tem endereço sai na avenida, em frente à casa do número
        meter = next(c for c in cams if c["source"] == "INMETRO")
        self.assertEqual((float(meter["lat"]), float(meter["lng"]), meter["limit_kmh"]), (-22.95, HOUSE[1], "50"))
        # de fora: o do mar aberto, o corrigido à mão, os que não estão na rua ou na rodovia que a fonte cita e o da PRF, que é o
        # da ponte de novo
        self.assertEqual(len(cams), 3)
        # o medidor diz 60, e a PRF, 80 como a ANTT; e a correção vencida não mexe no dado novo
        self.assertEqual(bridge["limit_kmh"], "80")
        status = next(s for s in manifest["sources"] if s["name"] == "Inmetro (situação)")
        self.assertEqual((status["snv"], status["limits_settled"], status["limits_dropped"]), ("202610A", 1, 0))
        by_hand = [w for w in new_warnings if w.startswith("Correções")]
        self.assertEqual(len(by_hand), 1)
        self.assertRegex(by_hand[0], r"^Correções à mão \(RJ\): \d+, ANTT em -22.87.*a fonte mudou \(limit_kmh 60 → 80\)")
        self.assertIn({"name": "Correções à mão", "count": 1, "lapsed": 1}, manifest["sources"])
        self.assertEqual([(a["rule"], a["source_a"], a["source_b"]) for a in audit], [("osm_official", "ANTT", "OSM")])
        self.assertEqual(len(structs), 1)
        self.assertEqual(structs[0]["kind"], "BRIDGE")
        self.assertTrue(lims and all(x["limit_kmh"] == "80" and x["source"] == "OSM" for x in lims))
        self.assertTrue(any(float(x["lng"]) > -43.18 for x in lims))   # limite da ponte, fora do polígono
        # o trecho do Rio (40) cobre a via continental do OSM, que sai; a da ponte (80) fica
        self.assertEqual(sorted((x["limit_kmh"], x["source"], x["highway"], x["oneway"], x["direction_deg"])
                                for x in limit_lines), [("40", "RIO", "", "", ""), ("80", "OSM", "trunk", "0", "")])
        self.assertTrue(all(x["wkt"].startswith("LINESTRING(") for x in limit_lines))
        self.assertEqual(catalog["ufs"]["RJ"]["limit_lines"]["count"], 2)
        self.assertEqual(manifest["counts"], {"cameras": 3, "cameras_with_limit": 3, "cameras_inactive": 0,
                                              "sections": 0, "red_lights": 0, "limits": len(lims), "structs": 1,
                                              "bumps": 1, "hazards": 0, "tolls": 1, "portable_radar": 0, "potholes": 0,
                                              "moto_accidents": 0, "limit_lines": 2,
                                              "enforcement_cameras": 0})  # sem o SNV, os trechos ficam de fora
        prf = [s for s in manifest["sources"] if s["name"] == "PRF (trechos aptos ao radar portátil)"]
        self.assertEqual([{"name": "PRF (trechos aptos ao radar portátil)", "valid_from": "2026-10-03", "count": 0,
                           "unplaced": 1}], prf)
        icm = [s for s in manifest["sources"] if s["name"] == "DNIT (buracos, ICM)"]
        self.assertEqual([{"name": "DNIT (buracos, ICM)", "month": "2026-08", "count": 0, "unplaced": 1}], icm)
        self.assertEqual([(b["kind"], b["lat"]) for b in bumps], [("BUMP", "-22.910000")])  # a do mar ficou de fora
        self.assertEqual(catalog["ufs"]["RJ"]["bumps"]["count"], 1)
        self.assertEqual([(t["kind"], t["name"], t["source"]) for t in tolls], [("PLAZA", "Pedágio Teste", "OSM")])
        self.assertEqual(catalog["failures"], [])
        self.assertIn("RJ", catalog["ufs"])
        # o banco SQLite: o id do OSM nos que vêm só dele (o radar do OSM juntado ao da ANTT fica com o da ANTT, sem
        # id), a data do extrato no OSM, as mesmas contagens do pacote
        self.assertEqual({(t, sid, frm) for t, _, sid, frm, _ in events if sid},
                         {("BUMP", "node/3", "OSM"), ("TOLL", "node/5", "OSM"), ("STRUCTURE", "way/101", "OSM")})
        self.assertTrue(all(obs == "2026-09-30" for _, src, _, _, obs in events if src == "OSM"))
        self.assertEqual(catalog["ufs"]["RJ"]["sqlite"]["counts"]["CAMERA"], 3)
        self.assertEqual(catalog["ufs"]["RJ"]["sqlite"]["count"], len(events))
        self.assertTrue(zst)
        self.assertFalse(marker)


if __name__ == "__main__":
    unittest.main()
