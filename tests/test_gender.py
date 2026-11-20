"""utils/gender.py — one rule set for /stats (Python) and the search filter (SQL).

tests/fixtures/gender_sample_200.csv is the 2026-11 audit sample: 100 Cyrillic
and 100 Latin names drawn from prod (seed 42), with the gender checked by hand.

Run:
    python3 -m unittest tests.test_gender -v
"""
import csv
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("APP_ENV", "testing")

from utils import gender  # noqa: E402
from utils.gender import detect_gender, gender_sql  # noqa: E402

with open(ROOT / "tests" / "fixtures" / "gender_sample_200.csv", encoding="utf-8-sig", newline="") as fh:
    SAMPLE = list(csv.DictReader(fh))


class DetectGenderTests(unittest.TestCase):
    def test_cyrillic(self):
        self.assertEqual(detect_gender("Тилавова Умида Қаҳрамоновна"), "female")
        self.assertEqual(detect_gender("Ахмедов Низомиддин Илхомович"), "male")
        self.assertEqual(detect_gender("Абдуллаев Ойбек Алишер ўғли"), "male")
        self.assertEqual(detect_gender("Жулматова Саодат Журъатжон қизи"), "female")
        self.assertEqual(detect_gender("Куртиева Шадие"), "female")
        self.assertEqual(detect_gender("Атажанов Адилжан"), "male")

    def test_latin_patronymics_and_surnames(self):
        self.assertEqual(detect_gender("Kupaysinov Ismoyiljon Ahmadjonovich"), "male")
        self.assertEqual(detect_gender("Xodjibayeva Iroda Valiyevna"), "female")
        self.assertEqual(detect_gender("Fattoxov Xolmuxammad Xayrulloyevich"), "male")
        self.assertEqual(detect_gender("Aliyeva Gavharoy Abdumutalipovna"), "female")
        self.assertEqual(detect_gender("Abdujabborova To‘lqinoy"), "female")       # surname only
        self.assertEqual(detect_gender("Karimov Anvar"), "male")
        self.assertEqual(detect_gender("Sanetullaev Aybek Esbosinovich"), "male")

    def test_every_apostrophe_variant_of_ogli(self):
        for a in "'’‘ʻʼ`´":
            name = "Mo%sminov Dilshodjon Yaxshiboy o%sg%sli" % (a, a, a)
            self.assertEqual(detect_gender(name), "male", name)
        self.assertEqual(detect_gender("Dilliyev Xurshid Xushvaqt ogli"), "male")
        self.assertEqual(detect_gender("Ashurova Mohigul Sodiq qizi"), "female")
        self.assertEqual(detect_gender("Turdikulova E’zozxon Erkinjon qizi"), "female")

    def test_patronymic_decides_over_surname(self):
        # A woman keeps "…ова"; the father's name carries "ўғли" only for men.
        self.assertEqual(detect_gender("Каримова Нигора Анвар қизи"), "female")
        self.assertEqual(detect_gender("Karimov Anvar Baxtiyor o‘g‘li"), "male")
        self.assertEqual(detect_gender("Каримова Анвар Бахтиёрович"), "male")

    def test_one_word_turkic_patronymic(self):
        self.assertEqual(detect_gender("Kaybar Malik Sungatuli"), "male")
        self.assertEqual(detect_gender("Тергемес Қажибек Тилеуғалиули"), "male")

    def test_first_name_list(self):
        self.assertEqual(detect_gender("Юлдуз Турсун"), "female")
        self.assertEqual(detect_gender("Yulduz Tursun"), "female")

    def test_unknown(self):
        for name in ("", None, "   ", "Жо Мин Ёунг", "Абдул Жалил Маҳама", "Билир Байрам"):
            self.assertEqual(detect_gender(name), "unknown", name)

    def test_short_words_are_not_surnames(self):
        self.assertEqual(detect_gender("Лев"), "unknown")       # "ев" needs a stem
        self.assertEqual(detect_gender("Ли Ев"), "unknown")


class AuditSampleTests(unittest.TestCase):
    """The 200 hand-checked names (A7)."""

    def _rows(self, script):
        return [r for r in SAMPLE if r["yozuv"] == script]

    def test_sample_shape(self):
        self.assertEqual((len(self._rows("kirill")), len(self._rows("lotin"))), (100, 100))

    def test_nothing_is_detected_wrongly(self):
        wrong = [(r["olim"], r["jins"], detect_gender(r["olim"])) for r in SAMPLE
                 if detect_gender(r["olim"]) not in ("unknown", r["jins"])]
        self.assertEqual(wrong, [])

    def test_latin_unknown_share_is_below_5_percent(self):
        unknown = [r["olim"] for r in self._rows("lotin") if detect_gender(r["olim"]) == "unknown"]
        self.assertLess(len(unknown), 5, unknown)

    def test_cyrillic_is_fully_detected(self):
        unknown = [r["olim"] for r in self._rows("kirill") if detect_gender(r["olim"]) == "unknown"]
        self.assertEqual(unknown, [])


class GenderSqlTests(unittest.TestCase):
    """The SQL filter is built from the same patterns and the same formula."""

    @staticmethod
    def _evaluate(clause, params, name):
        """Evaluate the generated clause in Python: every "(<text> ~ %s)" is
        one (apostrophe class, pattern) pair applied to the normalised name."""
        text = gender.normalize(name)
        pairs = list(zip(params[0::2], params[1::2]))
        results = iter("True" if re.search(pattern, text) else "False" for _, pattern in pairs)
        expr = re.sub(r"\(TRIM\(regexp_replace\(.*?\) ~ %s\)", lambda m: next(results), clause)
        expr = expr.replace(" OR ", " or ").replace(" AND ", " and ").replace("NOT ", "not ")
        return eval(expr, {"__builtins__": {}})   # only True/False/and/or/not remain

    def test_other_values_add_no_filter(self):
        for g in ("", None, "x", "unknown"):
            self.assertEqual(gender_sql(g), ("", []))

    def test_params_match_placeholders(self):
        for g in ("female", "male"):
            clause, params = gender_sql(g)
            self.assertEqual(clause.count("%s"), len(params))
            self.assertEqual(set(params[0::2]), {"[" + gender.APOSTROPHES + "]"})
            self.assertTrue(set(params[1::2]) <= set(gender._PATTERNS.values()))
            self.assertIn("LOWER(COALESCE(olim, ''))", clause)

    def test_sql_agrees_with_python_on_the_sample(self):
        extra = ["Каримова Анвар Бахтиёрович", "Karimov Anvar Baxtiyor o‘g‘li", "Юлдуз Турсун",
                 "Лев", "", "Жо Мин Ёунг", "Каримова Нигора Анвар қизи"]
        for name in [r["olim"] for r in SAMPLE] + extra:
            expected = detect_gender(name)
            for g in ("female", "male"):
                clause, params = gender_sql(g)
                self.assertEqual(self._evaluate(clause, params, name), expected == g, (name, g))

    def test_patterns_use_only_the_shared_regex_subset(self):
        # Constructs Python `re` and PostgreSQL ARE read differently are not used.
        for pattern in gender._PATTERNS.values():
            for token in ("\\b", "\\w", "\\d", "\\s", "(?", "\\y", "[[:"):
                self.assertNotIn(token, pattern)

    def test_callers_use_the_module(self):
        app_src = (ROOT / "app.py").read_text(encoding="utf-8")
        data_src = (ROOT / "data.py").read_text(encoding="utf-8")
        self.assertIn("from utils.gender import detect_gender", app_src)
        self.assertNotIn("def detect_gender", app_src)
        self.assertIn("gender_sql(gender, 'olim')", data_src)
        self.assertNotIn("_FEMALE_LIKE", data_src)
        self.assertNotIn("_MALE_LIKE", data_src)


if __name__ == "__main__":
    unittest.main()
