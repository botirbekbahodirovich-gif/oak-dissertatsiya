"""search_log (migration 029): anonymous log of dissertation / scholar searches,
and scripts/log_retention.py.

Run:
    python3 -m unittest tests.test_search_log -v
"""
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SESSION_SECRET", "search-log-test-secret")

from utils import search_log  # noqa: E402
import log_retention  # noqa: E402


class FakeConn:
    def __init__(self, fail=False, counts=None):
        self.fail, self.counts = fail, counts or {}
        self.executed, self.commits, self.rollbacks, self.closed = [], 0, 0, False
        self._last = ""

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        if self.fail:
            raise RuntimeError('relation "search_log" does not exist')
        self.executed.append((" ".join(sql.split()), params))
        self._last = sql

    def fetchone(self):
        return (next((n for key, n in self.counts.items() if key in self._last), 0),)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True


class LogSearchTests(unittest.TestCase):
    def setUp(self):
        self.seen = {}
        for target, fn in (("get", self.seen.get),
                           ("set", lambda k, v, timeout=None: self.seen.__setitem__(k, v))):
            p = mock.patch.object(search_log.cache, target, side_effect=fn)
            p.start()
            self.addCleanup(p.stop)

    def _log(self, *args, conn=None):
        conn = conn or FakeConn()
        with mock.patch("data.get_connection", return_value=conn):
            return search_log.log_search(*args), conn

    def test_row_holds_only_kind_query_and_count(self):
        ok, conn = self._log("dissertation", "  raqamli   iqtisodiyot ", 42)
        self.assertTrue(ok)
        sql, params = conn.executed[0]
        self.assertEqual(sql, "INSERT INTO search_log (kind, query, result_count) VALUES (%s, %s, %s)")
        self.assertEqual(params, ("dissertation", "raqamli iqtisodiyot", 42))
        self.assertEqual((conn.commits, conn.closed), (1, True))

    def test_nothing_personal_is_written(self):
        source = (ROOT / "utils" / "search_log.py").read_text(encoding="utf-8")
        code = source.split('"""', 2)[2]
        for word in ("user_id", "current_user", "remote_addr", "ip_address", "session", "request"):
            self.assertNotIn(word, code, word)
        migration = (ROOT / "migrations" / "029_search_log.sql").read_text(encoding="utf-8")
        table = migration.split("CREATE TABLE IF NOT EXISTS search_log (", 1)[1].split(");", 1)[0]
        columns = re.findall(r"^\s{4}(\w+)\s", table, flags=re.M)
        self.assertEqual(columns, ["id", "kind", "query", "result_count", "created_at"])

    def test_short_empty_and_unknown_kind_are_skipped(self):
        for kind, query in (("dissertation", ""), ("dissertation", " a "), ("olim", None),
                            ("journal", "karimov")):
            ok, conn = self._log(kind, query, 1)
            self.assertFalse(ok)
            self.assertEqual(conn.executed, [])

    def test_long_query_is_cut(self):
        _, conn = self._log("olim", "x" * 500, 0)
        self.assertEqual(len(conn.executed[0][1][1]), 300)

    def test_repeat_within_the_window_is_written_once(self):
        first, _ = self._log("olim", "Karimov", 3)
        second, conn2 = self._log("olim", "  karimov ", 3)      # same text while typing
        other_kind, _ = self._log("dissertation", "Karimov", 9)
        self.assertEqual((first, second, other_kind), (True, False, True))
        self.assertEqual(conn2.executed, [])

    def test_errors_never_reach_the_search(self):
        ok, conn = self._log("olim", "Karimov", 3, conn=FakeConn(fail=True))
        self.assertFalse(ok)
        self.assertTrue(conn.closed)
        with mock.patch("data.get_connection", side_effect=RuntimeError("db yo'q")):
            self.assertFalse(search_log.log_search("olim", "Aliyev", 1))
        with mock.patch.object(search_log.cache, "get", side_effect=RuntimeError("kesh yo'q")):
            ok, _ = self._log("olim", "Valiyev", 1)
            self.assertTrue(ok)                                    # no cache -> still logged

    def test_negative_or_missing_count(self):
        _, conn = self._log("olim", "Karimov A", -5)
        self.assertEqual(conn.executed[0][1][2], 0)
        _, conn = self._log("olim", "Karimov B", None)
        self.assertEqual(conn.executed[0][1][2], 0)


class CallSiteTests(unittest.TestCase):
    """Both dissertation endpoints and the scholar catalog log page 1 only."""

    def test_call_sites(self):
        data_src = (ROOT / "data.py").read_text(encoding="utf-8")
        self.assertIn("if search and page == 1:\n        log_search('dissertation', search, total)", data_src)
        self.assertIn("if f['search'] and page == 1:\n        log_search('dissertation', f['search'], total)",
                      data_src)
        catalog = (ROOT / "blueprints" / "olimlar_catalog.py").read_text(encoding="utf-8")
        self.assertIn("if page == 1 and (filters.get('q') or '').strip():", catalog)
        self.assertIn("log_search('olim', filters.get('q'), total)", catalog)

    def test_guest_gate_runs_before_logging(self):
        data_src = (ROOT / "data.py").read_text(encoding="utf-8")
        body = data_src.split("def data():", 1)[1].split("def dissertatsiyalar_page", 1)[0]
        self.assertLess(body.index("_guest_gate_response()"), body.index("log_search("))


class RetentionTests(unittest.TestCase):
    def _run(self, argv, counts=None):
        conn = FakeConn(counts=counts or {"DELETE": 0})
        with mock.patch("data.get_connection", return_value=conn), \
                mock.patch("builtins.print") as out:
            code = log_retention.main(argv)
        return code, conn, "\n".join(str(c.args[0]) for c in out.call_args_list)

    def test_dry_run_only_counts(self):
        code, conn, text = self._run([], counts={"page_visits": 7, "search_log": 2})
        self.assertEqual(code, 0)
        self.assertTrue(all(sql.startswith("SELECT COUNT(*)") for sql, _ in conn.executed))
        self.assertEqual(len(conn.executed), 3)                  # topic log not touched by default
        self.assertIn("DRY-RUN", text)
        self.assertIn("7 ta (dry-run)", text)

    def test_yes_writes_with_the_default_periods(self):
        _, conn, _ = self._run(["--yes"], counts={"page_visits": 7, "search_log": 2})
        writes = [(sql, params) for sql, params in conn.executed if not sql.startswith("SELECT")]
        self.assertEqual([p for _, p in writes], [(12,), (30,), (24,)])
        self.assertTrue(writes[0][0].startswith("DELETE FROM page_visits WHERE visited_at <"))
        self.assertTrue(writes[1][0].startswith("UPDATE page_visits SET ip_address = CASE"))
        self.assertTrue(writes[2][0].startswith("DELETE FROM search_log"))
        self.assertFalse(any("topic_analysis_log" in sql for sql, _ in conn.executed))

    def test_nothing_to_do_writes_nothing(self):
        _, conn, _ = self._run(["--yes"], counts={})
        self.assertTrue(all(sql.startswith("SELECT COUNT(*)") for sql, _ in conn.executed))

    def test_topic_log_only_on_request(self):
        _, conn, _ = self._run(["--yes", "--topic-months", "24"], counts={"topic_analysis_log": 5})
        topic = [(sql, p) for sql, p in conn.executed if "topic_analysis_log" in sql]
        self.assertEqual([p for _, p in topic], [(24,), (24,)])
        self.assertTrue(topic[1][0].startswith("DELETE FROM topic_analysis_log"))

    def test_missing_table_is_skipped_not_fatal(self):
        conn = FakeConn(fail=True)
        with mock.patch("data.get_connection", return_value=conn), mock.patch("builtins.print") as out:
            self.assertEqual(log_retention.main(["--yes"]), 0)
        self.assertEqual(conn.rollbacks, 3)
        self.assertIn("o'tkazildi", str(out.call_args_list[0].args[0]))

    def test_ip_shortening_rule(self):
        sql = log_retention.SHORT_IP_SQL
        self.assertIn("'.0'", sql)                               # IPv4 -> /24
        self.assertIn("split_part(ip_address, ':', 3) || '::'", sql)   # IPv6 -> /48
        self.assertIn("ELSE ip_address END", sql)                # anything else untouched
        # Idempotent: an already shortened address is not selected again.
        update = log_retention.steps(mock.Mock(visits_months=12, ip_days=30, search_months=24,
                                               topic_months=0))[1]
        self.assertIn("ip_address <> CASE", update[2])

    def test_periods_must_be_positive(self):
        with self.assertRaises(SystemExit), mock.patch("sys.stderr"):
            log_retention.main(["--visits-months", "0"])


if __name__ == "__main__":
    unittest.main()
