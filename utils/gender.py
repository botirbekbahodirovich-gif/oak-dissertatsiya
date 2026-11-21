"""Approximate gender from a scholar's name — the one place the rules live.

Two callers, one rule set:
  * detect_gender(name)        Python: /stats, /trends, templates
  * gender_sql(gender, column) SQL:    the gender filter on /data and
                                       /api/dashboard/search

Both evaluate the same regular expressions (written in the subset that
Python `re` and PostgreSQL `~` read identically) on the same normalised
text, combined by the same three tiers:

  1. patronymic / "qizi", "o'g'li"   — most reliable, decides alone
  2. surname ending                  — used when tier 1 says nothing
  3. a short list of female first names

Cyrillic and Latin spellings are both covered; every apostrophe variant is
removed first, so "o‘g‘li", "o'g'li", "oʻgʻli" and "ogli" are one word.
The result is a heuristic: names with none of the markers are 'unknown'.
"""
import re

from utils.homoglyph import CYRILLIC_LOWER, LATIN_LOWER

# Removed before matching (Python and SQL): ' ’ ‘ ʻ ʼ ` ´
APOSTROPHES = "'’‘ʻʼ`´"

_END = r"( |$)"
_START = r"(^| )"

# Tier 1 — patronymic endings and the son/daughter word.
_F_PATRONYMIC = (r"(овна|евна|ёвна|ovna|evna)" + _END
                 + r"|" + _START + r"(қизи|кизи|қызы|кызы|qizi|kizi|qyzy|kyzy)" + _END)
_M_PATRONYMIC = (r"(ович|евич|ёвич|ovich|evich)" + _END
                 + r"|" + _START + r"(ўғли|уғли|угли|огли|оғли|улы|ули|ogli|ugli|uli|uly)" + _END
                 # Karakalpak / Kazakh: "Сунгатулы", "Sungatuli" written as one word
                 + r"|[^ ]{3,}(улы|ули|uli|uly)" + _END)
# Tier 2 — surname endings. Male endings need a stem (ов/ев: "Лев" is a name).
_F_SURNAME = r"(ова|ева|ёва|ская|цкая|ная|яна|ova|eva|skaya)" + _END
_M_SURNAME = (r"[^ ]{2,}(ов|ев|ёв|ян|ov|ev)" + _END
              + r"|[^ ]+(ский|цкий|ной|skiy|skii)" + _END)
# Tier 3 — frequent Uzbek female first names without any marker above.
_FEMALE_NAMES = (
    "гулнора", "дилноза", "малика", "мадина", "нигора", "наргиза", "зулфия", "феруза",
    "шахло", "барно", "мунира", "дилбар", "нафиса", "хилола", "сарвиноз", "камола",
    "юлдуз", "лола", "севара", "нодира", "зиёда", "мухаббат", "гавхар", "дурдона",
    "матлуба", "хуршида", "азиза",
    "gulnora", "dilnoza", "malika", "madina", "nigora", "nargiza", "zulfiya", "feruza",
    "shahlo", "shaxlo", "barno", "munira", "dilbar", "nafisa", "hilola", "xilola",
    "sarvinoz", "kamola", "yulduz", "lola", "sevara", "nodira", "ziyoda", "muhabbat",
    "muxabbat", "gavhar", "gavxar", "durdona", "matluba", "xurshida", "hurshida", "aziza",
)
_F_NAME = _START + "(" + "|".join(_FEMALE_NAMES) + ")" + _END

_PATTERNS = {"f1": _F_PATRONYMIC, "m1": _M_PATRONYMIC,
             "f2": _F_SURNAME, "m2": _M_SURNAME, "f3": _F_NAME}
_COMPILED = {k: re.compile(v) for k, v in _PATTERNS.items()}
_APOS_RE = re.compile("[" + re.escape(APOSTROPHES) + "]")
_SPACE_RE = re.compile(r"\s+")

# The tier formula, written once. Keys are the pattern names above; in Python
# the values are booleans, in SQL they are "<expr> ~ %s" fragments.
#   female:  f1  or (not m1 and f2)  or (not m1 and not m2 and f3)
#   male:    not f1 and (m1 or (not f2 and m2))


_HAS_CYRILLIC = "[а-яёўқғҳ]"
_HAS_CYRILLIC_RE = re.compile(_HAS_CYRILLIC)
_LAT2CYR_LOWER = str.maketrans(LATIN_LOWER, CYRILLIC_LOWER)


def normalize(name):
    """Lower-case, apostrophes removed, single spaces — the text the patterns see.

    A name that has any Cyrillic letter is read as Cyrillic: Latin look-alikes
    typed into it ("Aбдуллаев", "Хoлидинoвич") become the Cyrillic letters
    (utils/homoglyph.py). The same rule is applied in SQL by gender_sql()."""
    text = _SPACE_RE.sub(" ", _APOS_RE.sub("", (name or "").lower())).strip()
    if _HAS_CYRILLIC_RE.search(text):
        text = text.translate(_LAT2CYR_LOWER)
    return text


def detect_gender(full_name):
    """'female', 'male' or 'unknown'."""
    text = normalize(full_name)
    if not text:
        return "unknown"
    hit = {k: bool(rx.search(text)) for k, rx in _COMPILED.items()}
    if hit["f1"] or (not hit["m1"] and hit["f2"]) or (not hit["m1"] and not hit["m2"] and hit["f3"]):
        return "female"
    if hit["m1"] or (not hit["f2"] and hit["m2"]):
        return "male"
    return "unknown"


def gender_sql(gender, column="olim"):
    """(clause, params) selecting rows whose `column` detect_gender() calls
    `gender` ('female' / 'male'); ('', []) for any other value.

    `column` is a trusted identifier chosen by the caller, never user input.
    """
    if gender not in ("female", "male"):
        return "", []
    # regexp_replace's own params first (they appear once per use of `text`).
    text = ("regexp_replace(regexp_replace(LOWER(COALESCE(%s, '')), %%s, '', 'g'), "
            "'\\s+', ' ', 'g')" % column)
    text = "TRIM(" + text + ")"
    # Same as normalize(): a name with a Cyrillic letter has its Latin look-alikes
    # replaced (literals below are fixed module constants, not user input).
    text = ("(CASE WHEN LOWER(COALESCE(%s, '')) ~ '%s' THEN translate(%s, '%s', '%s') ELSE %s END)"
            % (column, _HAS_CYRILLIC, text, LATIN_LOWER, CYRILLIC_LOWER, text))
    apos = "[" + APOSTROPHES + "]"

    params = []

    def m(key):
        params.extend([apos, apos, _PATTERNS[key]])     # `text` appears twice in the CASE
        return "(" + text + " ~ %s)"

    if gender == "female":
        clause = ("(" + m("f1")
                  + " OR (NOT " + m("m1") + " AND " + m("f2") + ")"
                  + " OR (NOT " + m("m1") + " AND NOT " + m("m2") + " AND " + m("f3") + "))")
    else:
        clause = ("(NOT " + m("f1")
                  + " AND (" + m("m1") + " OR (NOT " + m("f2") + " AND " + m("m2") + ")))")
    return clause, params
