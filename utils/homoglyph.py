"""Look-alike Latin / Cyrillic letters typed inside the other script.

OAK announcements are typed by hand: "Aбдуллаев" starts with a Latin A,
"Бухoрoв" has Latin o's. To the eye the name is fine; to a comparison it is
a different string.

Pairs treated as the same letter (both cases):
    а/a  о/o  е/e  с/c  р/p  х/x  у/y  к/k  м/m  т/t
Deliberately NOT a pair: н/h, в/b, и/u, п/n — they look alike only in one
case or one typeface and are different sounds, so they are real letters of
the other script more often than typos.
"""
import re

_LATIN = "AaOoEeCcPpXxYyKkMmTt"
_CYRILLIC = "АаОоЕеСсРрХхУуКкМмТт"
LAT2CYR = str.maketrans(_LATIN, _CYRILLIC)
CYR2LAT = str.maketrans(_CYRILLIC, _LATIN)
# Lower-case halves, for callers that lower-case first (and for SQL translate()).
LATIN_LOWER = "aoecpxykmt"
CYRILLIC_LOWER = "аоесрхукмт"

_CYR_RE = re.compile(r"[Ѐ-ӿ]")
_LAT_RE = re.compile(r"[A-Za-z]")


def is_mixed(word):
    """True when one word holds both Latin and Cyrillic letters."""
    return bool(_CYR_RE.search(word or "")) and bool(_LAT_RE.search(word or ""))


def fix_word(word):
    """One word in one script: the minority script's look-alikes are replaced
    by the majority script's letters (a tie counts as Cyrillic). A word in a
    single script, and letters that are not look-alikes, are left alone."""
    cyr, lat = len(_CYR_RE.findall(word)), len(_LAT_RE.findall(word))
    if not cyr or not lat:
        return word
    return word.translate(LAT2CYR) if cyr >= lat else word.translate(CYR2LAT)


def fix_text(text):
    """fix_word() for every whitespace-separated word; spacing is preserved."""
    return re.sub(r"\S+", lambda m: fix_word(m.group(0)), text or "")
