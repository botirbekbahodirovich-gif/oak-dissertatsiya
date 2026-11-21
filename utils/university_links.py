"""Which institution names have a real /university/<name> page.

Before this module every institution-like string was linked, and the route
fell back to `LOWER(muassasa) LIKE '%term%'`: any text — a council line such
as "Тошкент давлат юридик университети, DSc.07/2025.27.12.Yu.01.03", a
misspelt name — produced a page that looked like an institution profile
(2 088 such strings on prod, 2026-11 audit).

A name has a real page when it is
  * a row of institution_map (raw variant or canonical name), or
  * an old name in institution_renames (the route 301s it), or
  * the exact name of a `universities` row.

Everything else is plain text in templates (`uni_link` filter), and an old
URL for it is answered by legacy_target(): 301 when it resolves exactly to a
council or an institution, otherwise the route returns 410.
"""
import re
from urllib.parse import quote

from extensions import cache
from utils.council_code import code_without_suffix, find_council_code, is_complete_code

_CACHE_KEY = "university_known_names_v1"
_CACHE_TTL = 600

_TAIL_WORDS_RE = re.compile(r"\s*(?:рақамли|raqamli|ҳузуридаги|хузуридаги|huzuridagi)$", re.I)


def _load_known_names():
    """(exact names, lower-cased `universities` names) or None when the
    database cannot be read."""
    from data import get_connection
    try:
        conn = get_connection()
    except Exception:
        return None
    exact, lower = set(), set()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT cyrillic_name, canonical_name FROM institution_map")
            for raw, canonical in cur.fetchall():
                for value in (raw, canonical):
                    if value and value.strip():
                        exact.add(value.strip())
            for sql, target in (("SELECT old_name FROM institution_renames", exact),
                                ("SELECT name FROM universities", lower)):
                try:
                    cur.execute("SAVEPOINT _known_names")
                    cur.execute(sql)
                    for (value,) in cur.fetchall():
                        if value and value.strip():
                            target.add(value.strip() if target is exact else value.strip().lower())
                    cur.execute("RELEASE SAVEPOINT _known_names")
                except Exception:
                    cur.execute("ROLLBACK TO SAVEPOINT _known_names")
        return frozenset(exact), frozenset(lower)
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def known_names():
    cached = cache.get(_CACHE_KEY)
    if cached is not None:
        return cached or None
    names = _load_known_names()
    # A failed load is cached briefly as "unknown" (falsy) so a database
    # outage does not add one query per rendered name.
    cache.set(_CACHE_KEY, names or (), timeout=_CACHE_TTL if names else 30)
    return names


def has_page(name):
    """True when /university/<name> is a real page. Fails open: when the name
    lists cannot be loaded every name is linked, as before."""
    value = (name or "").strip()
    if not value:
        return False
    names = known_names()
    if not names:
        return True
    exact, lower = names
    return value in exact or value.lower() in lower


def has_page_in_db(cur, term):
    """The same test against the live tables, for the route itself.
    True / False, or None when it cannot be decided (caller keeps old behaviour)."""
    try:
        cur.execute("SAVEPOINT _uni_has_page")
        cur.execute("SELECT 1 FROM institution_map "
                    "WHERE COALESCE(canonical_name, cyrillic_name) = %s OR cyrillic_name = %s "
                    "LIMIT 1", (term, term))
        found = cur.fetchone() is not None
        if not found:
            cur.execute("SELECT 1 FROM universities WHERE LOWER(name) = LOWER(%s) LIMIT 1", (term,))
            found = cur.fetchone() is not None
        cur.execute("RELEASE SAVEPOINT _uni_has_page")
        return found
    except Exception:
        try:
            cur.execute("ROLLBACK TO SAVEPOINT _uni_has_page")
        except Exception:
            pass
        return None


def split_council_text(term):
    """("institution part", "council code" or "") of a council line.

    The institution part is the text before the code with the fixed tail
    words removed ("… ҳузуридаги", "… рақамли"). Without a code nothing is
    cut at a comma: "A университети, B институти" names two institutions
    and must not be read as the first one."""
    text = " ".join((term or "").split())
    found = find_council_code(text, loose=True)
    code = found[2] if found else ""
    name = text[:found[0]] if found else text
    for _ in range(2):          # "… ҳузуридаги. рақамли"
        name = _TAIL_WORDS_RE.sub("", name.strip(" ,;.–—-")).strip(" ,;.–—-")
    return name, code


def legacy_target(cur, term):
    """Where an old non-page URL should 301 to, or None (-> 410).

    Exact matches only:
      1. the council code is one we have dissertations for -> /councils/<code>
      2. the text before the code / first comma is an institution_map name
         -> /university/<canonical>
    """
    name, code = split_council_text(term)
    # A code with the "M" suffix may still be stored without it (rows ingested
    # before the suffix was kept) — the same council. A code is never looked
    # up by a shorter prefix: that would land on a page that mixes councils.
    for candidate in dict.fromkeys((code, code_without_suffix(code))):
        if not candidate or not is_complete_code(candidate):
            continue
        cur.execute("SELECT 1 FROM dissertations "
                    "WHERE TRIM(COALESCE(ilmiy_kengash_raqami, '')) = %s LIMIT 1", (candidate,))
        if cur.fetchone():
            return "/councils/" + quote(candidate, safe="/")
    if name and name != (term or "").strip():
        cur.execute("SELECT COALESCE(canonical_name, cyrillic_name) FROM institution_map "
                    "WHERE (cyrillic_name = %s OR canonical_name = %s) AND is_active = TRUE "
                    "LIMIT 1", (name, name))
        row = cur.fetchone()
        if row and row[0]:
            return "/university/" + quote(row[0], safe="")
    return None
