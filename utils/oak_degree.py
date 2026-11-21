"""The degree (PhD / DSc) of an OAK defence announcement — one rule for every
ingest path (scraper.py, /api/oak/ingest, scripts/daily_scraper.py).

Only two sources are trusted:
  * the announcement title  — "…нинг фалсафа доктори (PhD) диссертацияси …"
  * the topic registration number — "B2025.2.PhD/Ped10153"

The announcement body is never read for the degree: it holds the council
code ("DSc.03/…") and the opponents' "(DSc)", which made 2 800+ rows wrong
before 2026-11 (audit). A degree sent by a client is not trusted either.
"""
import re

from utils.reg_number import reg_degree

# "…нинг докторлик диссертацияси" — the single-stage doctorate announced
# before the PhD/DSc system (2017). Stored as DSc and flagged eski_tizim.
_OLD_SYSTEM_RE = re.compile(r"докторлик диссертацияси|doktorlik dissertatsiyasi", re.IGNORECASE)
_PHD_RE = re.compile(r"фалсафа доктори|falsafa doktori|\bPhD\b", re.IGNORECASE)
# "Педагогика фанлари доктори (DSc)", "(DSс)" — the last letter may be Cyrillic "с".
_DSC_RE = re.compile(r"фан(?:лари)? доктори|fan(?:lari)? doktori|\bDS[cс]\b", re.IGNORECASE)
_COUNCIL_CODE_RE = re.compile(r"(?:DSc|PhD)\.\s?\d+\s?[/.]\s?\d\S*")


def is_old_system(title, reg_number=""):
    """True for a pre-2017 single-stage doctorate: the title says "докторлик
    диссертацияси" and neither the title nor the registration number names
    PhD or DSc. (A few 2021+ titles use the same words for a PhD/DSc defence;
    their number carries the degree, so they are not old-system.)"""
    t = title or ""
    return (bool(_OLD_SYSTEM_RE.search(t)) and not _PHD_RE.search(t)
            and not _DSC_RE.search(t) and not reg_degree(reg_number))


def degree_from_title(title):
    """'PhD' / 'DSc' / '' named in the announcement title."""
    # A council code is never a degree, even if a caller passes text that has one.
    t = _COUNCIL_CODE_RE.sub(" ", title or "")
    if _PHD_RE.search(t):
        return "PhD"
    if _DSC_RE.search(t):
        return "DSc"
    return ""


def resolve_degree(title, reg_number):
    """(degree, reason). reason is for the review queue:
      None          title and number agree, or only one of them has a degree
      'daraja_zid'  they disagree (the title's degree is returned)
      'daraja_yoq'  neither has one ('' is returned)
    """
    from_title = degree_from_title(title)
    from_number = reg_degree(reg_number)
    if from_title and from_number and from_title != from_number:
        return from_title, "daraja_zid"
    if from_title or from_number:
        return from_title or from_number, None
    if is_old_system(title, reg_number):
        return "DSc", None            # single-stage doctorate; flagged eski_tizim
    return "", "daraja_yoq"
