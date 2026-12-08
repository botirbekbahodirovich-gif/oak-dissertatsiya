"""Anonymous log of site search queries (table search_log, migration 029).

    log_search('dissertation', 'raqamli iqtisodiyot', total)
    log_search('olim', 'Karimov', total)

Stored: query text, kind, result count, time. Never stored: user id, IP,
session — the log answers "what do people look for and what finds nothing",
not "who searched".

Logging must never break or slow a search: it runs after the results are
ready, on its own connection, and swallows every error (also the missing
table before migration 029 is applied).

The search boxes fire while the user types, so the same text arrives several
times in a row; a query is written at most once per REPEAT_WINDOW seconds
per kind.
"""
import hashlib
import logging

from extensions import cache

log = logging.getLogger(__name__)

KINDS = ("dissertation", "olim")
MIN_LENGTH = 2
MAX_LENGTH = 300
REPEAT_WINDOW = 120


def clean_query(query):
    """Whitespace-normalised query, or '' when it is not worth logging."""
    text = " ".join(str(query or "").split())
    return text[:MAX_LENGTH] if len(text) >= MIN_LENGTH else ""


def log_search(kind, query, result_count):
    """Record one search. Returns True when a row was written."""
    if kind not in KINDS:
        return False
    text = clean_query(query)
    if not text:
        return False
    try:
        key = "search_log:%s:%s" % (kind, hashlib.sha1(text.casefold().encode("utf-8")).hexdigest())
        if cache.get(key):
            return False
        cache.set(key, 1, timeout=REPEAT_WINDOW)
    except Exception:
        pass                      # no cache -> log anyway
    try:
        from data import get_connection
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO search_log (kind, query, result_count) VALUES (%s, %s, %s)",
                    (kind, text, max(0, int(result_count or 0))))
            conn.commit()
            return True
        finally:
            conn.close()
    except Exception:
        log.debug("search_log yozilmadi", exc_info=True)
        return False
