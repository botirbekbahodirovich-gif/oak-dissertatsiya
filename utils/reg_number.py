"""OAK topic registration number ("ro'yxat raqami", dissertations.mavzu_raqami).

    B2025.2.PhD/Ped10153   ->  year 2025, period 2, degree PhD, field Ped, seq 10153

The sequence number grows per (degree, field) across years, so
`reg_key` = "PhD/Ped10153" identifies the registered topic; year and period
are left out because OAK re-issues the same number with a newer year.
The number alone does NOT identify a dissertation: the source repeats one
number for different people, so callers pair it with utils.person_key.

Spellings seen in the source and accepted here: Cyrillic look-alike letters
(В2025, Т928), Cyrillic field codes (Пед, Иқт), "ПҳД"/"ДСс", a leading "№" or
"и:", spaces, "PhD./Iqt", "Ped.1857".
"""
import re

from data_quality.normalizers import to_latin

# Cyrillic letters that are typed instead of the Latin look-alike.
_HOMOGLYPHS = str.maketrans("АВЕКМНОРСТХаеорсхБб", "ABEKMHOPCTXaeopcxBb")
_REG_RE = re.compile(
    r"([A-Za-z])\s*[-.]?\s*((?:19|20)\d{2})\s*[.,/]\s*(\d)\s*[.,/]?\s*\.?\s*"
    r"(PhD|DSc)\s*[/\\.]*\s*([A-Za-z]{1,6})\s*[.\-]?\s*(\d{1,5})")


def parse_reg_number(raw):
    """{'year', 'period', 'degree', 'field', 'seq'} or None when not parseable."""
    text = (raw or "").strip()
    if not text:
        return None
    text = to_latin(text.translate(_HOMOGLYPHS))
    text = re.sub(r"['ʻʼ‘’`]", "", text)
    text = re.sub(r"P[hH][dD]", "PhD", text)
    text = re.sub(r"D[sS][cCsS]", "DSc", text)
    m = _REG_RE.search(text)
    if not m:
        return None
    return {"year": int(m.group(2)), "period": int(m.group(3)), "degree": m.group(4),
            "field": m.group(5).capitalize(), "seq": int(m.group(6))}


def reg_key(raw):
    """'PhD/Ped10153' or '' — the part of the number that identifies the topic."""
    reg = parse_reg_number(raw)
    return "%s/%s%d" % (reg["degree"], reg["field"], reg["seq"]) if reg else ""


def reg_degree(raw):
    """'PhD' / 'DSc' / '' — the degree written inside the registration number."""
    reg = parse_reg_number(raw)
    return reg["degree"] if reg else ""
