from unittest.mock import MagicMock, patch

import pytest
from werkzeug.exceptions import NotFound

import data
import scraper
from blueprints import advisors, olimlar_catalog
from blueprints.reyting import _aggregate_rating
from data_quality import models
from data_quality.validators import is_placeholder_supervisor, validate_record
from scripts.rescrape_broken_records import is_effectively_empty
from utils.olimlar_catalog_quality import scholar_name_issue


@pytest.mark.parametrize("label", [
    "ининг Ф.И.Ш", "Ф. И. Ш.", "Ilmiy rahbarining F.I.Sh.",
    "Talabgorning F.I.Sh.", "Расмий оппонентнинг Ф.И.Ш.",
    "нинг\u00a0Ф.И.О.", "Илмий маслаҳатчининг Ф.И.Ш., илмий даражаси ва унвони",
])
def test_labels_are_audited_as_missing_persons(label):
    assert scholar_name_issue(label) == "person_field_label"
    assert is_placeholder_supervisor(label)
    assert is_effectively_empty("ilmiy_rahbar", label)
    assert is_effectively_empty("olim", label)
    issues = validate_record({"id": 1, "olim": label})
    assert models.MISSING_AUTHOR in {issue.issue_code for issue in issues}


@pytest.mark.parametrize("name", [
    "Фишер Али Каримович", "Файзиев Ф. И.", "Ф. И. Шарипов", "Ф.И.Шарипов", "Fish Ali", "Sh. Karimov",
])
def test_real_names_and_initials_remain_usable(name):
    assert not scholar_name_issue(name)
    assert not is_placeholder_supervisor(name)
    assert not is_effectively_empty("ilmiy_rahbar", name)


@pytest.mark.parametrize(("field", "expected"), [
    ("Илмий раҳбарининг Ф.И.Ш", ""),
    ("Илмий раҳбарининг Ф.И.Ш.:", ""),
    ("Ilmiy rahbarining F.I.Sh.\nAli Valiyev", "Ali Valiyev"),
    ("Илмий раҳбарининг Ф.И.Ш., илмий даражаси ва унвони\nФишер Али Каримович",
     "Фишер Али Каримович"),
    ("Илмий раҳбар: ининг Ф.И.Ш", ""),
    ("Илмий раҳбар: Ф. И. Шарипов", "Ф. И. Шарипов"),
])
def test_import_preserves_only_the_supervisor_value(field, expected):
    parsed = scraper.parse_announcement(field + "\nРасмий оппонентлар: Каримов Вали")
    assert parsed["ilmiy_rahbar"] == expected
    assert parsed["opponentlar_list"] == ["Каримов Вали"]


def test_author_falls_back_to_the_api_person_when_title_contains_a_label():
    item = {"id": 1, "date": "", "link": "", "title": "Ф.И.Ш.нинг фалсафа доктори",
            "person": "Каримов Али"}
    parsed = scraper.parse_announcement("")
    assert scraper._build_record(item, parsed)["Olim"] == "Каримов Али"
    item["person"] = "Ф.И.Ш."
    assert scraper._build_record(item, parsed)["Olim"] == ""


def test_existing_dissertation_with_missing_names_remains_accessible():
    label = "ининг Ф.И.Ш"
    with patch.object(data, "get_supervisor_counts", return_value={}):
        row = data.normalize_row({"id": 7, "Olim": label, "Ilmiy_rahbar": label})
    assert row["id"] == 7
    assert row["Olim"] == row["Ilmiy_rahbar"] == ""
    assert data.get_display_author({"Olim": label}) == "Noma'lum muallif"


def test_placeholder_profile_is_rejected_before_slug_lookup():
    label = "ининг Ф.И.Ш"
    with pytest.raises(NotFound), patch.object(data, "_slug_for_olim", side_effect=AssertionError):
        data.olim_profile(label)


def test_advisor_index_keeps_only_real_names():
    label = "ининг Ф.И.Ш"
    with patch.object(advisors, "cache"), patch.object(advisors, "_fetch_advisor_rows",
            return_value=[{"name": label}, {"name": "Фишер Али"}]):
        advisors.cache.get.return_value = None
        assert [a["name"] for a in advisors._advisor_index()["advisors"]] == ["Фишер Али"]


def test_unidentified_author_keeps_the_dissertation_in_institution_totals():
    rating = _aggregate_rating({}, [("ининг Ф.И.Ш", ["UrDU"], "PhD", "")], {}, {})
    assert rating["scholars"] == []
    assert rating["orgs"][0]["diss"] == 1


def test_empty_title_heading_does_not_create_a_one_letter_author():
    assert scraper.extract_author_from_title("ининг Ф.И.Ш") == ""


def test_opponent_placeholder_does_not_displace_a_real_opponent():
    parsed = scraper.parse_announcement("Расмий оппонентлар: Ф.И.Ш.; Фишер Али Каримович")
    assert parsed["opponentlar_list"] == ["Фишер Али Каримович"]


def test_legacy_import_preserves_a_name_on_the_line_after_the_heading(monkeypatch):
    from importlib import import_module

    monkeypatch.setenv("DATABASE_URL", "unused-in-parser-test")
    daily_scraper = import_module("scripts.daily_scraper")
    parsed = daily_scraper.parse_announcement("Илмий раҳбарининг Ф.И.Ш.\nФишер Али Каримович")
    assert parsed["ilmiy_rahbar"] == "Фишер Али Каримович"


def test_catalogue_counts_a_real_advisor_and_audits_the_template(monkeypatch):
    label, name = "ининг Ф.И.Ш", "Фишер Али Каримович"
    aggregate = [
        (label, "", None, 12, 10, 2, "2019", "2026", 5, [], []),
        (name, "", None, 1, 1, 0, "2026", "2026", 1, [], []),
    ]

    def fetch_rows(cursor, sql, params=None):
        return aggregate if "AS total_students" in sql else []

    monkeypatch.setattr(olimlar_catalog, "_scholars_cache", {"data": None})
    monkeypatch.setattr(olimlar_catalog, "get_connection", MagicMock())
    monkeypatch.setattr(olimlar_catalog, "_ensure_schema", lambda cur: None)
    monkeypatch.setattr(olimlar_catalog, "_fetchall", fetch_rows)
    catalog = olimlar_catalog._build_cache()
    assert [(s["name"], s["total_students"]) for s in catalog["data"]] == [(name, 1)]
    assert {"entity": "scholar", "value": label, "reason": "person_field_label"} in catalog["audit"]
