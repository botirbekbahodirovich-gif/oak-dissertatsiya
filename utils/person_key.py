"""Script-independent comparison key for a person's name.

    person_key("Мехмоналиев Улуғбек Эркинжон ўғли")
        == person_key("Mexmonaliyev Ulug‘bek Erkinjon o‘g‘li")
        == "mexmonaliev ulugbek erkinjon ogli"

Used by the OAK ingest (scraper.py) to recognise the same person announced
twice. It is a KEY, never a display form: the stored `olim` text is not
changed. Two names get the same key when they differ only by

  * script (Uzbek Cyrillic / Latin) and look-alike letters typed in the
    other script inside a word (utils/homoglyph.py),
  * the apostrophe character (' ’ ‘ ʻ ʼ ` ´) or its absence,
  * ё / е / йо / ye / yo spelling, х / ҳ / kh, дж / ж, ц / с,
  * case, spacing, punctuation.

Word order is kept ("Каримов Анвар" != "Анвар Каримов"), and initials are
kept as written, so the key never merges a full name with an abbreviated one.
"""
import re
import unicodedata

from data_quality.normalizers import to_latin
from utils.homoglyph import fix_word

_APOS = "'’‘ʻʼ`´ʹ′"
_APOS_RE = re.compile("[" + re.escape(_APOS) + "]")
# Applied in order, after transliteration and lower-casing.
_FOLDS = (
    ("yo", "e"), ("ye", "e"),      # ё / е / йо:  Бахтиёр = Бахтиер = Baxtiyor
    ("ts", "s"),                   # ц:           Турсунов / Tsoy stay stable
    ("kh", "x"),                   # х written as "kh"
    ("dj", "j"),                   # дж / ж:      Джураев = Жураев
    ("iy", "i"), ("yy", "y"),
)
_NON_LETTER_RE = re.compile(r"[^a-z]+")


# х / ҳ:  Раҳмонов = Рахмонов = Rahmonov. "sh" and "ch" keep their h.
_H_RE = re.compile(r"(?<![sc])h")


def person_key(name):
    """Comparison key for a person name; '' when nothing usable is left."""
    text = unicodedata.normalize("NFC", name or "")
    if not text.strip():
        return ""
    text = " ".join(fix_word(w) for w in text.split())
    text = _APOS_RE.sub("", to_latin(text)).lower()
    for old, new in _FOLDS:
        text = text.replace(old, new)
    text = _H_RE.sub("x", text)
    return " ".join(_NON_LETTER_RE.sub(" ", text).split())
