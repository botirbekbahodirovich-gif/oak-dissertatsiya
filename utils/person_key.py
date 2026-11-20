"""Script-independent comparison key for a person's name.

    person_key("Мехмоналиев Улуғбек Эркинжон ўғли")
        == person_key("Mexmonaliyev Ulug‘bek Erkinjon o‘g‘li")
        == "mexmonaliev ulugbek erkinjon ogli"

Used by the OAK ingest (scraper.py) to recognise the same person announced
twice. It is a KEY, never a display form: the stored `olim` text is not
changed. Two names get the same key when they differ only by

  * script (Uzbek Cyrillic / Latin) and look-alike letters inside a word,
  * the apostrophe character (' ’ ‘ ʻ ʼ ` ´) or its absence,
  * ё / е / йо / ye / yo spelling, х / ҳ / kh, дж / ж, ц / с,
  * case, spacing, punctuation.

Word order is kept ("Каримов Анвар" != "Анвар Каримов"), and initials are
kept as written, so the key never merges a full name with an abbreviated one.
"""
import re
import unicodedata

from data_quality.normalizers import to_latin

_APOS = "'’‘ʻʼ`´ʹ′"
_APOS_RE = re.compile("[" + re.escape(_APOS) + "]")
_CYR_RE = re.compile(r"[Ѐ-ӿ]")
_LAT_RE = re.compile(r"[A-Za-z]")
# Latin letters typed inside a Cyrillic word ("Aбдуллаев") and the reverse.
_LAT2CYR = str.maketrans("AaBCcEeHKMOoPpTXxYy", "АаВСсЕеНКМОоРрТХхУу")
_CYR2LAT = str.maketrans("АаВСсЕеНКМОоРрТХхУу", "AaBCcEeHKMOoPpTXxYy")
# Applied in order, after transliteration and lower-casing.
_FOLDS = (
    ("yo", "e"), ("ye", "e"),      # ё / е / йо:  Бахтиёр = Бахтиер = Baxtiyor
    ("ts", "s"),                   # ц:           Турсунов / Tsoy stay stable
    ("kh", "x"), ("h", "x"),       # х / ҳ:       Раҳмонов = Рахмонов = Rahmonov
    ("dj", "j"),                   # дж / ж:      Джураев = Жураев
    ("iy", "i"), ("yy", "y"),
)
_NON_LETTER_RE = re.compile(r"[^a-z]+")


def _fix_mixed_script(word):
    cyr, lat = len(_CYR_RE.findall(word)), len(_LAT_RE.findall(word))
    if cyr and lat:
        return word.translate(_LAT2CYR) if cyr >= lat else word.translate(_CYR2LAT)
    return word


def person_key(name):
    """Comparison key for a person name; '' when nothing usable is left."""
    text = unicodedata.normalize("NFC", name or "")
    if not text.strip():
        return ""
    text = " ".join(_fix_mixed_script(w) for w in text.split())
    text = _APOS_RE.sub("", to_latin(text)).lower()
    for old, new in _FOLDS:
        text = text.replace(old, new)
    return " ".join(_NON_LETTER_RE.sub(" ", text).split())
