"""dissertations.sana is the date OAK published the announcement, not the
defence day — the UI says "E'lon sanasi". /reyting names its source and the
day the data was last imported.

Run:
    python3 -m unittest tests.test_announcement_date_labels -v
"""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SESSION_SECRET", "label-test-secret")


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


class AnnouncementDateLabelTests(unittest.TestCase):
    # Files whose "sana" is dissertations.sana. Roadmap / doctorant pages keep
    # "Himoya sanasi": there it is the planned defence date of a plan.
    FILES = ["data_quality/validators.py", "data_quality/duplicate_review.py",
             "scripts/rescrape_broken_records.py", "templates/dashboard.html",
             "templates/dissertation.html", "templates/home.html"]

    def test_no_file_calls_the_announcement_date_a_defence_date(self):
        for rel in self.FILES:
            text = read(rel)
            for old in ("Himoya sanasi", "himoya sanasi bir xil", "himoya sanalari"):
                self.assertNotIn(old, text, rel)

    def test_new_label_is_used(self):
        self.assertIn("E'lon sanasi: {{ row.Sana }}", read("templates/dissertation.html"))
        dashboard = read("templates/dashboard.html")
        self.assertEqual(dashboard.count("E'lon sanasi"), 3)        # header, detail, column list
        self.assertIn('("sana", "E’lon sanasi")', read("data_quality/duplicate_review.py"))
        self.assertEqual(read("data_quality/validators.py").count("E’lon sanasi"), 3)

    def test_planned_defence_date_labels_are_untouched(self):
        self.assertIn("Mo'ljallangan himoya sanasi", read("templates/roadmap/wizard.html"))
        self.assertIn("Himoya sanasi", read("templates/univer/doktorantlar.html"))

    def test_unreliable_date_note(self):
        page = read("templates/dissertation.html")
        self.assertIn("{% if sana_ishonchsiz %}", page)
        self.assertIn("sana taxminiy", page)
        self.assertIn("sana_ishonchsiz=is_announcement_date_unreliable(id)", read("data.py"))

    def test_flag_lookup_survives_a_database_without_the_column(self):
        import data
        with mock.patch.object(data, "_query_scalar", side_effect=RuntimeError("no column")):
            self.assertFalse(data.is_announcement_date_unreliable(5))
        with mock.patch.object(data, "_query_scalar", return_value=True):
            self.assertTrue(data.is_announcement_date_unreliable(5))
        with mock.patch.object(data, "_query_scalar", return_value=None):
            self.assertFalse(data.is_announcement_date_unreliable(5))


class RankingSourceTests(unittest.TestCase):
    def setUp(self):
        from blueprints import ranking
        self.ranking = ranking
        patcher = mock.patch.object(ranking.cache, "get", return_value=None)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = mock.patch.object(ranking.cache, "set")
        patcher.start()
        self.addCleanup(patcher.stop)

    def _rows(self, snapshots, batches):
        def fake(sql, params=None):
            return [(snapshots,)] if "h_index_snapshots" in sql else [(batches,)]
        return mock.patch.object(self.ranking, "_safe_rows", side_effect=fake)

    def test_latest_of_the_two_import_paths(self):
        with self._rows("2026-10-01 09:00:00", "2026-11-03 12:30:00+05"):
            self.assertEqual(self.ranking._last_import_date(), "2026-11-03")
        with self._rows("2026-11-15 09:00:00", "2026-11-03 12:30:00+05"):
            self.assertEqual(self.ranking._last_import_date(), "2026-11-15")

    def test_one_or_no_import(self):
        with self._rows(None, "2026-11-03 12:30:00+05"):
            self.assertEqual(self.ranking._last_import_date(), "2026-11-03")
        with self._rows(None, None):
            self.assertIsNone(self.ranking._last_import_date())
        with mock.patch.object(self.ranking, "_safe_rows", return_value=[]):
            self.assertIsNone(self.ranking._last_import_date())

    def test_only_completed_batches_of_this_source_count(self):
        seen = []
        with mock.patch.object(self.ranking, "_safe_rows",
                               side_effect=lambda sql, params=None: seen.append((sql, params)) or []):
            self.ranking._last_import_date()
        batch_sql, params = next(s for s in seen if "research_import_batches" in s[0])
        self.assertIn("status = 'completed'", batch_sql)
        self.assertEqual(params, (self.ranking.SOURCE_NAME,))

    def test_page_shows_source_and_import_date(self):
        page = read("templates/ranking.html")
        self.assertIn('Ma\'lumot manbasi: <a href="https://uz.h-index.com"', page)
        self.assertIn("oxirgi import: <b>{{ last_import_date }}</b>", page)
        self.assertIn("last_import_date=_last_import_date()", read("blueprints/ranking.py"))


if __name__ == "__main__":
    unittest.main()
