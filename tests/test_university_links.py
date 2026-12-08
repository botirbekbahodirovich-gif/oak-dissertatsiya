"""Look-alike institution pages (2026-11 audit): only names with a real page
are linked; an old URL for anything else is 301 (exact council / institution)
or 410 + noindex.

Run:
    python3 -m unittest tests.test_university_links -v
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SESSION_SECRET", "uni-link-test-secret")

from utils import university_links as ul  # noqa: E402

TDYU = "Тошкент давлат юридик университети"
COUNCIL_LINE = TDYU + ", DSc.07/2025.27.12.Yu.01.03"
NAMES = (frozenset({TDYU, "Тошкент Давлат юридик университети", "Eski nom"}),
         frozenset({"toshkent davlat yuridik universiteti"}))


class Cursor:
    """Answers by SQL substring; records every statement."""

    def __init__(self, answers=None, fail=None):
        self.answers = answers or {}
        self.fail = fail
        self.sql = []
        self._rows = []

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))
        if self.fail and self.fail in sql:
            raise RuntimeError("relation does not exist")
        self._rows = []
        for needle, fn in self.answers.items():
            if needle in sql:
                self._rows = fn(params)
                break

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class HasPageTests(unittest.TestCase):
    def test_known_names_are_pages(self):
        with mock.patch.object(ul, "known_names", return_value=NAMES):
            self.assertTrue(ul.has_page(TDYU))
            self.assertTrue(ul.has_page("  " + TDYU + " "))
            self.assertTrue(ul.has_page("Eski nom"))                               # renamed -> 301
            self.assertTrue(ul.has_page("Toshkent Davlat Yuridik Universiteti"))    # universities, any case

    def test_council_lines_and_unmapped_spellings_are_not(self):
        with mock.patch.object(ul, "known_names", return_value=NAMES):
            self.assertFalse(ul.has_page(COUNCIL_LINE))
            self.assertFalse(ul.has_page("“" + TDYU + "”"))
            self.assertFalse(ul.has_page("тошкент давлат юридик университети"))     # map match is exact
            self.assertFalse(ul.has_page(""))
            self.assertFalse(ul.has_page(None))

    def test_fails_open_when_names_cannot_be_loaded(self):
        with mock.patch.object(ul, "known_names", return_value=None):
            self.assertTrue(ul.has_page(COUNCIL_LINE))

    def test_failed_load_is_cached_briefly(self):
        with mock.patch.object(ul.cache, "get", return_value=None), \
                mock.patch.object(ul.cache, "set") as cache_set, \
                mock.patch.object(ul, "_load_known_names", return_value=None):
            self.assertIsNone(ul.known_names())
        self.assertEqual(cache_set.call_args.kwargs["timeout"], 30)
        with mock.patch.object(ul.cache, "get", return_value=None), \
                mock.patch.object(ul.cache, "set") as cache_set, \
                mock.patch.object(ul, "_load_known_names", return_value=NAMES):
            self.assertEqual(ul.known_names(), NAMES)
        self.assertEqual(cache_set.call_args.kwargs["timeout"], ul._CACHE_TTL)


class SplitTests(unittest.TestCase):
    def test_code_formats(self):
        cases = {
            COUNCIL_LINE: (TDYU, "DSc.07/2025.27.12.Yu.01.03"),
            "Университет, PhD.03/30.05.2024.Ped.10.07": ("Университет", "PhD.03/30.05.2024.Ped.10.07"),
            "Тошкент давлат аграр университети, DSc.27.06.2017.Qx.13.01":
                ("Тошкент давлат аграр университети", "DSc.27.06.2017.Qx.13.01"),
            "Институт, DSc.03/2025.27.12.Fil.32.02 рақамли": ("Институт", "DSc.03/2025.27.12.Fil.32.02"),
        }
        for text, expected in cases.items():
            self.assertEqual(ul.split_council_text(text), expected, text)

    def test_no_code(self):
        self.assertEqual(ul.split_council_text(TDYU), (TDYU, ""))
        self.assertEqual(ul.split_council_text(TDYU + " ҳузуридаги"), (TDYU, ""))
        self.assertEqual(ul.split_council_text(TDYU + ". рақамли"), (TDYU, ""))

    def test_two_institutions_are_not_read_as_the_first(self):
        both = "Андижон давлат университети, Наманган давлат техника университети"
        self.assertEqual(ul.split_council_text(both), (both, ""))
        cur = Cursor({"FROM institution_map": lambda p: [("Андижон давлат университети",)]})
        self.assertIsNone(ul.legacy_target(cur, both))

    def test_council_at_an_institution_resolves_to_it(self):
        cur = Cursor({"FROM institution_map": lambda p: [(TDYU,)] if p[0] == TDYU else []})
        self.assertEqual(ul.legacy_target(cur, TDYU + " ҳузуридаги"),
                         "/university/" + ul.quote(TDYU, safe=""))


class LegacyTargetTests(unittest.TestCase):
    def test_known_council_code_wins(self):
        cur = Cursor({"FROM dissertations": lambda p: [(1,)],
                      "FROM institution_map": lambda p: [(TDYU,)]})
        self.assertEqual(ul.legacy_target(cur, COUNCIL_LINE),
                         "/councils/DSc.07/2025.27.12.Yu.01.03")
        self.assertEqual(cur.sql[0][1], ("DSc.07/2025.27.12.Yu.01.03",))

    def test_unknown_code_falls_back_to_the_institution(self):
        cur = Cursor({"FROM dissertations": lambda p: [],
                      "FROM institution_map": lambda p: [("Kanonik nom",)] if p[0] == TDYU else []})
        self.assertEqual(ul.legacy_target(cur, COUNCIL_LINE), "/university/Kanonik%20nom")

    def test_nothing_resolves(self):
        cur = Cursor({"FROM dissertations": lambda p: [], "FROM institution_map": lambda p: []})
        self.assertIsNone(ul.legacy_target(cur, COUNCIL_LINE))
        self.assertIsNone(ul.legacy_target(cur, "Sabirova Gulnoza"))

    def test_plain_unknown_name_is_never_guessed(self):
        # No code, no comma: there is no "institution part" to look up.
        cur = Cursor({"FROM institution_map": lambda p: [(TDYU,)]})
        self.assertIsNone(ul.legacy_target(cur, "Тошкент юридик"))
        self.assertEqual(cur.sql, [])

    def test_no_like_and_no_fuzzy_matching(self):
        cur = Cursor({"FROM dissertations": lambda p: [], "FROM institution_map": lambda p: []})
        ul.legacy_target(cur, COUNCIL_LINE)
        for sql, _ in cur.sql:
            self.assertNotIn("LIKE", sql.upper())


class HasPageInDbTests(unittest.TestCase):
    def test_map_then_universities(self):
        self.assertTrue(ul.has_page_in_db(Cursor({"FROM institution_map": lambda p: [(1,)]}), TDYU))
        self.assertTrue(ul.has_page_in_db(Cursor({"FROM universities": lambda p: [(1,)]}), TDYU))
        self.assertFalse(ul.has_page_in_db(Cursor(), COUNCIL_LINE))

    def test_undecided_on_error_and_transaction_is_restored(self):
        cur = Cursor(fail="FROM institution_map")
        self.assertIsNone(ul.has_page_in_db(cur, TDYU))
        self.assertIn("ROLLBACK TO SAVEPOINT _uni_has_page", cur.sql[-1][0])


class FilterAndRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as app_module
        cls.app_module = app_module
        cls.app = app_module.app

    def test_filter_links_only_real_pages(self):
        with mock.patch.object(ul, "known_names", return_value=NAMES):
            linked = str(self.app_module.uni_link(TDYU))
            plain = str(self.app_module.uni_link(COUNCIL_LINE))
        self.assertIn('<a href="/university/', linked)
        self.assertNotIn("<a ", plain)
        self.assertIn("DSc.07/2025.27.12.Yu.01.03", plain)

    def test_plain_text_is_escaped(self):
        with mock.patch.object(ul, "known_names", return_value=NAMES):
            out = str(self.app_module.uni_link('<script>x</script>'))
        self.assertNotIn("<script>", out)
        self.assertIn("&lt;script&gt;", out)

    def test_templates_use_the_filter(self):
        for rel, count in (("dissertation.html", 2), ("specialization.html", 1),
                           ("supervisor.html", 1), ("author.html", 1), ("olim_profile.html", 3)):
            text = (ROOT / "templates" / rel).read_text(encoding="utf-8")
            self.assertEqual(text.count("|uni_link"), count, rel)
            self.assertNotIn('href="/university/{{ row.Muassasa', text, rel)
            self.assertNotIn('href="/university/{{ d.Muassasa', text, rel)

    def _get(self, path, has_page, target=None):
        # An empty database: every lookup (incl. the blocked-visitor check
        # that runs before each request) finds nothing.
        cur = mock.MagicMock()
        cur.fetchone.return_value = None
        cur.fetchall.return_value = []
        cur.description = []
        cur.__enter__.return_value = cur
        conn = mock.MagicMock()
        conn.cursor.return_value = cur
        with mock.patch("data.get_connection", return_value=conn), \
                mock.patch.object(self.app_module, "_resolve_institution_redirect", return_value=None), \
                mock.patch.object(ul, "has_page_in_db", return_value=has_page), \
                mock.patch.object(ul, "legacy_target", return_value=target), \
                mock.patch.object(ul, "known_names", return_value=NAMES):
            return self.app.test_client().get(path)

    def test_unknown_url_is_gone_and_noindex(self):
        response = self._get("/university/" + COUNCIL_LINE, has_page=False)
        self.assertEqual(response.status_code, 410)
        self.assertEqual(response.headers["X-Robots-Tag"], "noindex")
        body = response.get_data(as_text=True)
        self.assertIn('<meta name="robots" content="noindex, follow">', body)
        self.assertIn('href="/universities"', body)

    def test_exact_council_or_institution_is_a_301(self):
        response = self._get("/university/" + COUNCIL_LINE, has_page=False,
                             target="/councils/DSc.07/2025.27.12.Yu.01.03")
        self.assertEqual(response.status_code, 301)
        self.assertTrue(response.headers["Location"].endswith("/councils/DSc.07/2025.27.12.Yu.01.03"))

    def test_real_page_and_undecided_keep_the_old_path(self):
        for state in (True, None):
            response = self._get("/university/" + TDYU, has_page=state)
            # Empty database -> the profile's own "nothing found" 404, as before.
            self.assertEqual(response.status_code, 404, state)


if __name__ == "__main__":
    unittest.main()
