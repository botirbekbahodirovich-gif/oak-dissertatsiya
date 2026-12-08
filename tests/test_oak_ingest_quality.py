"""OAK ingest quality (2026-11 audit, sprint 1): degree source, specialty
name, person/registration keys, repeat linking, review queue, sections.

Offline: tests/fixtures/oak_api/ holds real /api/elonlar/<id> answers.

Run:
    python3 -m unittest tests.test_oak_ingest_quality -v
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SESSION_SECRET", "oak-ingest-test-secret")
os.environ["DATABASE_URL"] = ""
os.environ["POSTGRES_URL"] = ""

import scraper  # noqa: E402
from tests.test_oak_notify_single_path import FakeConn, _fake_modules  # noqa: E402
from utils.person_key import person_key  # noqa: E402
from utils.reg_number import parse_reg_number, reg_degree, reg_key  # noqa: E402

FX = ROOT / "tests" / "fixtures" / "oak_api"


def fx(name):
    return json.loads((FX / name).read_text(encoding="utf-8"))


def record(api_item):
    it = scraper.api_list_item(api_item)
    return scraper._build_record(it, scraper.parse_announcement(it["raw_text"]))


def item(title, fields):
    return {"id": "1000500", "date": "20.11.2026", "title": title,
            "fields": [{"label": k, "value": v} for k, v in fields.items()]}


TITLE_PHD = "Каримов Анвар Бахтиёровичнинг фалсафа доктори (PhD) диссертацияси ҳимояси ҳақида эълон"
TITLE_DSC = "Каримов Анвар Бахтиёровичнинг фан доктори (DSc) диссертацияси ҳимояси ҳақида эълон"
NUMBER = "Диссертация мавзуси рўйхатга олинган рақам"
COUNCIL = "ИК фаолият кўрсатаётган муассаса номи, ИК рақами"
OPPONENTS = "Расмий оппонентлар"
TOPIC = "Диссертация мавзуси, ихтисослик шифри"


class PersonKeyTests(unittest.TestCase):
    def test_cyrillic_and_latin_spellings_share_a_key(self):
        pairs = [
            ("Мехмоналиев Улуғбек Эркинжон ўғли", "Mexmonaliyev Ulug‘bek Erkinjon o‘g‘li"),
            ("Узакова Умида Рузиевна", "Uzakova Umida Ruziyevna"),
            ("Турдикулова Эъзозхон Эркинжон қизи", "Turdikulova E’zozxon Erkinjon qizi"),
            ("Абдураҳмонович", "Abduraxmonovich"),
        ]
        for cyr, lat in pairs:
            self.assertEqual(person_key(cyr), person_key(lat), cyr)

    def test_every_apostrophe_variant_is_the_same(self):
        keys = {person_key("Gaffarov Sho" + a + "kir") for a in "'’‘ʻʼ`"}
        self.assertEqual(len(keys), 1)
        self.assertEqual(person_key("O‘g‘li"), person_key("Ogli"))

    def test_yo_and_e_spellings_share_a_key(self):
        self.assertEqual(person_key("Мирзахаликов Бобир Бахтиёрович"),
                         person_key("Мирзахаликов Бобир Бахтиерович"))
        self.assertEqual(person_key("Ризаев Элёр"), person_key("Ризаев Элер"))

    def test_spacing_case_and_mixed_script_letters(self):
        self.assertEqual(person_key("  Тажибоев   Ботир  "), person_key("тажибоев ботир"))
        # Latin "A" typed as the first letter of a Cyrillic surname.
        self.assertEqual(person_key("Aбдуллаев Рустам"), person_key("Абдуллаев Рустам"))

    def test_lookalike_letters_of_the_other_script(self):
        from utils.homoglyph import fix_word, is_mixed
        # а/a о/o е/e с/c р/p х/x у/y к/k м/m т/т — both cases.
        self.assertEqual(person_key("Бухoрoв Абдураззoқ Қoбилoвич"),
                         person_key("Бухоров Абдураззоқ Қобилович"))
        self.assertEqual(person_key("Oстoнoкулoв Aзaмaт"), person_key("Остонокулов Азамат"))
        self.assertEqual(fix_word("Kаримoв"), "Каримов")
        self.assertEqual(fix_word("Kаrimov"), "Karimov")          # one Cyrillic а in a Latin word
        self.assertTrue(is_mixed("Aбдуллаев"))
        self.assertFalse(is_mixed("Абдуллаев"))
        self.assertFalse(is_mixed("Abdullayev"))

    def test_n_and_h_are_not_lookalikes(self):
        from utils.homoglyph import fix_word
        # Cyrillic н is not Latin h (nor в/b, и/u): those letters are kept.
        self.assertEqual(fix_word("Каримовh"), "Каримовh")
        self.assertEqual(fix_word("Hасанов"), "Hасанов")
        self.assertNotEqual(person_key("Hасанов Али"), person_key("Насанов Али"))

    def test_sh_and_ch_keep_their_h(self):
        self.assertEqual(person_key("Шавкат Чориев"), "shavkat choriev")
        self.assertEqual(person_key("Раҳмонов"), person_key("Рахмонов"))
        self.assertEqual(person_key("Rahmonov"), person_key("Raxmonov"))
        self.assertEqual(person_key("Шаҳло"), person_key("Shaxlo"))

    def test_different_people_keep_different_keys(self):
        self.assertNotEqual(person_key("Каримов Анвар"), person_key("Каримова Анвар"))
        self.assertNotEqual(person_key("Каримов Анвар"), person_key("Анвар Каримов"))
        self.assertNotEqual(person_key("Сабирова Гулноза Садиковна"),
                            person_key("Сабирова Гулноза Хидирбаевна"))

    def test_empty(self):
        self.assertEqual(person_key(""), "")
        self.assertEqual(person_key(None), "")
        self.assertEqual(person_key(" . "), "")


class RegNumberTests(unittest.TestCase):
    def test_plain_number(self):
        self.assertEqual(parse_reg_number("B2025.2.PhD/Ped10153"),
                         {"year": 2025, "period": 2, "degree": "PhD", "field": "Ped", "seq": 10153})

    def test_source_spellings_give_one_key(self):
        same = ["B2025.2.PhD/Ped10153", "В2025.2.PhD/Ped10153",      # Cyrillic В
                "№ B2025.2.PhD/Ped10153.", "и: B2025.2.PhD/Ped 10153",
                "В 2025.2.PhD/Ped.10153", "B2025.2.PhD./Ped10153",
                "Б2025.2.ПҳД/Пед10153"]
        self.assertEqual({reg_key(s) for s in same}, {"PhD/Ped10153"})

    def test_year_and_period_are_not_part_of_the_key(self):
        self.assertEqual(reg_key("B2021.3.PhD/Gr45"), reg_key("B2018.1.PhD/Gr45"))

    def test_degree_and_field_are_part_of_the_key(self):
        self.assertNotEqual(reg_key("B2024.2.PhD/Ped898"), reg_key("B2024.2.DSc/Ped898"))
        self.assertNotEqual(reg_key("B2024.2.PhD/Ped898"), reg_key("B2024.2.PhD/Tib898"))
        self.assertEqual(reg_key("B2025.2.DSc/Т928"), "DSc/T928")      # Cyrillic Т

    def test_degree_from_number(self):
        self.assertEqual(reg_degree("B2024.3.DSc/Tib1121."), "DSc")
        self.assertEqual(reg_degree("Б2022.2.ПҳД/Ю760"), "PhD")

    def test_not_a_registration_number(self):
        for bad in ("", None, "В2024", "Илмий", "DSc.03/30.12.2019.Ped.34.01"):
            self.assertIsNone(parse_reg_number(bad), bad)
            self.assertEqual(reg_key(bad), "")


class DegreeTests(unittest.TestCase):
    """Degree comes only from the title and the registration number."""

    def test_council_code_never_decides(self):
        # The audit's main bug: a PhD announcement whose text holds "DSc.03/…"
        # and "(DSc)" opponents was stored as DSc.
        rec = record(item(TITLE_PHD, {
            NUMBER: "B2025.1.PhD/Ped8994",
            COUNCIL: "Тошкент давлат университети, DSc.03/30.12.2019.Ped.34.01",
            OPPONENTS: "Алиев Вали Ганиевич, педагогика фанлари доктори (DSc), профессор",
        }))
        self.assertEqual(rec["Daraja"], "PhD")
        self.assertIsNone(rec["Daraja sabab"])

    def test_no_title_degree_and_no_number_is_empty_and_queued(self):
        rec = record(item("Каримов Анвар Бахтиёрович диссертацияси ҳимояси ҳақида эълон", {
            COUNCIL: "Тошкент давлат университети, DSc.03/30.12.2019.Ped.34.01",
            OPPONENTS: "Алиев Вали Ганиевич, фан доктори (DSc)",
        }))
        self.assertEqual(rec["Daraja"], "")
        self.assertEqual(rec["Daraja sabab"], "daraja_yoq")

    def test_api_degree_field_is_ignored(self):
        raw = item("Каримов Анвар Бахтиёрович диссертацияси", {})
        raw["degree"] = "DSc"
        self.assertEqual(record(raw)["Daraja"], "")

    def test_title_only_and_number_only(self):
        self.assertEqual(scraper.resolve_degree(TITLE_DSC, ""), ("DSc", None))
        self.assertEqual(scraper.resolve_degree("Эълон", "B2024.3.DSc/Tib1121"), ("DSc", None))
        self.assertEqual(scraper.resolve_degree(TITLE_PHD, "B2025.1.PhD/Yu1760"), ("PhD", None))

    def test_conflict_keeps_the_title_and_is_queued(self):
        self.assertEqual(scraper.resolve_degree(TITLE_DSC, "B2025.1.PhD/Ped8994"),
                         ("DSc", "daraja_zid"))
        rec = record(item(TITLE_DSC, {NUMBER: "B2025.1.PhD/Ped8994"}))
        self.assertEqual((rec["Daraja"], rec["Daraja sabab"]), ("DSc", "daraja_zid"))
        self.assertEqual((rec["Daraja sarlavhada"], rec["Daraja raqamda"]), ("DSc", "PhD"))

    def test_title_spellings(self):
        t = scraper.degree_from_title
        self.assertEqual(t("Форманова Шоиранинг педагогика фанлари доктори (DSc) диссертацияси"), "DSc")
        self.assertEqual(t("Байкунусова Гулмиранинг фан доктори (DSс) диссертацияси"), "DSc")  # Cyrillic с
        self.assertEqual(t("Исаев Жаҳонгирнинг иқтисодиёт фанлари бўйича фалсафа доктори (PhD)"), "PhD")
        self.assertEqual(t("Aliyev Valining falsafa doktori (PhD) dissertatsiyasi"), "PhD")
        self.assertEqual(t("Aliyev Valining fan doktori (DSc) dissertatsiyasi"), "DSc")

    def test_parse_announcement_degree_is_the_number_degree(self):
        text = (NUMBER + ": B2025.1.PhD/Ped8994\n" + COUNCIL
                + ": Университет, DSc.03/30.12.2019.Ped.34.01\n"
                + OPPONENTS + ": Алиев Вали Ганиевич, фан доктори (DSc)")
        self.assertEqual(scraper.parse_announcement(text)["daraja"], "PhD")
        self.assertEqual(scraper.parse_announcement(OPPONENTS + ": фан доктори (DSc)")["daraja"], "")

    def test_real_announcements(self):
        self.assertEqual(record(fx("elon_30574.json"))["Daraja"], "PhD")
        self.assertEqual(record(fx("elon_1000000.json"))["Daraja"], "DSc")


class SpecialtyNameTests(unittest.TestCase):
    def test_name_after_code(self):
        rec = record(fx("elon_30574.json"))
        self.assertEqual(rec["Ixtisoslik shifrlari"], "12.00.03")
        self.assertEqual(rec["Ixtisoslik nomi"],
                         "Фуқаролик ҳуқуқи. Тадбиркорлик ҳуқуқи. Оила ҳуқуқи. "
                         "Халқаро хусусий ҳуқуқ (юридик фанлар)")

    def test_several_codes_follow_the_code_order(self):
        names = scraper.specialty_names(
            "«Mavzu matni yigirma belgidan uzun», 13.00.05 – Ижтимоий педагогика "
            "(педагогика фанлари); 08.00.13 – Менежмент (иқтисодиёт фанлари).")
        self.assertEqual(names, "Менежмент (иқтисодиёт фанлари); "
                                "Ижтимоий педагогика (педагогика фанлари)")

    def test_code_without_a_name(self):
        self.assertEqual(scraper.specialty_names("«Мавзу», 14.00.05 – "), "")
        self.assertEqual(scraper.specialty_names("«Мавзу», 14.00.05"), "")
        self.assertEqual(scraper.specialty_names(""), "")

    def test_one_named_one_unnamed(self):
        self.assertEqual(scraper.specialty_names("«Мавзу», 08.00.07, 08.00.08 – Бухгалтерия ҳисоби."),
                         "Бухгалтерия ҳисоби")

    def test_quoted_name_after_a_dash(self):
        self.assertEqual(
            scraper.specialty_names("“Мавзу матни”, 01.01.02 – “Дифференциал тенгламалар ва "
                                    "математик физика” (физика-математика фанлари)"),
            "Дифференциал тенгламалар ва математик физика (физика-математика фанлари)")
        # No dash: the quoted text after the code is the topic, not a name.
        self.assertEqual(scraper.specialty_names("13.00.01 «Узоқ мавзу матни шу ерда»"), "")

    def test_entities_and_trailing_words(self):
        self.assertEqual(scraper.specialty_names("«М», 07.00.01 – Ўзбекистон тарихи ихтисослиги бўйича"),
                         "Ўзбекистон тарихи")
        self.assertEqual(scraper.specialty_names("«М», 07.00.08 – &not; Фан тарихи"), "Фан тарихи")

    def test_old_doctoral_title_is_dsc(self):
        self.assertEqual(scraper.resolve_degree(
            "Каримов Анвар Бахтиёровичнинг докторлик диссертацияси ҳимояси ҳақида эълон",
            "28.04.2016/В2016.2.Т659"), ("DSc", None))

    def test_latin(self):
        self.assertEqual(scraper.specialty_names("“Mavzu”, 13.00.02 – Ta’lim va tarbiya nazariyasi."),
                         "Ta’lim va tarbiya nazariyasi")

    def test_value_is_inserted(self):
        rec = record(fx("elon_30574.json"))
        values = scraper._item_values(rec)
        self.assertEqual(len(values), scraper._INSERT_SQL.count("%s"))
        self.assertIn(rec["Ixtisoslik nomi"], values)
        self.assertIn("first_seen_at", scraper._INSERT_SQL)
        self.assertIn("NOW()", scraper._INSERT_SQL)


class SectionTests(unittest.TestCase):
    def test_cyrillic_announcement(self):
        s = scraper.extract_sections(fx("elon_30574.json"))
        self.assertTrue(s["maqsad"])
        self.assertTrue(s["ilmiy_yangilik"])
        self.assertTrue(s["joriy_qilinish"])
        self.assertEqual(s["boshqa"], {})
        self.assertEqual(s["ilmiy_yangilik"].count("\n") + 1, 4)      # 4 paragraphs

    def test_latin_announcement_skips_the_general_section(self):
        detail = fx("elon_1000001.json")
        s = scraper.extract_sections(detail)
        self.assertTrue(s["maqsad"] and s["ilmiy_yangilik"] and s["joriy_qilinish"])
        general = next(x for x in detail["sections"] if x["title"].startswith("Umumiy"))
        self.assertNotIn(general["paragraphs"][0][:40], json.dumps(s, ensure_ascii=False))

    def test_text_glued_to_the_heading(self):
        # 1000000: "Тадқиқотнинг мақсади орофарингеал ва …" is the whole title.
        detail = fx("elon_1000000.json")
        s = scraper.extract_sections(detail)
        self.assertTrue(s["maqsad"])
        self.assertFalse(s["maqsad"].lower().startswith("тадқиқотнинг мақсади"))
        self.assertIn("микробиота", s["maqsad"])

    def test_unknown_sections_are_kept(self):
        s = scraper.extract_sections(fx("elon_134.json"))
        self.assertTrue(s["maqsad"])
        self.assertTrue(any("Нашр" in k for k in s["boshqa"]))

    def test_empty(self):
        empty = {"maqsad": "", "ilmiy_yangilik": "", "joriy_qilinish": "", "boshqa": {}}
        self.assertEqual(scraper.extract_sections(None), empty)
        self.assertEqual(scraper.extract_sections({"sections": []}), empty)

    def test_save_writes_one_row(self):
        conn = FakeConn()
        with mock.patch.object(scraper, "fetch_item_detail", lambda i: fx("elon_30574.json")):
            self.assertTrue(scraper.save_sections(conn, 77, 30574, "https://oak.uz/x"))
        sql = [s for s in conn.sql() if "dissertation_sections" in s]
        self.assertEqual(len(sql), 1)
        self.assertIn(("commit",), conn.log)

    def test_failed_fetch_writes_nothing_and_does_not_raise(self):
        conn = FakeConn()
        with mock.patch.object(scraper, "fetch_item_detail", lambda i: None):
            self.assertFalse(scraper.save_sections(conn, 77, 30574))
        self.assertEqual(conn.sql(), [])

        def boom(i):
            raise RuntimeError("tarmoq")
        with mock.patch.object(scraper, "fetch_item_detail", boom), \
                self.assertLogs("scraper", level="ERROR"):
            self.assertFalse(scraper.save_sections(conn, 77, 30574))


class RepeatLinkingTests(unittest.TestCase):
    """Same person + same registration number: kept, linked, queued."""

    def _save(self, rec, earlier):
        """earlier: (id, sana[, oak_id]) of the row find_related returns, or None.
        oak_id defaults to an old-site id, i.e. an announcement before the new one."""
        if earlier and len(earlier) == 2:
            earlier = earlier + ("30000",)
        log = []
        conn = FakeConn(log=log, rules=[
            ("INSERT INTO dissertations", lambda p: [(900,)]),
            ("SELECT id, sana, oak_id FROM dissertations", lambda p: [earlier] if earlier else []),
        ])
        with mock.patch.dict(sys.modules, _fake_modules(lambda: conn)):
            status = scraper.db_save_one(conn, rec)
        return status, [e for e in log if e[0] == "execute"]

    def _rec(self, date="20.11.2026", title=TITLE_PHD, number="B2025.2.PhD/Ped10153"):
        raw = item(title, {NUMBER: number})
        raw["date"] = date
        return record(raw)

    def test_keys_are_stored(self):
        rec = self._rec()
        self.assertEqual(rec["Ism kaliti"], person_key("Каримов Анвар Бахтиёрович"))
        self.assertEqual(rec["Raqam kaliti"], "PhD/Ped10153")
        self.assertIn(rec["Ism kaliti"], scraper._item_values(rec))

    def test_first_announcement_is_not_linked(self):
        rec = self._rec()
        status, sql = self._save(rec, None)
        self.assertEqual(status, ("added", 900))
        self.assertIsNone(rec["Munosabat"])
        self.assertFalse(any("oak_ingest_review" in s[1] for s in sql))

    def test_same_date_is_a_duplicate_kept_and_queued(self):
        rec = self._rec(date="20.11.2026")
        status, sql = self._save(rec, (41, "20.11.2026"))
        self.assertEqual(status, ("added", 900))                 # not dropped
        self.assertEqual(rec["Munosabat"], "dublikat")
        update = next(s for s in sql if s[1].startswith("UPDATE dissertations SET related_id"))
        self.assertEqual(tuple(update[2]), (41, "dublikat", 900))
        review = next(s for s in sql if "oak_ingest_review" in s[1])
        self.assertEqual(tuple(review[2])[:3], (900, "dublikat", 41))
        pair = next(s for s in sql if "duplicate_candidates" in s[1])
        self.assertEqual(tuple(pair[2])[:2], (41, 900))          # record_id_1 < record_id_2

    def test_other_date_is_a_reannouncement(self):
        rec = self._rec(date="20.11.2026")
        _, sql = self._save(rec, (41, "16.02.2026"))
        self.assertEqual(rec["Munosabat"], "qayta_elon")
        self.assertFalse(any("duplicate_candidates" in s[1] for s in sql))
        review = next(s for s in sql if "oak_ingest_review" in s[1])
        self.assertEqual(tuple(review[2])[:3], (900, "qayta_elon", 41))

    def test_flag_goes_to_the_later_announcement(self):
        # Catch-up run: the list is read newest first, so the row already in
        # the database (18.11) is LATER than the one being inserted (16.11).
        rec = self._rec(date="16.11.2026")
        status, sql = self._save(rec, (41, "18.11.2026", "1000698"))
        self.assertEqual(status, ("added", 900))
        self.assertEqual(rec["Munosabat"], "qayta_elon")
        update = next(s for s in sql if s[1].startswith("UPDATE dissertations SET related_id"))
        self.assertEqual(tuple(update[2]), (900, "qayta_elon", 41))     # 41 points back to 900
        self.assertIn("related_id IS NULL", update[1])                  # never overwrites a link
        review = next(s for s in sql if "oak_ingest_review" in s[1])
        self.assertEqual(tuple(review[2])[:3], (41, "qayta_elon", 900))

    def test_same_date_orders_by_oak_id(self):
        rec = self._rec(date="20.11.2026")                              # oak_id 1000500
        _, sql = self._save(rec, (41, "20.11.2026", "1000972"))         # existing was published later
        update = next(s for s in sql if s[1].startswith("UPDATE dissertations SET related_id"))
        self.assertEqual(tuple(update[2]), (900, "dublikat", 41))
        self.assertEqual(rec["Munosabat"], "dublikat")                  # still no second notification

    def test_announcement_order(self):
        order = scraper._announcement_order
        self.assertLess(order("16.11.2026", "1000468"), order("18.11.2026", "1000698"))
        self.assertLess(order("20.11.2026", "1000500"), order("20.11.2026", "1000972"))
        self.assertLess(order("26.10.2026", "33775"), order("20.11.2026", "1000974"))
        self.assertEqual(order("", None), ((0, 0, 0), 0))

    def test_number_alone_is_not_enough(self):
        # No name -> no lookup at all (one number is shared by different people).
        rec = self._rec()
        rec["Ism kaliti"] = ""
        _, sql = self._save(rec, (41, "20.11.2026"))
        self.assertFalse(any("SELECT id, sana, oak_id" in s[1] for s in sql))
        self.assertIsNone(rec["Munosabat"])

    def test_lookup_uses_both_keys_and_skips_itself(self):
        rec = self._rec()
        _, sql = self._save(rec, None)
        lookup = next(s for s in sql if "SELECT id, sana, oak_id" in s[1])
        self.assertEqual(tuple(lookup[2]), (rec["Ism kaliti"], "PhD/Ped10153", "1000500"))
        self.assertIn("name_key = %s AND reg_key = %s", scraper._RELATED_SQL)

    def test_degree_conflict_is_queued_with_both_values(self):
        rec = self._rec(title=TITLE_DSC, number="B2025.1.PhD/Ped8994")
        _, sql = self._save(rec, None)
        review = next(s for s in sql if "oak_ingest_review" in s[1])
        self.assertEqual(tuple(review[2])[:3], (900, "daraja_zid", None))
        details = json.loads(review[2][3])
        self.assertEqual((details["sarlavhadagi_daraja"], details["raqamdagi_daraja"]),
                         ("DSc", "PhD"))

    def test_existing_oak_id_is_still_a_skip(self):
        conn = FakeConn(rules=[("INSERT INTO dissertations", lambda p: [])])
        with mock.patch.dict(sys.modules, _fake_modules(lambda: conn)):
            self.assertEqual(scraper.db_save_one(conn, self._rec()), ("skip", None))
        self.assertFalse(any("oak_ingest_review" in s for s in conn.sql()))

    def test_dry_run_reports_the_relation_without_writing(self):
        rec = self._rec()
        conn = FakeConn(rules=[("SELECT 1 FROM dissertations WHERE oak_id", lambda p: []),
                               ("SELECT id, sana, oak_id FROM dissertations",
                                lambda p: [(41, "01.01.2026", "28000")])])
        self.assertEqual(scraper.db_would_insert(conn, rec), "added")
        self.assertEqual(rec["Munosabat"], "qayta_elon")
        self.assertFalse(any(s.lstrip().startswith(("INSERT", "UPDATE")) for s in conn.sql()))


class GluedFieldTests(unittest.TestCase):
    """Two "label: value" pairs in one paragraph (new site, Latin: 1000991;
    old site: 26360, 23121) are split at the sentence end."""

    def test_latin_dissertasiya_spelling_inside_a_paragraph(self):
        text = ("Ilmiy rahbar: Xamrayeva Dilovar Tolibdjonovna, biologiya fanlari doktori, professor. "
                "Dissertasiya bajarilgan muassasa nomi: O‘zbekiston Milliy universiteti\n"
                "Yetakchi tashkilot: Jizzax davlat pedagogika universiteti. "
                "Dissertasiya yo‘nalishi: nazariy va amaliy ahamiyatga molik")
        p = scraper.parse_announcement(text)
        self.assertEqual(p["ilmiy_rahbar"],
                         "Xamrayeva Dilovar Tolibdjonovna, biologiya fanlari doktori, professor")
        self.assertEqual(p["bajarilgan_muassasa"], "O‘zbekiston Milliy universiteti")
        self.assertEqual(p["yetakchi_tashkilot"], "Jizzax davlat pedagogika universiteti")
        self.assertEqual(p["yo_nalish"], "nazariy va amaliy ahamiyatga molik")

    def test_cyrillic_fields_glued_after_a_full_stop(self):
        text = ("Диссертация мавзуси рўйхатга олинган рақам: B2022.2.PhD/San.184. "
                "Илмий раҳбар Ризаев Амонулла Зуфарович, санъатшунослик фанлари номзоди, профессор\n"
                "Диссертация бажарилган муассаса номи: Андижон давлат университети. "
                "ИК фаолият кўрсатаётган муассаса номи, ИК рақами: Наманган давлат университети, "
                "PhD.03/30.04.2021.F.76.01. "
                "Расмий оппонентлар: Алиев Вали Ганиевич, фан доктори; Валиев Али Ганиевич, фан доктори")
        p = scraper.parse_announcement(text)
        self.assertEqual(p["ro_yxat_raqami"], "B2022.2.PhD/San.184")
        self.assertTrue(p["ilmiy_rahbar"].startswith("Ризаев Амонулла Зуфарович"))
        self.assertEqual(p["bajarilgan_muassasa"], "Андижон давлат университети")
        self.assertTrue(p["ik_muassasa"].startswith("Наманган давлат университети"))
        self.assertNotIn("оппонент", p["ik_muassasa"])
        self.assertEqual(len(p["opponentlar_list"]), 2)

    def test_inline_heading_glued_without_a_space(self):
        # 1000894: "…instituti.Dissertatsiya yo‘nalishi: nazariy …"
        text = ("Yetakchi tashkilot: K.Behzod nomidagi Milliy Rassomlik va dizayn instituti."
                "Dissertatsiya yo‘nalishi: nazariy va amaliy ahamiyatga molik")
        p = scraper.parse_announcement(text)
        self.assertEqual(p["yetakchi_tashkilot"], "K.Behzod nomidagi Milliy Rassomlik va dizayn instituti")
        self.assertEqual(p["yo_nalish"], "nazariy va amaliy ahamiyatga molik")

    def test_header_words_inside_a_sentence_are_not_headers(self):
        # No sentence end before "Илмий раҳбар" -> it stays part of the value.
        text = ("Диссертация бажарилган муассаса номи: Институт, Илмий раҳбар номидаги бўлим\n"
                "Етакчи ташкилот: Университет")
        sections = scraper.split_sections(text)
        self.assertEqual(sections["bajarilgan_muassasa"], "Институт, Илмий раҳбар номидаги бўлим")
        self.assertNotIn("ilmiy_rahbar", sections)


class LegacyIngestPathTests(unittest.TestCase):
    """Every ingest path uses utils/oak_degree.py; the old text-based rule is gone."""

    COUNCIL_TEXT = ("ИК фаолият кўрсатаётган муассаса номи, ИК рақами: Университет, "
                    "DSc.03/30.12.2019.Ped.34.01\nРасмий оппонентлар: Алиев Вали, фан доктори (DSc)")

    def test_api_ingest_degree_rule(self):
        import data
        self.assertEqual(data._extract_daraja(TITLE_PHD, "B2025.1.PhD/Ped8994"), "PhD")
        self.assertEqual(data._extract_daraja("Эълон", "B2024.3.DSc/Tib1121"), "DSc")
        self.assertEqual(data._extract_daraja("Эълон", ""), "")
        src = (ROOT / "data.py").read_text(encoding="utf-8")
        body = src.split("def oak_ingest():", 1)[1].split("\n@data_bp.route", 1)[0]
        self.assertIn("_extract_daraja(title, str(item.get('Royxat raqami', '') or ''))", body)
        # A degree sent by the client is not trusted any more.
        self.assertNotIn("item.get('Daraja'", body)

    def test_daily_scraper_is_retired_with_a_clear_error(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://x/y"}):
            import daily_scraper
        with self.assertRaises(SystemExit) as stop:
            daily_scraper.main()
        self.assertIn("scraper.py", str(stop.exception))
        self.assertNotEqual(stop.exception.code, 0)

    def test_daily_scraper_parser_follows_the_shared_rule(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        with mock.patch.dict(os.environ, {"DATABASE_URL": "postgresql://x/y"}):
            import daily_scraper
        text = NUMBER + ": B2025.1.PhD/Ped8994\n" + self.COUNCIL_TEXT
        self.assertEqual(daily_scraper.parse_announcement(text, TITLE_PHD)["daraja"], "PhD")
        self.assertEqual(daily_scraper.parse_announcement(self.COUNCIL_TEXT, "Эълон")["daraja"], "")
        self.assertEqual(daily_scraper.detect_degree("Университет, DSc.03/30.12.2019.Ped.34.01"), "")

    def test_no_ingest_path_reads_the_degree_from_the_body(self):
        for rel in ("scraper.py", "scripts/daily_scraper.py", "data.py"):
            src = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("detect_degree(own_text)", src, rel)
            self.assertNotIn("detect_degree(text)\n", src.replace("def detect_degree(text):\n", ""), rel)
        self.assertNotIn("daily_scraper", (ROOT / "deploy" / "install_cron.sh").read_text(encoding="utf-8"))


class CouncilCodeTests(unittest.TestCase):
    def test_letter_suffix_is_kept(self):
        from utils.council_code import code_without_suffix, extract_ik_code
        text = "Toshkent arxitektura-qurilish universiteti huzuridagi DSc.03/2026.09.01.A.01.M raqamli Ilmiy kengash"
        self.assertEqual(extract_ik_code(text), "DSc.03/2026.09.01.A.01.M")
        # Latin M and Cyrillic М are the same suffix; with or without a final dot.
        self.assertEqual(extract_ik_code("…, PhD.03/2026.09.01.I.04.М рақамли Илмий кенгаш"),
                         "PhD.03/2026.09.01.I.04.M")
        self.assertEqual(extract_ik_code("…, DSc.03/2026.09.01.А.01.М.\nРасмий оппонентлар"),
                         "DSc.03/2026.09.01.А.01.M")
        self.assertEqual(code_without_suffix("DSc.03/2026.09.01.A.01.M"), "DSc.03/2026.09.01.A.01")
        self.assertEqual(code_without_suffix("DSc.03/2026.09.01.A.01"), "DSc.03/2026.09.01.A.01")
        self.assertIs(scraper.extract_ik_code, extract_ik_code)

    def test_space_or_stray_dot_inside_the_code(self):
        from utils.council_code import extract_ik_code
        # Each of these used to be cut at the date: "DSc.04/30.12.2019".
        cases = {
            "…, DSc.04/30.12.2019.Tib 30.02.\nРасмий": "DSc.04/30.12.2019.Tib.30.02",
            "…, PhD.03/04.06.2020. Ped.113.01 рақамли": "PhD.03/04.06.2020.Ped.113.01",
            "…, DSc.03/2025.27.12 Fil.03.01\nРасмий": "DSc.03/2025.27.12.Fil.03.01",
            "…, DSc.02/30.12.2019. K/T.35.01 рақамли": "DSc.02/30.12.2019.K/T.35.01",
            "…, DSc.04/05.06.2020 Tib102.02.\nРасмий": "DSc.04/05.06.2020.Tib.102.02",
            "…, PhD.03/2025.27.12.Fil. 35.02.\nРасмий": "PhD.03/2025.27.12.Fil.35.02",
            "…, DSc.04/07.06.2024 Tib 177.01.\nРасмий": "DSc.04/07.06.2024.Tib.177.01",
        }
        for text, code in cases.items():
            self.assertEqual(extract_ik_code(text), code, text)

    def test_codes_that_were_read_correctly_do_not_change(self):
        from utils.council_code import extract_ik_code
        for code in ("DSc.03/30.12.2019.Fil/Ped.27.01", "DSc.07/2025.27.12.Yu.01.03",
                     "DSc.19/04.07.2023.1.88.01", "DSc.11/30.12.2019.Tar/Yu/I/S/24.01",
                     "DSc.03/2025.27.12.2020.F.08.02", "PhD.03/30.11.2022.FM/Т.66.04"):
            self.assertEqual(extract_ik_code("Университет, " + code + " рақамли Илмий кенгаш"), code)

    def test_code_does_not_grow_into_the_next_sentence(self):
        from utils.council_code import extract_ik_code
        cases = {
            "Тошкент молия институти, DSc.03/30.12.2019.I.17.01. Расмий оппонентлар: Жумаев":
                "DSc.03/30.12.2019.I.17.01",
            "Университет, DSc.03/30.12.2019.I.17.01.Расмий оппонентлар": "DSc.03/30.12.2019.I.17.01",
            "Университет, DSc.07/2025.27.12.Yu.01.03.": "DSc.07/2025.27.12.Yu.01.03",
            "Университет, PhD.03/30.05.2024.Ped.10.07; Алиев": "PhD.03/30.05.2024.Ped.10.07",
            "Университет, DSc.03/2025.27.12.Fil.09.08. 2. Расмий": "DSc.03/2025.27.12.Fil.09.08",
            "кенгаш йўқ": "",
        }
        for text, code in cases.items():
            self.assertEqual(extract_ik_code(text), code, text)

    def test_url_pattern_keeps_the_suffix_too(self):
        from utils import university_links as ul
        self.assertEqual(ul.split_council_text("Universitet huzuridagi DSc.03/2026.09.01.A.01.M raqamli"),
                         ("Universitet", "DSc.03/2026.09.01.A.01.M"))
        self.assertEqual(ul.split_council_text("Тошкент давлат аграр университети, DSc.27.06.2017.Qx.13.01"),
                         ("Тошкент давлат аграр университети", "DSc.27.06.2017.Qx.13.01"))

    def test_redirect_never_uses_a_cut_code(self):
        from utils import university_links as ul

        class Cur:
            def __init__(self, stored): self.stored, self.asked, self._hit = stored, [], False
            def execute(self, sql, params=None):
                if "FROM dissertations" in sql:
                    self.asked.append(params[0]); self._hit = params[0] in self.stored
                else:
                    self._hit = False
            def fetchone(self): return (1,) if self._hit else None

        line = "Universitet huzuridagi PhD.03/2026.09.01.I.04.M raqamli"
        # Stored with the suffix -> that page.
        cur = Cur({"PhD.03/2026.09.01.I.04.M"})
        self.assertEqual(ul.legacy_target(cur, line), "/councils/PhD.03/2026.09.01.I.04.M")
        # Stored before the fix, without "M" (the same council) -> that page.
        cur = Cur({"PhD.03/2026.09.01.I.04"})
        self.assertEqual(ul.legacy_target(cur, line), "/councils/PhD.03/2026.09.01.I.04")
        # A code cut at the date is a mix of councils: never a redirect target.
        cur = Cur({"DSc.04/30.12.2019"})
        self.assertIsNone(ul.legacy_target(cur, "Институт, DSc.04/30.12.2019.Tib 30.02"))
        self.assertEqual(cur.asked, ["DSc.04/30.12.2019.Tib.30.02"])
        # Even when the text itself stops at the date.
        cur = Cur({"DSc.04/30.12.2019"})
        self.assertIsNone(ul.legacy_target(cur, "Институт, DSc.04/30.12.2019"))
        self.assertEqual(cur.asked, [])

    def test_complete_code(self):
        from utils.council_code import is_complete_code
        for code in ("DSc.03/30.12.2019.Fil/Ped.27.01", "DSc.19/04.07.2023.1.88.01",
                     "PhD.03/2026.09.01.I.04.M", "DSc.03/2026.09.01.A.01"):
            self.assertTrue(is_complete_code(code), code)
        for code in ("DSc.03/30.12.2019", "DSc.03/2025.27.12", "", None):
            self.assertFalse(is_complete_code(code), code)


class OldSystemTests(unittest.TestCase):
    OLD = "Каримов Анвар Бахтиёровичнинг докторлик диссертацияси ҳимояси ҳақида эълон"

    def test_title_rule(self):
        from utils.oak_degree import is_old_system
        self.assertTrue(is_old_system(self.OLD))
        self.assertTrue(is_old_system(self.OLD, "28.04.2016/В2016.2.Т659"))
        self.assertFalse(is_old_system(TITLE_DSC))
        self.assertFalse(is_old_system(TITLE_PHD))
        self.assertFalse(is_old_system("фан доктори (DSc) докторлик диссертацияси"))
        self.assertFalse(is_old_system(""))

    def test_modern_title_with_the_same_words_follows_its_number(self):
        from utils.oak_degree import is_old_system
        # 2021+: "…докторлик диссертацияси" for a PhD defence; the number decides.
        self.assertFalse(is_old_system(self.OLD, "B2021.2.PhD/Ped2399"))
        self.assertEqual(scraper.resolve_degree(self.OLD, "B2021.2.PhD/Ped2399"), ("PhD", None))
        rec = record(item(self.OLD, {NUMBER: "B2021.2.PhD/Ped2399"}))
        self.assertEqual((rec["Daraja"], rec["Eski tizim"]), ("PhD", False))

    def test_record_and_insert(self):
        rec = record(item(self.OLD, {NUMBER: "28.04.2016/В2016.2.Т659"}))
        self.assertEqual((rec["Daraja"], rec["Eski tizim"]), ("DSc", True))
        self.assertIs(scraper._item_values(rec)[-1], True)
        self.assertIs(scraper._item_values(record(item(TITLE_DSC, {})))[-1], False)
        self.assertIn("eski_tizim", scraper._INSERT_SQL)

    def test_migration_adds_only_the_column(self):
        up = (ROOT / "migrations" / "030_dissertations_eski_tizim.sql").read_text(encoding="utf-8")
        body = "\n".join(ln for ln in up.splitlines() if not ln.lstrip().startswith("--"))
        self.assertIn("ADD COLUMN IF NOT EXISTS eski_tizim BOOLEAN NOT NULL DEFAULT FALSE", body)
        self.assertNotIn("UPDATE", body)
        down = (ROOT / "migrations" / "rollback" / "030_dissertations_eski_tizim.down.sql").read_text(encoding="utf-8")
        self.assertIn("DROP COLUMN IF EXISTS eski_tizim", down)

    def test_id_list_and_backfill_script(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import backfill_eski_tizim as bf
        ids = bf.load_ids()
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(i.isdigit() and int(i) < 1000000 for i in ids))
        self.assertGreater(len(ids), 250)
        src = (ROOT / "scripts" / "backfill_eski_tizim.py").read_text(encoding="utf-8")
        self.assertIn("SET eski_tizim = TRUE", src)
        self.assertNotIn("SET daraja", src)

    def test_stats_show_them_apart(self):
        src = (ROOT / "analytics.py").read_text(encoding="utf-8")
        self.assertIn('payload["dsc_eski_tizim"] = _old_system_count(conn)', src)


class LatinOpponentTests(unittest.TestCase):
    """Latin announcements (oak.uz new site) split like the Cyrillic ones."""

    def test_semicolon_list(self):
        opps = scraper.split_opponents(
            "Jabborov Xazrat Xuseynovich, psixologiya fanlari doktori (DSc), professor; "
            "Safayev Nuriddin Salihovich, psixologiya fanlari doktori, professor; "
            "Shermatov Fayzullo Toshtillayevich, psixologiya fanlari doktori (DSc), dotsent")
        self.assertEqual(len(opps), 3)
        self.assertTrue(opps[2].startswith("Shermatov Fayzullo Toshtillayevich"))

    def test_comma_separated_name_first(self):
        opps = scraper.split_opponents(
            "Saidxonov Mamurjon Muhammedovich, filologiya fanlari doktori, professor, "
            "Qodirova Nargiza Muxtorovna, filologiya fanlari falsafa doktori, dotsent")
        self.assertEqual(opps, ["Saidxonov Mamurjon Muhammedovich, filologiya fanlari doktori, professor",
                                "Qodirova Nargiza Muxtorovna, filologiya fanlari falsafa doktori, dotsent"])

    def test_no_separator_between_people(self):
        opps = scraper.split_opponents(
            "Ermetov Avaz Abdullaevich, tarix fanlari doktori, professor "
            "Xasanov Baxtiyor Vaxapovich tarix fanlari doktori, professor")
        self.assertEqual(len(opps), 2)
        self.assertTrue(opps[1].startswith("Xasanov Baxtiyor Vaxapovich"))

    def test_degree_first(self):
        opps = scraper.split_opponents(
            "texnika fanlari doktori, professor Karimov Anvar Baxtiyorovich, "
            "texnika fanlari doktori, dotsent Aliyev Vali G‘aniyevich")
        self.assertEqual(len(opps), 2)
        self.assertTrue(opps[0].endswith("Karimov Anvar Baxtiyorovich"))
        self.assertTrue(opps[1].endswith("Aliyev Vali G‘aniyevich"))

    def test_son_daughter_forms_with_any_apostrophe(self):
        for a in ("‘", "ʻ", "'", "’", "`", ""):
            raw = ("Muxtorov Alisher Abdug%saffor o%sg%sli, biologiya fanlari nomzodi, dotsent, "
                   "Omonova Nilufar Rahmon qizi, biologiya fanlari doktori" % (a, a, a))
            opps = scraper.split_opponents(raw)
            self.assertEqual(len(opps), 2, raw)
            self.assertTrue(opps[1].startswith("Omonova Nilufar Rahmon qizi"))

    def test_numbered_list(self):
        opps = scraper.split_opponents(
            "1. Karimov Anvar Baxtiyorovich, texnika fanlari doktori, professor "
            "2. Aliyev Vali G‘aniyevich, texnika fanlari doktori, dotsent "
            "3. Valiyev Ali Karimovich, texnika fanlari nomzodi")
        self.assertEqual(len(opps), 3)
        self.assertTrue(opps[0].startswith("Karimov Anvar"))
        self.assertTrue(opps[2].startswith("Valiyev Ali"))
        cyr = scraper.split_opponents("1) Алиев Вали Ганиевич, фан доктори\n2) Валиев Али Ганиевич, фан доктори")
        self.assertEqual(len(cyr), 2)
        self.assertTrue(cyr[1].startswith("Валиев Али"))

    def test_a_single_number_is_not_a_list(self):
        raw = "Karimov Anvar Baxtiyorovich, 1. darajali mutaxassis, texnika fanlari doktori"
        self.assertEqual(len(scraper.split_opponents(raw)), 1)

    def test_initials_only_stay_whole(self):
        raw = ("arxitektura fanlari doktori, professor Uralov Adham Sindarovich, "
               "arxitektura fanlari doktori,dotsent Adilov Z.R")
        self.assertTrue(scraper.opponents_unreliable(raw))
        self.assertEqual(scraper.split_opponents(raw), [scraper._clean(raw)])
        self.assertTrue(scraper.opponents_unreliable("Z.R. Adilov, texnika fanlari doktori"))
        self.assertFalse(scraper.opponents_unreliable(
            "Jabborov Xazrat Xuseynovich, psixologiya fanlari doktori (DSc), professor"))

    def test_one_person(self):
        raw = "Qodiraliyev Akbarjon, texnika fanlari bo‘yicha falsafa doktori"
        self.assertEqual(scraper.split_opponents(raw), [raw])


class RunSummaryTests(unittest.TestCase):
    ITEMS = [
        {"Daraja": "PhD", "Ixtisoslik nomi": "Nom"},
        {"Daraja": "DSc", "Ixtisoslik nomi": "", "Munosabat": "dublikat"},
        {"Daraja": "PhD", "Ixtisoslik nomi": "Nom", "Munosabat": "qayta_elon", "Daraja sabab": "daraja_zid"},
        {"Daraja": "", "Ixtisoslik nomi": "Nom", "Daraja sabab": "daraja_yoq"},
    ]

    def test_counts(self):
        line = scraper.run_summary(self.ITEMS, sections_saved=3)
        self.assertEqual(line, "HISOBOT: yangi=4 dublikat=1 qayta_elon=1 daraja_zid=1 daraja_yoq=1 "
                               "navbatga=3 ixtisoslik_nomli=3 PhD=2 DSc=1 sections=3")

    def test_dry_run_does_not_claim_sections(self):
        line = scraper.run_summary(self.ITEMS, dry_run=True)
        self.assertTrue(line.endswith("sections=quruq rejimda so'ralmaydi"))
        self.assertEqual(scraper.run_summary([]).split()[1], "yangi=0")


class ReviewQueuePageTests(unittest.TestCase):
    """The queue is visible to admins at /admin/data-quality/oak-ingest."""

    @classmethod
    def setUpClass(cls):
        import app as app_module
        cls.app = app_module.app

    def test_route_is_admin_only(self):
        src = (ROOT / "blueprints" / "data_quality.py").read_text(encoding="utf-8")
        block = src.split('@data_quality_bp.route("/admin/data-quality/oak-ingest")', 1)[1][:120]
        self.assertIn("@login_required", block)
        self.assertIn("@admin_required", block)
        response = self.app.test_client().get("/admin/data-quality/oak-ingest")
        self.assertIn(response.status_code, (302, 401, 403))       # guest never sees it

    def test_page_is_read_only_and_lists_every_reason(self):
        src = (ROOT / "blueprints" / "data_quality.py").read_text(encoding="utf-8")
        body = src.split("def oak_ingest_queue():", 1)[1].split("def _duplicate_filters_from_request", 1)[0]
        for word in ("INSERT", "UPDATE ", "DELETE"):
            self.assertNotIn(word, body)
        from blueprints.data_quality import OAK_REVIEW_REASONS
        self.assertEqual(set(OAK_REVIEW_REASONS), {"daraja_zid", "daraja_yoq", "dublikat", "qayta_elon"})

    def test_template_renders(self):
        from flask import render_template
        from blueprints.data_quality import OAK_REVIEW_REASONS
        row = {"reason": "daraja_zid", "dissertation_id": 7, "oak_id": "1000492", "sana": "16.11.2026",
               "olim": "Safarova Maxliyo", "daraja": "PhD", "related_id": None, "related_oak_id": None,
               "related_sana": None, "created_at": "2026-11-20 20:50",
               "details": {"sarlavhadagi_daraja": "PhD", "raqamdagi_daraja": "DSc",
                           "mavzu_raqami": "B2025.2.DSc/Ped1144", "sarlavha": "<b>x</b>"}}
        with self.app.test_request_context("/admin/data-quality/oak-ingest"):
            html = render_template("admin_oak_ingest_review.html", table_ready=True, rows=[row],
                                   counts={"daraja_zid": 1}, total=1, reason="", status="pending",
                                   reason_labels=OAK_REVIEW_REASONS)
            empty = render_template("admin_oak_ingest_review.html", table_ready=False, rows=[],
                                    counts={}, total=0, reason="", status="pending",
                                    reason_labels=OAK_REVIEW_REASONS)
        self.assertIn('href="/dissertation/7"', html)
        self.assertIn("B2025.2.DSc/Ped1144", html)
        self.assertIn("Daraja zid (1)", html)
        self.assertNotIn("<b>x</b>", html)                 # details are escaped
        self.assertIn("noindex", html)
        self.assertIn("hali yaratilmagan", empty)


class MigrationTests(unittest.TestCase):
    UP = (ROOT / "migrations" / "028_oak_ingest_quality.sql").read_text(encoding="utf-8")
    DOWN = (ROOT / "migrations" / "rollback" / "028_oak_ingest_quality.down.sql").read_text(encoding="utf-8")

    def test_additive_and_idempotent(self):
        body = "\n".join(ln for ln in self.UP.splitlines() if not ln.lstrip().startswith("--"))
        for word in ("DROP ", "DELETE FROM", "TRUNCATE", "ALTER COLUMN", "RENAME"):
            self.assertNotIn(word, body.upper(), word)
        self.assertEqual(body.count("ADD COLUMN"), body.count("ADD COLUMN IF NOT EXISTS"))
        self.assertEqual(body.count("CREATE TABLE"), body.count("CREATE TABLE IF NOT EXISTS"))
        self.assertEqual(body.count("CREATE INDEX"), body.count("CREATE INDEX IF NOT EXISTS"))

    def test_updates_touch_only_the_new_columns(self):
        body = "\n".join(ln for ln in self.UP.splitlines() if not ln.lstrip().startswith("--"))
        sets = [s.split("WHERE")[0] for s in body.split("UPDATE dissertations SET")[1:]]
        self.assertEqual(len(sets), 2)
        self.assertEqual(sets[0].strip(), "first_seen_at = created_at")
        self.assertEqual(sets[1].strip(), "sana_ishonchsiz = TRUE")

    def test_unreliable_date_flag_is_limited_to_the_bulk_load(self):
        self.assertIn("TRIM(sana) = '12.11.2026'", self.UP)
        self.assertIn("oak_id::text ~ '^1[0-9]{6}$'", self.UP)

    def test_every_insert_column_exists(self):
        for col in ("ixtisoslik_nomi", "name_key", "reg_key", "first_seen_at"):
            self.assertIn(col, scraper._INSERT_SQL)
        for col in ("first_seen_at", "sana_ishonchsiz", "name_key", "reg_key",
                    "related_id", "relation_kind"):
            self.assertIn("ADD COLUMN IF NOT EXISTS " + col, self.UP)
            self.assertIn("DROP COLUMN IF EXISTS " + col, self.DOWN)
        for table in ("oak_ingest_review", "dissertation_sections"):
            self.assertIn("CREATE TABLE IF NOT EXISTS " + table, self.UP)
            self.assertIn("DROP TABLE IF EXISTS " + table, self.DOWN)

    def test_review_reasons_match_the_scraper(self):
        for reason in ("daraja_zid", "daraja_yoq", "dublikat", "qayta_elon"):
            self.assertIn("'%s'" % reason, self.UP)


class BackfillKeysTests(unittest.TestCase):
    def test_plan(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import backfill_ingest_keys as bf
        rows = [(1, "Каримов Анвар", "B2025.2.PhD/Ped10153"), (2, "", ""), (3, "Aliyev Vali", "yo'q")]
        self.assertEqual(bf.plan(rows), [("karimov anvar", "PhD/Ped10153", 1),
                                         (None, None, 2), ("aliev vali", None, 3)])


if __name__ == "__main__":
    unittest.main()
