"""Rotina da geração (scripts/routine.py): commit semanal com nova tentativa, limpeza das releases, issue de
falha e vigia da publicação, com um gh falso."""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone

_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "scripts", "routine.py"))
_spec = importlib.util.spec_from_file_location("routine", _PATH)
assert _spec is not None and _spec.loader is not None
rt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rt)


def utc(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)


def issue(number, title, author="app/github-actions", **more):
    """Uma issue como o gh a devolve: a do robô do Actions (os campos são os das issues de aviso já abertas), ou a de uma pessoa."""
    return {"number": number, "title": title, "author": {"is_bot": author.startswith("app/"), "login": author}, **more}


class FakeGh:
    def __init__(self, answers=None):
        self.calls = []
        self.answers = answers or {}

    def __call__(self, args):
        self.calls.append(list(args))
        for prefix, out in self.answers.items():
            if list(args[:len(prefix)]) == list(prefix):
                if isinstance(out, Exception):
                    raise out
                return out
        return ""


class Mode(unittest.TestCase):
    def test_week_starts_on_sunday_midnight_in_brasilia(self):
        # domingo 08/11/2026 00:00 em Brasília = 03:00 UTC
        self.assertEqual(rt.week_start(utc("2026-11-08T06:17:00")), utc("2026-11-08T03:00:00"))
        self.assertEqual(rt.week_start(utc("2026-11-11T12:00:00")), utc("2026-11-08T03:00:00"))   # quarta
        self.assertEqual(rt.week_start(utc("2026-11-08T02:00:00")), utc("2026-11-01T03:00:00"))   # sábado à noite em Brasília

    def test_sunday_commits_when_the_repository_is_from_last_week(self):
        self.assertEqual(rt.mode("2026-11-01T06:50:00Z", "schedule", True, utc("2026-11-08T06:17:00")), "commit")

    def test_second_sunday_trigger_after_a_commit_only_releases(self):
        self.assertEqual(rt.mode("2026-11-08T07:00:00Z", "schedule", True, utc("2026-11-08T12:17:00")), "release")

    def test_failed_sunday_is_retried_on_monday(self):
        self.assertEqual(rt.mode("2026-11-01T06:50:00Z", "schedule", True, utc("2026-11-09T06:17:00")), "commit")

    def test_weekdays_after_the_weekly_commit_only_release(self):
        self.assertEqual(rt.mode("2026-11-08T07:00:00Z", "schedule", True, utc("2026-11-12T06:17:00")), "release")

    def test_manual_publish_always_commits_and_without_publish_nothing(self):
        self.assertEqual(rt.mode("2026-11-08T07:00:00Z", "workflow_dispatch", True, utc("2026-11-10T15:00:00")), "commit")
        self.assertEqual(rt.mode("2026-11-01T07:00:00Z", "workflow_dispatch", False, utc("2026-11-10T15:00:00")), "none")
        self.assertEqual(rt.mode(None, "schedule", True, utc("2026-11-10T06:17:00")), "commit")

    def test_a_commit_whose_release_did_not_come_out_is_done_again(self):
        now = utc("2026-11-08T12:17:00")                         # o segundo disparo do domingo em que a release falhou
        self.assertEqual(rt.mode("2026-11-08T07:00:00Z", "schedule", True, now, released=False), "recommit")
        self.assertEqual(rt.mode("2026-11-08T07:00:00Z", "workflow_dispatch", True, now, released=False), "recommit")
        self.assertEqual(rt.mode("2026-11-08T07:00:00Z", "workflow_dispatch", False, now, released=False), "none")

    def test_the_release_the_catalog_points_to(self):
        cat = {"contract": {"release_url": "https://github.com/x/y/releases/download/dados-2026-12-27/"}}

        def gh(answer):
            return FakeGh({("release", "view", "dados-2026-12-27", "--repo", "x/y"): answer})
        gone = subprocess.CalledProcessError(1, "gh", stderr="release not found\n")
        offline = subprocess.CalledProcessError(1, "gh", stderr="error connecting to api.github.com\n")
        for answer, expected in (('{"isDraft": false}', True), ('{"isDraft": true}', False), (gone, False),
                                 (offline, True), ("", True)):      # sem resposta, o modo é o de sempre
            self.assertEqual(rt.has_release("x/y", cat, gh(answer)), expected, answer)
        self.assertTrue(rt.has_release("x/y", {"built_at": "2026-10-06T13:43:38Z"}, gh(gone)))   # catálogo sem o bloco


class Prune(unittest.TestCase):
    def _gh(self, releases):
        return FakeGh({("api",): json.dumps([releases])})

    def test_old_daily_releases_go_weekly_and_recent_stay(self):
        now = utc("2027-03-01T07:00:00")
        rels = [
            {"tag_name": "dados-2026-10-06", "created_at": "2026-10-06T13:44:14Z", "body": "... no commit desta versão."},
            {"tag_name": "dados-2026-11-09", "created_at": "2026-11-09T07:00:00Z", "body": "Estes dados estão só nesta release"},
            {"tag_name": "dados-2026-11-10-1530", "created_at": "2026-11-10T15:30:00Z", "body": ""},
            {"tag_name": "dados-2027-02-20", "created_at": "2027-02-20T07:00:00Z", "body": "só nesta release"},
            {"tag_name": "v1.0", "created_at": "2026-01-01T00:00:00Z", "body": ""},
        ]
        gh = self._gh(rels)
        gone = rt.prune("x/y", now, gh)
        self.assertEqual(gone, ["dados-2026-11-09", "dados-2026-11-10-1530"])
        self.assertIn(["release", "delete", "dados-2026-11-09", "--repo", "x/y", "--yes", "--cleanup-tag"], gh.calls)

    def test_the_age_is_counted_from_the_publication_and_not_from_the_commit_of_the_tag(self):
        # a de sábado aponta para o commit do domingo anterior: pelo created_at, sairia 6 dias antes
        rels = [{"tag_name": "dados-2026-12-27", "created_at": "2026-12-27T07:00:00Z", "published_at": "2026-12-27T07:10:00Z",
                 "body": ""},
                {"tag_name": "dados-2026-12-26", "created_at": "2026-12-20T13:08:36Z", "published_at": "2026-12-26T07:00:00Z",
                 "body": ""}]
        self.assertEqual(rt.prune("x/y", utc("2027-03-23T07:00:00"), self._gh(rels)), [])    # 87 dias
        self.assertEqual(rt.prune("x/y", utc("2027-03-27T07:00:00"), self._gh(rels)), ["dados-2026-12-26"])

    def test_the_newest_release_is_never_deleted(self):
        rels = [{"tag_name": "dados-2026-01-01", "created_at": "2026-01-01T07:00:00Z", "body": ""}]
        self.assertEqual(rt.prune("x/y", utc("2027-01-01T00:00:00"), self._gh(rels)), [])


class Notify(unittest.TestCase):
    URL = "https://github.com/x/y/actions/runs/1"

    def test_first_failure_opens_the_issue(self):
        gh = FakeGh({("issue", "list"): "[]"})
        self.assertEqual(rt.notify("x/y", True, self.URL, utc("2026-11-09T06:30:00"), gh), "opened")
        create = [c for c in gh.calls if c[:2] == ["issue", "create"]][0]
        self.assertIn(rt.ISSUE_TITLE, create)
        self.assertIn("09/11/2026 03:30", create[create.index("--body") + 1])

    def test_next_failure_comments_on_the_open_issue(self):
        gh = FakeGh({("issue", "list"): json.dumps([issue(7, rt.ISSUE_TITLE)])})
        self.assertEqual(rt.notify("x/y", True, self.URL, utc("2026-11-10T06:30:00"), gh), "commented")
        self.assertEqual(gh.calls[-1][:3], ["issue", "comment", "7"])

    def test_success_closes_it_and_without_issue_does_nothing(self):
        gh = FakeGh({("issue", "list"): json.dumps([issue(7, rt.ISSUE_TITLE)])})
        self.assertEqual(rt.notify("x/y", False, self.URL, utc("2026-11-11T06:30:00"), gh), "closed")
        self.assertEqual(gh.calls[-1], ["issue", "close", "7", "--repo", "x/y"])
        self.assertEqual(rt.notify("x/y", False, self.URL, utc("2026-11-11T06:30:00"), FakeGh({("issue", "list"): "[]"})),
                         "nothing")

    def test_an_issue_with_a_similar_title_is_not_ours(self):
        gh = FakeGh({("issue", "list"): json.dumps([issue(3, "Geração falhando no fork")])})
        self.assertEqual(rt.notify("x/y", True, self.URL, utc("2026-11-09T06:30:00"), gh), "opened")

    def test_an_issue_with_our_title_from_someone_else_is_not_ours(self):
        """O repositório é público: qualquer pessoa pode abrir uma issue com este título."""
        for theirs in (issue(9, rt.ISSUE_TITLE, "visitante"), issue(9, rt.ISSUE_TITLE, "app/dependabot"),
                       {"number": 9, "title": rt.ISSUE_TITLE, "author": None}):          # a conta apagada vem sem autor
            gh = FakeGh({("issue", "list"): json.dumps([theirs])})
            self.assertEqual(rt.notify("x/y", True, self.URL, utc("2026-11-09T06:30:00"), gh), "opened")
            self.assertEqual(rt.notify("x/y", False, self.URL, utc("2026-11-09T06:30:00"), gh), "nothing")
            self.assertFalse([c for c in gh.calls if c[:2] in (["issue", "comment"], ["issue", "close"])])
            gh.answers["issue", "list"] = json.dumps([theirs, issue(7, rt.ISSUE_TITLE)])
            self.assertEqual(rt.notify("x/y", False, self.URL, utc("2026-11-09T06:30:00"), gh), "closed")
            self.assertEqual(gh.calls[-1], ["issue", "close", "7", "--repo", "x/y"])

    def test_the_list_asks_only_for_the_issues_of_the_robot(self):
        """Sem o filtro no GitHub, 30 issues alheias tirariam a do robô da página; e o --app só acha algo junto do --search."""
        gh = FakeGh({("issue", "list"): "[]"})
        rt.notify("x/y", False, self.URL, utc("2026-11-09T06:30:00"), gh)
        call = gh.calls[0]
        self.assertEqual("github-actions", call[call.index("--app") + 1])
        self.assertIn(rt.ISSUE_TITLE, call[call.index("--search") + 1])
        self.assertIn("author", call[call.index("--json") + 1].split(","))


def _stale(source, copy_date, days, reason="download falhou (ConnectTimeout)"):
    return {"source": source, "copy_date": copy_date, "days": days, "reason": reason}


class StaleSources(unittest.TestCase):
    """Fonte parada: o campo `stale` do catálogo do build vira a lista do alerta."""
    BUILT_AT = "2026-11-22T06:30:00Z"

    def _catalog(self, *entries):
        return {"built_at": self.BUILT_AT, "stale": [
            {"source": s, "copy_date": d, "reason": r} for s, d, r in entries]}

    def test_only_copies_of_three_days_or_more_count_and_the_oldest_comes_first(self):
        cat = self._catalog(("OSM sul", "2026-11-19", "baixar a versão nova falhou (HTTPError)"),   # 3 dias
                            ("Inmetro GO", "2026-11-21", "download falhou"),                         # 1
                            ("EPTC (radares)", "2026-11-20", "Power BI falhou"),                     # 2
                            ("CET-SP (radares)", "2026-11-10", "Power BI e CSV falharam"))           # 12
        found = rt.stale_sources(cat)
        self.assertEqual([(e["source"], e["days"]) for e in found], [("CET-SP (radares)", 12), ("OSM sul", 3)])
        self.assertEqual(found[1], {"source": "OSM sul", "copy_date": "2026-11-19", "days": 3,
                                    "reason": "baixar a versão nova falhou (HTTPError)"})

    def test_the_limit_is_three_days(self):
        self.assertEqual(rt.STALE_DAYS, 3)

    def test_no_field_or_unreadable_entries_give_nothing(self):
        self.assertEqual(rt.stale_sources({"built_at": self.BUILT_AT}), [])
        self.assertEqual(rt.stale_sources(self._catalog(("X", "ontem", ""), ("Y", "", ""))), [])
        self.assertEqual(rt.stale_sources({"built_at": self.BUILT_AT, "stale": [{"copy_date": "2026-11-01"}, "x"]}), [])

    def test_the_command_prints_compact_json_and_survives_a_missing_catalog(self):
        import contextlib
        import io
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "catalogo.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(self._catalog(("OSM sul", "2026-11-18", "x")), f)
            for catalog, expected in ((path, [_stale("OSM sul", "2026-11-18", 4, "x")]),
                                      (os.path.join(tmp, "nao-existe.json"), [])):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    self.assertEqual(rt.main(["stale", "--catalog", catalog]), 0)
                self.assertEqual(json.loads(out.getvalue()), expected)
                self.assertEqual(len(out.getvalue().strip().splitlines()), 1)


class NotifyStale(unittest.TestCase):
    URL = "https://github.com/x/y/actions/runs/1"
    NOW = utc("2026-11-22T06:30:00")
    PARADA = [_stale("OSM sul", "2026-11-19", 3, "baixar a versão nova falhou (HTTPError)")]

    def _open(self):
        return FakeGh({("issue", "list"): json.dumps([issue(7, rt.ISSUE_TITLE)])})

    def test_a_source_stopped_for_three_days_opens_the_issue_even_if_the_job_is_green(self):
        gh = FakeGh({("issue", "list"): "[]"})
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=self.PARADA), "opened")
        create = [c for c in gh.calls if c[:2] == ["issue", "create"]][0]
        body = create[create.index("--body") + 1]
        self.assertIn(rt.ISSUE_TITLE, create)
        self.assertIn("22/11/2026 03:30", body)
        self.assertIn("| OSM sul | 19/11/2026 | 3 dias | baixar a versão nova falhou (HTTPError) |", body)
        self.assertIn(self.URL, body)

    def test_it_comments_if_the_issue_is_already_open(self):
        gh = self._open()
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=self.PARADA), "commented")
        self.assertEqual(gh.calls[-1][:3], ["issue", "comment", "7"])
        self.assertIn("OSM sul", gh.calls[-1][gh.calls[-1].index("--body") + 1])
        self.assertFalse([c for c in gh.calls if c[:2] in (["issue", "close"], ["issue", "create"])])

    def test_copies_of_one_or_two_days_do_nothing(self):
        recent = [_stale("Inmetro GO", "2026-11-21", 1), _stale("EPTC (radares)", "2026-11-20", 2)]
        gh = FakeGh({("issue", "list"): "[]"})
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=recent), "nothing")
        self.assertEqual([c[:2] for c in gh.calls], [["issue", "list"]])
        # com a issue aberta, cópia recente conta como normal: fecha
        gh = self._open()
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=recent), "closed")

    def test_it_closes_when_there_is_no_failure_and_no_stopped_source(self):
        gh = self._open()
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=[]), "closed")
        self.assertEqual(gh.calls[-1], ["issue", "close", "7", "--repo", "x/y"])
        self.assertIn("sem fonte parada", gh.calls[-2][gh.calls[-2].index("--body") + 1])

    def test_a_stopped_source_keeps_the_issue_open(self):
        gh = self._open()
        rt.notify("x/y", False, self.URL, self.NOW, gh, stale=self.PARADA)
        self.assertFalse([c for c in gh.calls if c[:2] == ["issue", "close"]])

    def test_a_failed_job_still_opens_and_lists_the_sources_too(self):
        gh = FakeGh({("issue", "list"): "[]"})
        self.assertEqual(rt.notify("x/y", True, self.URL, self.NOW, gh), "opened")
        body = gh.calls[-1][gh.calls[-1].index("--body") + 1]
        self.assertIn("falhou", body)
        self.assertNotIn("| Fonte |", body)
        gh = FakeGh({("issue", "list"): "[]"})
        self.assertEqual(rt.notify("x/y", True, self.URL, self.NOW, gh, stale=self.PARADA), "opened")
        body = gh.calls[-1][gh.calls[-1].index("--body") + 1]
        self.assertIn("falhou", body)
        self.assertIn("OSM sul", body)

    def test_the_command_takes_the_json_of_the_stale_command(self):
        import contextlib
        import io
        from unittest import mock
        calls = []

        def fake_notify(*args, **kw):
            calls.append((args, kw))
            return "opened"
        with mock.patch.object(rt, "notify", fake_notify), contextlib.redirect_stdout(io.StringIO()):
            rt.main(["notify", "--repo", "x/y", "--run-url", self.URL, "--stale", json.dumps(self.PARADA)])
            rt.main(["notify", "--repo", "x/y", "--run-url", self.URL, "--stale", "isto não é json"])
            rt.main(["notify", "--repo", "x/y", "--run-url", self.URL])
        self.assertEqual([kw["stale"] for _, kw in calls], [self.PARADA, [], []])


class IssueText(unittest.TestCase):
    """A issue diz no começo o que está parado hoje, e só comenta quando isso muda (a de 09/12/2026 passou de 600 linhas em
    três semanas, uma lista inteira por geração, e o corpo dela seguia falando de Curitiba)."""
    URL = "https://github.com/x/y/actions/runs/9"
    NOW = utc("2027-01-01T16:15:00")
    INMETRO = [_stale(f"Inmetro {uf}", "2026-12-23", 9, "download falhou (ConnectionError em servicos.rbmlq.gov.br)")
               for uf in ("AC", "AL", "AM")]
    ANTT = [_stale("ANTT", "2026-12-23", 9, "atualização ConnectionError em dados.antt.gov.br")]

    def _open(self, body=""):
        return FakeGh({("issue", "list"): json.dumps([issue(7, rt.ISSUE_TITLE, body=body)])})

    @staticmethod
    def _sent(gh, verb):
        return [c[c.index("--body") + 1] for c in gh.calls if c[:2] == ["issue", verb]]

    def _body_after(self, stale, body="", failed=False, now=None):
        gh = self._open(body)
        rt.notify("x/y", failed, self.URL, now or self.NOW, gh, stale=stale)
        return self._sent(gh, "edit")[0], gh

    def test_the_body_says_what_is_stopped_today_and_since_when(self):
        body, _ = self._body_after(self.ANTT + self.INMETRO)
        self.assertIn("| Inmetro (3 estados: AC, AL, AM) | 23/12/2026 | 9 dias |", body)
        self.assertIn("| ANTT | 23/12/2026 | 9 dias |", body)
        shown = body.split("-->", 1)[1]             # o que a pessoa lê, sem o estado escondido
        self.assertEqual(shown.count("servicos.rbmlq.gov.br"), 1)
        self.assertIn("01/01/2027 13:15", body)
        self.assertIn(self.URL, body)

    def test_the_same_list_the_next_day_updates_the_body_without_a_comment(self):
        body, _ = self._body_after(self.ANTT + self.INMETRO)
        older = [dict(e, days=10) for e in self.ANTT + self.INMETRO]
        gh = self._open(body)
        self.assertEqual(rt.notify("x/y", False, self.URL, utc("2027-01-02T16:15:00"), gh, stale=older), "updated")
        self.assertIn("10 dias", self._sent(gh, "edit")[0])
        self.assertEqual(self._sent(gh, "comment"), [])

    def test_a_change_is_commented_in_a_few_lines(self):
        body, _ = self._body_after(self.ANTT + self.INMETRO)
        gh = self._open(body)
        curitiba = _stale("capitais", "2026-12-28", 4)
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=self.ANTT + [curitiba]), "commented")
        (comment,) = self._sent(gh, "comment")
        self.assertIn("Pararam: capitais", comment)
        self.assertIn("Voltaram: Inmetro (3 estados: AC, AL, AM)", comment)
        self.assertNotIn("ANTT", comment)
        self.assertLessEqual(len(comment.splitlines()), 6)

    def test_a_failure_is_always_commented_and_keeps_the_last_list(self):
        body, _ = self._body_after(self.ANTT)
        failed, gh = self._body_after([], body=body, failed=True)
        self.assertIn("falhou", failed)
        self.assertIn("| ANTT | 23/12/2026 | 9 dias |", failed)
        self.assertIn("falhou", self._sent(gh, "comment")[0])
        again = self._open(failed)
        self.assertEqual(rt.notify("x/y", True, self.URL, self.NOW, again), "commented")
        back = self._open(failed)
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, back, stale=self.ANTT), "commented")
        self.assertIn("voltou a passar", self._sent(back, "comment")[0])

    def test_closing_leaves_the_body_without_the_old_list(self):
        body, _ = self._body_after(self.ANTT)
        gh = self._open(body)
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=[]), "closed")
        self.assertNotIn("| ANTT |", self._sent(gh, "edit")[0])

    def test_a_reason_cannot_break_the_table_or_the_hidden_state(self):
        hostile = [_stale("A", "2026-12-20", 12, "x | y --> <!-- z\nfim")]
        body, _ = self._body_after(hostile)
        self.assertEqual(body.count("-->"), 1)
        row = next(line for line in body.splitlines() if line.startswith("| A |"))
        self.assertEqual(row.count("|"), 5)
        gh = self._open(body)
        self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=hostile), "updated")

    def test_an_unreadable_state_counts_as_a_change(self):
        for body in ("texto antigo, sem estado", "<!-- pardal-estado: {quebrado -->", "<!-- pardal-estado: [1] -->"):
            gh = self._open(body)
            self.assertEqual(rt.notify("x/y", False, self.URL, self.NOW, gh, stale=self.ANTT), "commented")
            self.assertTrue(self._sent(gh, "edit"))


class NotifyStep(unittest.TestCase):
    """O passo do job notify do gerar-dados.yml, rodado de verdade no bash, com um python3 que só anota a chamada."""
    WORKFLOW = os.path.join(os.path.dirname(_PATH), "..", "..", ".github", "workflows", "gerar-dados.yml")

    def _script(self):
        with open(self.WORKFLOW, encoding="utf-8") as f:
            step = f.read().split("- name: Abre, comenta ou fecha a issue\n", 1)[1]
        lines = step.split("        run: |\n", 1)[1].split("\n")
        body = []
        for line in lines:
            if line.strip() and not line.startswith(" " * 10):
                break
            body.append(line[10:])
        return "\n".join(body)

    def _call(self, interval, generate):
        """Os argumentos passados ao routine.py, ou "" se o passo não o chamou."""
        with tempfile.TemporaryDirectory() as folder:
            log = os.path.join(folder, "chamada")
            fake = os.path.join(folder, "python3")
            with open(fake, "w", encoding="utf-8") as f:
                f.write(f'#!/bin/sh\necho "$@" >> "{log}"\n')
            os.chmod(fake, 0o755)
            env = {"PATH": folder + os.pathsep + os.environ["PATH"], "INTERVAL": interval, "GENERATE": generate,
                   "STALE": "", "GITHUB_REPOSITORY": "x/y", "RUN_URL": "u"}
            subprocess.run(["bash", "-e", "-c", self._script()], env=env, check=True, capture_output=True)
            if not os.path.exists(log):
                return ""
            with open(log, encoding="utf-8") as f:
                return f.read()

    def test_failed_or_out_of_time_opens_the_issue(self):
        # o job que passa do timeout-minutes termina como cancelled
        for interval, generate in (("success", "failure"), ("failure", "skipped"), ("success", "cancelled"),
                                   ("cancelled", "skipped")):
            with self.subTest(interval=interval, generate=generate):
                self.assertIn("--failed", self._call(interval, generate))

    def test_passed_closes_and_not_due_does_nothing(self):
        call = self._call("success", "success")
        self.assertIn("notify", call)
        self.assertNotIn("--failed", call)
        self.assertEqual(self._call("success", "skipped"), "")

    def test_the_job_only_runs_on_the_schedule(self):
        with open(self.WORKFLOW, encoding="utf-8") as f:
            job = f.read().split("\n  notify:\n", 1)[1]
        self.assertIn("if: always() && github.event_name == 'schedule' && ", job)


class Watch(unittest.TestCase):
    """A publicação parou? O vigia roda fora da geração (vigia.yml) e só olha a data da última release."""
    URL = "https://github.com/x/y/actions/runs/9"
    RUN = "https://github.com/x/y/actions/runs/8"
    ISSUE = issue(12, "Publicação parada", updatedAt="2026-12-28T00:10:00Z")
    WORKFLOW = "repos/x/y/actions/workflows/gerar-dados.yml"

    def _gh(self, issue=None, releases=None, state="active", conclusion="success", **changed):
        """Os campos e as datas são os de 2026-12-24: a release diária aponta para o commit de domingo (created_at)."""
        if releases is None:
            releases = [{"tag_name": f"dados-2026-12-{d}", "created_at": "2026-12-20T13:08:36Z", "draft": False,
                         "published_at": f"2026-12-{d}T14:43:51Z"} for d in (24, 23, 22)]
        answers = {
            "releases": json.dumps(releases),
            "state": json.dumps({"state": state}),
            "runs": json.dumps({"workflow_runs": [{"created_at": "2026-12-27T18:51:00Z", "status": "completed",
                                                   "conclusion": conclusion, "html_url": self.RUN}]}),
            "commits": json.dumps([{"commit": {"committer": {"date": "2026-12-20T13:08:36Z"}}}]), **changed}
        return FakeGh({("issue", "list"): json.dumps([issue] if issue else []),
                       ("api", "repos/x/y/releases?per_page=30"): answers["releases"],
                       ("api", self.WORKFLOW): answers["state"],
                       ("api", self.WORKFLOW + "/runs?event=schedule&per_page=1"): answers["runs"],
                       ("api", "repos/x/y/commits?per_page=1"): answers["commits"]})

    def _body(self, gh, command="create"):
        call = [c for c in gh.calls if c[:2] == ["issue", command]][0]
        return call[call.index("--body") + 1]

    def test_with_a_release_a_day_it_stays_quiet(self):
        gh = self._gh()
        # o commit da etiqueta já tem 5 dias: o que conta é a publicação
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-25T23:41:00"), gh), "nothing")
        self.assertEqual([c[:2] for c in gh.calls], [["api", "repos/x/y/releases?per_page=30"], ["issue", "list"]])

    def test_three_days_without_a_release_open_the_issue(self):
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-27T14:00:00"), self._gh()), "nothing")   # 2 dias e 23 h
        gh = self._gh()
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-27T23:41:00"), gh), "opened")
        self.assertIn(rt.WATCH_TITLE, [c for c in gh.calls if c[:2] == ["issue", "create"]][0])
        body = self._body(gh)
        self.assertIn("dados-2026-12-24, de 24/12/2026 11:43 (Brasília), há 3 dias", body)
        self.assertIn("O workflow Gerar dados está ligado.", body)
        self.assertIn(f"A última execução agendada é de 27/12/2026 15:51 e passou: {self.RUN}", body)
        self.assertIn("o último é de 20/12/2026: sem outro, a geração e este vigia param em **18/02/2027**", body)
        self.assertIn(self.URL, body)
        order = [body.index(s) for s in ("1. Se o workflow", "2. Veja a última", "3. Rode à mão")]
        self.assertEqual(order, sorted(order))

    def test_it_says_that_the_workflow_is_off_and_how_the_last_run_ended(self):
        gh = self._gh(state="disabled_inactivity", conclusion="cancelled")
        rt.watch("x/y", self.URL, utc("2027-03-01T23:41:00"), gh)
        body = self._body(gh)
        self.assertIn("está **desligado** (disabled_inactivity)", body)
        self.assertIn("e foi cancelada", body)
        self.assertIn("o prazo venceu em 18/02/2027", body)

    def test_it_reminds_once_a_week(self):
        gh = self._gh(self.ISSUE)
        self.assertEqual(rt.watch("x/y", self.URL, utc("2027-01-02T23:41:00"), gh), "nothing")
        self.assertFalse([c for c in gh.calls if c[0] == "issue" and c[1] != "list"])
        self.assertEqual(rt.watch("x/y", self.URL, utc("2027-01-03T23:20:00"), gh), "commented")   # disparou 21 min antes
        self.assertEqual(gh.calls[-1][:3], ["issue", "comment", "12"])
        self.assertIn("Continua parada. A última release de dados é a dados-2026-12-24", self._body(gh, "comment"))

    def test_someone_else_cannot_silence_it(self):
        """Uma issue alheia com o título do vigia e um comentário por dia faria toda conferência responder "já avisei"."""
        gh = self._gh(issue(9, rt.WATCH_TITLE, "visitante", updatedAt="2026-12-27T23:00:00Z"))
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-27T23:41:00"), gh), "opened")
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-25T23:41:00"), gh), "nothing")      # e não fecha a alheia
        self.assertFalse([c for c in gh.calls if c[:2] in (["issue", "comment"], ["issue", "close"])])

    def test_a_new_release_closes_it(self):
        gh = self._gh(self.ISSUE)
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-25T23:41:00"), gh), "closed")
        self.assertIn("dados-2026-12-24", self._body(gh, "comment"))
        self.assertEqual(gh.calls[-1], ["issue", "close", "12", "--repo", "x/y"])

    def test_drafts_and_other_tags_are_not_a_publication(self):
        old = {"tag_name": "dados-2026-12-20", "created_at": "2026-12-20T13:08:36Z", "published_at": "2026-12-20T14:00:00Z"}
        draft = {"tag_name": "dados-2026-12-24", "created_at": "2026-12-24T14:00:00Z", "published_at": None, "draft": True}
        other = {"tag_name": "v1.0", "created_at": "2026-12-24T14:00:00Z", "published_at": "2026-12-24T14:00:00Z"}
        gh = self._gh(releases=[other, draft, old])
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-24T23:41:00"), gh), "opened")
        self.assertIn("dados-2026-12-20", self._body(gh))
        gh = self._gh(releases=[other])
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-24T23:41:00"), gh), "opened")
        self.assertIn("não tem nenhuma release de dados", self._body(gh))

    def test_what_cannot_be_read_does_not_hold_the_issue_back(self):
        error = subprocess.CalledProcessError(1, "gh")
        gh = self._gh(runs=error, commits=error)
        gh.answers["api", self.WORKFLOW] = error
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-27T23:41:00"), gh), "opened")
        body = self._body(gh)
        self.assertIn("Não deu para ler se o workflow", body)
        self.assertIn("Não deu para ler a última execução", body)
        self.assertIn("60 dias sem commit, e este vigia para junto", body)

    def test_without_the_list_of_releases_it_does_not_guess(self):
        gh = self._gh(releases=[])
        gh.answers["api", "repos/x/y/releases?per_page=30"] = subprocess.CalledProcessError(1, "gh")
        with self.assertRaises(subprocess.CalledProcessError):
            rt.watch("x/y", self.URL, utc("2026-12-27T23:41:00"), gh)
        self.assertFalse([c for c in gh.calls if c[0] == "issue"])

    def test_the_two_issues_do_not_mix(self):
        both = [issue(7, rt.ISSUE_TITLE, updatedAt="2026-12-24T14:44:00Z"), self.ISSUE]
        gh = self._gh()
        gh.answers["issue", "list"] = json.dumps(both)
        self.assertEqual(rt.watch("x/y", self.URL, utc("2026-12-25T23:41:00"), gh), "closed")
        self.assertEqual(gh.calls[-1][2], "12")
        self.assertEqual(rt.notify("x/y", False, self.URL, utc("2026-12-25T23:41:00"), gh), "closed")
        self.assertEqual(gh.calls[-1][2], "7")


class WatchWiring(unittest.TestCase):
    """O vigia só serve se não depender da geração."""
    FOLDER = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "workflows")

    def _read(self, name):
        with open(os.path.join(self.FOLDER, name), encoding="utf-8") as f:
            return f.read()

    def test_it_runs_every_day_in_a_workflow_of_its_own(self):
        text = self._read("vigia.yml")
        self.assertRegex(text, r'\n  schedule:\n    - cron: "\d+ \d+ \* \* \*"')
        self.assertIn("python3 gerador/scripts/routine.py watch --repo", text)
        self.assertIn("sparse-checkout: gerador/scripts/routine.py", text)
        self.assertIn("if: github.repository == 'murkiriel/pardal'", text)
        self.assertNotIn("routine.py watch", self._read("gerar-dados.yml"))

    def test_it_can_read_what_it_reports_and_only_writes_issues(self):
        permissions = self._read("vigia.yml").split("\npermissions:\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual([ln.split("#")[0].strip() for ln in permissions.splitlines()],
                         ["contents: read", "actions: read", "issues: write"])

    def test_the_workflow_it_watches_exists(self):
        self.assertTrue(os.path.exists(os.path.join(self.FOLDER, rt.WORKFLOW)))


class WorkflowWiring(unittest.TestCase):
    """O notify só tem o script: a lista de fontes paradas passa pela saída do job generate."""
    PATH = os.path.join(os.path.dirname(__file__), "..", "..", "..", ".github", "workflows", "gerar-dados.yml")

    def setUp(self):
        with open(self.PATH, encoding="utf-8") as f:
            self.text = f.read()

    def test_warnings_the_tests_provoke_are_not_shown_as_the_runs_own(self):
        for name in ("gerar-dados.yml", "testes.yml"):
            with open(os.path.join(os.path.dirname(self.PATH), name), encoding="utf-8") as f:
                step = f.read().split("- name: Testes do gerador\n", 1)[1].split("\n\n", 1)[0]
            body = [ln.strip() for ln in step.split("run: |\n", 1)[1].splitlines()]
            self.assertEqual(body, ['echo "::stop-commands::testes-do-gerador"', "trap 'echo \"::testes-do-gerador::\"' EXIT",
                                    "python -m unittest discover -s datakit/tests -t ."], name)

    def test_generate_exposes_the_list_read_from_the_build_catalog(self):
        generate = self.text.split("\n  generate:\n", 1)[1].split("\n  notify:\n", 1)[0]
        self.assertIn("stale: ${{ steps.stale.outputs.stale }}", generate)
        self.assertIn("routine.py stale --catalog data/dist/catalogo.json", generate)
        self.assertIn("id: stale", generate)

    def test_notify_hands_it_to_both_calls(self):
        notify = self.text.split("\n  notify:\n", 1)[1]
        self.assertIn("STALE: ${{ needs.generate.outputs.stale }}", notify)
        self.assertEqual(notify.count('--stale "${STALE:-[]}"'), 2)
        self.assertIn("github.event_name == 'schedule'", notify)   # disparo à mão não mexe na issue


if __name__ == "__main__":
    unittest.main()
