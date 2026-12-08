"""Scientific council code ("IK raqami") inside announcement text.

    DSc.07/2025.27.12.Yu.01.03        numbering after 2025-12-27
    PhD.03/30.05.2024.Ped.10.07       2019–2025
    DSc.03/30.12.2019.Fil/Ped.27.01   several fields
    DSc.03/2026.09.01.A.01.M          one number and an "M" suffix

Until 2026-11 the code was read with one pattern that had to be unbroken
and end in a digit. Hand-typed announcements break it in two ways, and both
made different councils share one stored code (2026-11 audit):

  * a space or a stray dot inside the code —
    "DSc.04/30.12.2019.Tib 30.02", "PhD.03/04.06.2020. Ped.113.01" — cut the
    code at the date: every council of that decree became "DSc.04/30.12.2019";
  * the "M" suffix — "…I.04.М рақамли" — was dropped.

find_council_code() reads the parts (type, number, date, field, one or two
numbers, optional M) with optional spaces between them and returns the code
without spaces. The suffix is always written as Latin "M" (the source uses
Latin M and Cyrillic М for the same councils). When the structured reading
does not give more than the old pattern, the old result is kept, so codes
that were stored correctly do not change.
"""
import re

_L = "A-Za-zА-Яа-яЎўҚқҒғҲҳ"
_OLD_RE = re.compile(r"(?:DSc|PhD)\.\d+/\d+\.\d+\.\d+[\.\w/]*\d+")
_STRUCT_RE = re.compile(
    r"(?P<type>DSc|PhD)\.(?P<nn>\d+)/(?P<date>\d+\.\d+\.\d+)"
    r"[\s.,]{0,3}(?P<field>[" + _L + r"]{1,6}(?:/[" + _L + r"]{1,6}){0,4})"
    r"[\s./]{0,3}(?P<n1>\d{1,3})(?:\.\s?(?P<n2>\d{1,2})(?!\d))?"
    r"(?:\.(?P<suffix>[MМ])(?![\w]))?")
# Pre-2019 form without "NN/" ("DSc.27.06.2017.Qx.13.01"): recognised in URLs
# and institution-like strings only; the scraper never stored it as a code.
_LOOSE_RE = re.compile(r"(?:DSc|PhD)\.[0-9/.]+\.?[" + _L + r"]{1,6}\.[0-9]+\.[0-9]+")


def _structured(m):
    code = "%s.%s/%s.%s.%s" % (m.group("type"), m.group("nn"), m.group("date"),
                               m.group("field"), m.group("n1"))
    if m.group("n2"):
        code += "." + m.group("n2")
    if m.group("suffix"):
        code += ".M"
    return code


def find_council_code(text, loose=False):
    """(start, end, code) of the first council code in `text`, or None.

    `loose` also accepts the pre-2019 form without "NN/"."""
    text = text or ""
    old = _OLD_RE.search(text)
    struct = _STRUCT_RE.search(text)
    if struct and (not old or struct.start() <= old.start()):
        code = _structured(struct)
        if not old or old.start() != struct.start() or len(code) > len(old.group(0)):
            return struct.start(), struct.end(), code
    if old:
        return old.start(), old.end(), old.group(0)
    if loose:
        m = _LOOSE_RE.search(text)
        if m:
            return m.start(), m.end(), m.group(0)
    return None


def extract_ik_code(text):
    """The first council code in `text` (spaces removed, "M" suffix kept); '' if none."""
    found = find_council_code(text)
    return found[2] if found else ""


def is_complete_code(code):
    """False for a code that stops at the decree date ("DSc.03/30.12.2019"):
    such a value names every council created by that decree, not one council."""
    m = re.match(r"(?:DSc|PhD)\.\d+/\d+\.\d+\.\d+(?P<rest>.*)$", code or "")
    return bool(m and re.search(r"\d", m.group("rest")))


def code_without_suffix(code):
    """The code as it was stored before the suffix was kept ("…I.04.M" -> "…I.04")."""
    return re.sub(r"\.[MМ]$", "", code or "")
