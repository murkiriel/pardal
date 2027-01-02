"""Túnel da geração (scripts/tunnel.py): a ordem dos servidores, a configuração e a escolha."""
import contextlib
import io
import os
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
import tunnel  # noqa: E402

A = tunnel.Server("br-sao-wg-201", "Sao Paulo", "DataPacket", "10.0.0.1", "chaveA=")
B = tunnel.Server("br-sao-wg-202", "Sao Paulo", "DataPacket", "10.0.0.2", "chaveB=")
C = tunnel.Server("br-for-wg-001", "Fortaleza", "Zenlayer", "10.0.0.3", "chaveC=")
D = tunnel.Server("br-for-wg-002", "Fortaleza", "Zenlayer", "10.0.0.4", "chaveD=")
E = tunnel.Server("br-sao-wg-301", "Sao Paulo", "Eisenia", "10.0.0.5", "chaveE=")

CONF = """[Interface]
PrivateKey = SEGREDO=
Address = 10.1.2.3/32,fc00::1/128
DNS = 10.64.0.1

[Peer]
PublicKey = chaveA=
AllowedIPs = 0.0.0.0/0,::0/0
Endpoint = 10.0.0.1:3000
"""
HOSTS = ["www.gov.br", "der.se.gov.br", "dados.antt.gov.br", tunnel.EXIT_HOST]


class Pure(unittest.TestCase):
    def test_relays_keep_only_the_active_ones_in_brazil(self):
        row = {"hostname": "br-for-wg-001", "country_code": "br", "city_name": "Fortaleza", "provider": "Zenlayer",
               "active": True, "ipv4_addr_in": "10.0.0.3", "pubkey": "chaveC="}
        payload = [row, {**row, "hostname": "br-sao-wg-303", "active": False},
                   {**row, "hostname": "us-nyc-wg-001", "country_code": "us"}, {**row, "pubkey": None}]
        self.assertEqual(tunnel.parse_relays(payload), [C])

    def test_order_starts_at_the_configured_one_and_then_changes_provider(self):
        got = tunnel.order([A, B, C, D, E], CONF)
        self.assertIsNone(got[0])
        self.assertEqual([s.name for s in got[1:]], [C.name, E.name, D.name, B.name])

    def test_order_with_an_unknown_configured_server_tries_every_one(self):
        got = tunnel.order([A, B, C], CONF.replace("chaveA=", "outra="))
        self.assertEqual([s and s.name for s in got], [None, C.name, A.name, B.name])

    def test_render_for_the_configured_server_only_narrows_the_traffic(self):
        got = tunnel.render(CONF, ["1.1.1.1", "2.2.2.2"], None)
        self.assertIn("AllowedIPs = 1.1.1.1/32, 2.2.2.2/32\n", got)
        self.assertNotIn("0.0.0.0/0", got)
        self.assertNotIn("DNS", got)
        self.assertIn("PublicKey = chaveA=\n", got)
        self.assertIn("Endpoint = 10.0.0.1:3000\n", got)
        self.assertIn("PrivateKey = SEGREDO=\n", got)

    def test_render_for_another_server_changes_key_and_address_and_keeps_the_port(self):
        got = tunnel.render(CONF, ["1.1.1.1"], C)
        self.assertIn("PublicKey = chaveC=\n", got)
        self.assertIn("Endpoint = 10.0.0.3:3000\n", got)
        self.assertNotIn("chaveA=", got)
        self.assertIn("PrivateKey = SEGREDO=\n", got)
        self.assertIn("Address = 10.1.2.3/32,fc00::1/128\n", got)

    def test_what_counts_as_open(self):
        self.assertTrue(tunnel.is_open(200, "", ""))
        self.assertTrue(tunnel.is_open(301, "", ""))
        self.assertTrue(tunnel.is_open(503, "", ""))      # o site está fora do ar para todo mundo
        self.assertFalse(tunnel.is_open(403, "", ""))
        self.assertFalse(tunnel.is_open(451, "", ""))
        self.assertTrue(tunnel.is_open(200, "x ListagemSMTR.pdf y", "ListagemSMTR.pdf"))
        self.assertFalse(tunnel.is_open(200, "página sem a lista", "ListagemSMTR.pdf"))

    def test_fallback_has_more_than_one_city_and_provider(self):
        self.assertGreater(len({s.city for s in tunnel.FALLBACK}), 1)
        self.assertGreater(len({s.provider for s in tunnel.FALLBACK}), 1)
        self.assertEqual(len({s.pubkey for s in tunnel.FALLBACK}), len(tunnel.FALLBACK))


class Fake(tunnel.System):
    """`shut`: os sites fechados por servidor (o nome dele; "conf" é o da configuração). Fora do dicionário, não sobe."""

    def __init__(self, servers, shut, brazil=True, ips=("1.1.1.1",)):
        self.servers, self.shut, self.brazil, self.ips = servers, shut, brazil, list(ips)
        self.log, self.standing = [], None

    def relays(self):
        return self.servers

    def addresses(self, hosts):
        return self.ips

    def up(self, conf):
        key = next(ln.split(" = ")[1] for ln in conf.splitlines() if ln.startswith("PublicKey"))
        name = "conf" if key == "chaveA=" else next(s.name for s in self.servers if s.pubkey == key)
        self.log.append(name)
        if self.standing:
            raise AssertionError("dois túneis ao mesmo tempo")
        if name not in self.shut:
            return False
        self.standing = name
        return True

    def down(self):
        self.standing = None

    def exits_in_brazil(self):
        return self.brazil

    def closed(self, hosts):
        assert tunnel.EXIT_HOST not in hosts
        return [h for h in hosts if h in self.shut[self.standing]]


def run(system, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        ok = tunnel.up(CONF, HOSTS, system, **kw)
    return ok, out.getvalue()


class Choice(unittest.TestCase):
    def test_configured_server_that_works_is_kept(self):
        s = Fake([A, C], {"conf": []})
        self.assertTrue(run(s)[0])
        self.assertEqual((s.log, s.standing), (["conf"], "conf"))

    def test_one_site_down_for_everybody_does_not_start_a_search(self):
        s = Fake([A, C], {"conf": ["dados.antt.gov.br"]})
        ok, out = run(s)
        self.assertTrue(ok)
        self.assertEqual(s.log, ["conf"])
        self.assertNotIn("::warning::", out)

    def test_blocked_server_is_changed_for_one_that_opens(self):
        s = Fake([A, B, C, E], {"conf": ["www.gov.br", "der.se.gov.br"], C.name: ["dados.antt.gov.br"], E.name: []})
        ok, out = run(s)
        self.assertTrue(ok)
        self.assertEqual((s.log, s.standing), (["conf", C.name], C.name))
        self.assertIn("fechados: www.gov.br, der.se.gov.br", out)
        self.assertIn("fica br-for-wg-001 (Fortaleza)", out)

    def test_when_none_is_enough_the_best_stays_with_a_warning(self):
        three = ["www.gov.br", "der.se.gov.br", "dados.antt.gov.br"]
        s = Fake([A, B, C, E], {"conf": three, C.name: three[:2], E.name: three, B.name: three})
        ok, out = run(s)
        self.assertTrue(ok)
        self.assertEqual(s.standing, C.name)
        self.assertEqual(s.log[-1], C.name)     # voltou para o melhor depois de tentar todos
        self.assertIn("::warning::a VPN não abriu 2 sites", out)

    def test_a_tie_goes_to_each_provider_in_turn(self):
        # 27/12/2026: por Fortaleza não abria Curitiba, pela Eisenia não abria a SIE-SC, e ganhava sempre Fortaleza
        both = ["www.gov.br", "der.se.gov.br"]
        for turn, winner in ((0, C.name), (1, E.name), (2, C.name)):
            s = Fake([A, C, E], {"conf": [*both, "dados.antt.gov.br"], C.name: both, E.name: both[::-1]})
            self.assertTrue(run(s, turn=turn)[0])
            self.assertEqual((s.log[0], s.standing), ("conf", winner), turn)
        with mock.patch.dict(os.environ, {"WG_CONF": CONF, "TUNNEL_HOSTS": "www.gov.br"}), \
                mock.patch.object(tunnel, "up", return_value=True) as up:
            self.assertEqual(tunnel.main(["up"]), 0)
        self.assertEqual(up.call_args.kwargs["turn"], date.today().toordinal())

    def test_server_that_does_not_come_up_is_skipped(self):
        s = Fake([A, C, E], {E.name: []})
        self.assertTrue(run(s)[0])
        self.assertEqual((s.log, s.standing), (["conf", C.name, E.name], E.name))

    def test_no_server_leaves_nothing_standing(self):
        s = Fake([A, C], {})
        self.assertFalse(run(s)[0])
        self.assertIsNone(s.standing)
        s = Fake([A, C], {"conf": [], C.name: []}, brazil=False)
        self.assertFalse(run(s)[0])
        self.assertIsNone(s.standing)

    def test_no_address_means_no_tunnel(self):
        s = Fake([A], {"conf": []}, ips=())
        self.assertFalse(run(s)[0])
        self.assertEqual(s.log, [])

    def test_search_stops_when_the_time_is_over(self):
        three = ["www.gov.br", "der.se.gov.br", "dados.antt.gov.br"]
        ticks = iter([0.0, 10.0, tunnel.BUDGET_S + 1, tunnel.BUDGET_S + 2])
        s = Fake([A, B, C, E], {"conf": three, C.name: three[:2], E.name: [], B.name: []})
        self.assertTrue(run(s, clock=lambda: next(ticks))[0])
        self.assertEqual(s.log, ["conf", C.name])

    def test_the_configuration_never_reaches_the_log(self):
        s = Fake([A, B, C, E], {"conf": ["www.gov.br", "der.se.gov.br"], C.name: []})
        out = run(s)[1]
        for secret in ("SEGREDO", "10.1.2.3", "chaveA", "chaveC", "PrivateKey"):
            self.assertNotIn(secret, out)


class SpareHosts(unittest.TestCase):
    def test_a_spare_address_goes_through_the_tunnel_but_does_not_choose_the_server(self):
        asked = {}

        class Seen(Fake):
            def addresses(self, hosts):
                asked["routed"] = list(hosts)
                return self.ips

            def closed(self, hosts):
                asked["checked"] = list(hosts)
                return []

        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(tunnel.up(CONF, ["www.gov.br", *tunnel.SPARE_HOSTS], Seen([A], {"conf": []})))
        self.assertEqual(asked, {"routed": ["www.gov.br", *tunnel.SPARE_HOSTS], "checked": ["www.gov.br"]})


class Relays(unittest.TestCase):
    def test_list_that_does_not_answer_uses_the_stored_one(self):
        with mock.patch.object(tunnel.requests, "get", side_effect=tunnel.requests.ConnectionError("fora")), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tunnel.System().relays(), list(tunnel.FALLBACK))

    def test_main_without_the_secret_says_no(self):
        with mock.patch.dict(os.environ, {"WG_CONF": "", "TUNNEL_HOSTS": "www.gov.br"}), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tunnel.main(["up"]), 1)


if __name__ == "__main__":
    unittest.main()
