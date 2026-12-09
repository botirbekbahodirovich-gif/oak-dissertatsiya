"""/stats year chart labels and the home page tiles (audit 2026-12-09, plan B 1-3, 5, 6)."""
import datetime
import os
import unittest
from unittest import mock

os.environ.setdefault('APP_ENV', 'testing')
os.environ.setdefault('SESSION_SECRET', 'stats-pitch-test-secret')

import app as app_module  # noqa: E402
import data  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ROWS = [
    ("Каримов Акбар Илҳомович", "PhD", "10.05.2016"),     # male
    ("Салиева Зилола Исмаиловна", "DSc", "11.06.2025"),    # female
    ("Жианг Руи", "PhD", "12.07.2025"),                    # no rule decides -> unknown
    ("", "PhD", "13.08.2025"),                             # no author -> unknown, not a name
    ("Alimova Nodira Karimovna", "PhD", "01.12.2026"),     # female
]


class _Cursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.conn.sql.append(sql)

    def fetchall(self):
        return list(ROWS)

    def fetchone(self):
        return (self.conn.single.pop(0),)


class _Conn:
    def __init__(self, single):
        self.sql = []
        self.single = list(single)
        self.closed = False

    def cursor(self):
        return _Cursor(self)

    def rollback(self):
        pass

    def close(self):
        self.closed = True


def _compute(single):
    conn = _Conn(single)
    with mock.patch.object(data, 'get_connection', return_value=conn), \
            mock.patch.object(app_module.cache, 'get', return_value=None), \
            mock.patch.object(app_module.cache, 'set') as cache_set:
        result = app_module.compute_gender_stats()
    return result, conn, cache_set


class GenderYearStatsTests(unittest.TestCase):
    def test_unknown_names_are_counted_per_year_not_dropped(self):
        result, _, _ = _compute([datetime.date(2026, 12, 1),
                                 datetime.datetime(2026, 12, 2, 6, 0)])
        year = result['gender_by_year']
        self.assertEqual(year['2016'], {'male': 1, 'female': 0, 'unknown': 0})
        self.assertEqual(year['2025'], {'male': 0, 'female': 1, 'unknown': 2})
        self.assertEqual(sum(sum(v.values()) for v in year.values()), len(ROWS))

    def test_rows_without_author_are_not_counted_as_researchers(self):
        result, _, _ = _compute([None, None])
        self.assertEqual(result['gender_stats'], {'male': 1, 'female': 2, 'unknown': 1})
        self.assertEqual(result['gender_by_degree']['phd_male'], 1)

    def test_dates_for_the_notes_and_new_cache_key(self):
        result, conn, cache_set = _compute([datetime.date(2026, 12, 1),
                                            datetime.datetime(2026, 12, 2, 6, 0)])
        self.assertEqual(result['last_date'], '01.12.2026')
        self.assertEqual(result['updated_at'], '02.12.2026')
        self.assertIn('sana_ishonchsiz', conn.sql[1])
        self.assertTrue(conn.closed)
        self.assertEqual(cache_set.call_args[0][0], 'gender_stats_v2')


class StatsPageTests(unittest.TestCase):
    def _page(self, last_date):
        stats = {
            'gender_stats': {'male': 5, 'female': 4, 'unknown': 1},
            'gender_by_degree': {'phd_male': 3, 'phd_female': 3, 'dsc_male': 2, 'dsc_female': 1},
            'gender_by_year': {'2016': {'male': 2, 'female': 1, 'unknown': 0},
                               '2025': {'male': 2, 'female': 2, 'unknown': 1},
                               '2026': {'male': 1, 'female': 1, 'unknown': 0}},
            'last_date': last_date, 'updated_at': '02.12.2026',
        }
        with mock.patch.object(app_module, 'compute_gender_stats', return_value=stats):
            resp = app_module.app.test_client().get('/stats')
        self.assertEqual(resp.status_code, 200)
        return resp.get_data(as_text=True)

    def test_title_source_and_estimate_notes(self):
        page = self._page('01.12.2026')
        self.assertIn("Yillar bo'yicha himoya e'lonlari", page)
        self.assertIn("Manba: oak.uz dagi himoya e'lonlari", page)
        self.assertIn('Yangilangan: 02.12.2026', page)
        self.assertIn("ism-sharif bo'yicha taxminiy", page)
        self.assertIn("'Aniqlanmagan', 'unknown'", page)

    def test_last_year_is_marked_preliminary(self):
        page = self._page('01.12.2026')
        self.assertIn("2026* — dastlabki ma'lumot", page)
        self.assertIn('oxirgi e\'lon 01.12.2026', page)
        self.assertIn('"prelim": "2026"', page)

    def test_finished_year_is_not_marked(self):
        page = self._page('30.12.2025')
        self.assertNotIn("dastlabki ma'lumot:", page)
        self.assertIn('"prelim": ""', page)

    def test_transition_years_are_marked(self):
        page = self._page('01.12.2026')
        self.assertIn("2015–2018 — o'tish davri", page)
        self.assertIn("2016 (o'tish davri)", page)
        self.assertIn('"transition": ["2015", "2016", "2017", "2018"]', page)

    def test_table_alternative_has_totals(self):
        page = self._page('01.12.2026')
        self.assertIn("Jadval ko'rinishida", page)
        self.assertRegex(page, r"<th scope=\"row\">2025</th>\s*<td>2</td><td>2</td><td>1</td>\s*<td>5</td>")


class HomeTilesTests(unittest.TestCase):
    def test_zero_tiles_are_left_out(self):
        with open(os.path.join(ROOT, 'templates', 'home.html'), encoding='utf-8') as fh:
            src = fh.read()
        self.assertIn("if hstats.get(key, 0) %}", src)


if __name__ == '__main__':
    unittest.main()
