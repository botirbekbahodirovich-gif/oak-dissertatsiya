"""Retention for the visit and search logs. Dry-run unless --yes.

  page_visits         rows older than --visits-months (default 12) are deleted;
                      in rows older than --ip-days (default 30) the IP address
                      is shortened: IPv4 to /24 ("84.54.71.203" -> "84.54.71.0"),
                      IPv6 to /48. Recent rows keep the full address — the
                      admin "block this visitor" action works on those.
  search_log          rows older than --search-months (default 24) are deleted.
  topic_analysis_log  untouched unless --topic-months N is given; then rows
                      older than N months are deleted (the user's own history
                      and the monthly limit only read recent rows).

  python scripts/log_retention.py                 # counts only, writes nothing
  python scripts/log_retention.py --yes           # apply
  python scripts/log_retention.py --topic-months 24 --yes

Each step is one transaction; a missing table is reported and skipped.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

IPV4 = r"^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$"
# Shortened form of an address (text column): IPv4 last octet -> 0, IPv6 -> first three groups.
SHORT_IP_SQL = (
    "CASE WHEN ip_address ~ '" + IPV4 + "' "
    "THEN regexp_replace(ip_address, '\\.[0-9]{1,3}$', '.0') "
    "WHEN ip_address LIKE '%%:%%' "
    "THEN split_part(ip_address, ':', 1) || ':' || split_part(ip_address, ':', 2) || ':' "
    "|| split_part(ip_address, ':', 3) || '::' "
    "ELSE ip_address END")


def steps(args):
    """[(label, count_sql, write_sql, params)] in execution order."""
    out = [
        ("page_visits: %d oydan eski qatorlar o'chiriladi" % args.visits_months,
         "SELECT COUNT(*) FROM page_visits WHERE visited_at < NOW() - make_interval(months => %s)",
         "DELETE FROM page_visits WHERE visited_at < NOW() - make_interval(months => %s)",
         (args.visits_months,)),
        ("page_visits: %d kundan eski qatorlarda IP qisqartiriladi" % args.ip_days,
         "SELECT COUNT(*) FROM page_visits WHERE visited_at < NOW() - make_interval(days => %s) "
         "AND ip_address IS NOT NULL AND ip_address <> " + SHORT_IP_SQL,
         "UPDATE page_visits SET ip_address = " + SHORT_IP_SQL + " "
         "WHERE visited_at < NOW() - make_interval(days => %s) "
         "AND ip_address IS NOT NULL AND ip_address <> " + SHORT_IP_SQL,
         (args.ip_days,)),
        ("search_log: %d oydan eski qatorlar o'chiriladi" % args.search_months,
         "SELECT COUNT(*) FROM search_log WHERE created_at < NOW() - make_interval(months => %s)",
         "DELETE FROM search_log WHERE created_at < NOW() - make_interval(months => %s)",
         (args.search_months,)),
    ]
    if args.topic_months:
        out.append((
            "topic_analysis_log: %d oydan eski qatorlar o'chiriladi" % args.topic_months,
            "SELECT COUNT(*) FROM topic_analysis_log WHERE created_at < NOW() - make_interval(months => %s)",
            "DELETE FROM topic_analysis_log WHERE created_at < NOW() - make_interval(months => %s)",
            (args.topic_months,)))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--yes", action="store_true", help="write (default is a dry run)")
    parser.add_argument("--visits-months", type=int, default=12)
    parser.add_argument("--ip-days", type=int, default=30)
    parser.add_argument("--search-months", type=int, default=24)
    parser.add_argument("--topic-months", type=int, default=0,
                        help="0 (default) leaves topic_analysis_log untouched")
    args = parser.parse_args(argv)
    if min(args.visits_months, args.ip_days, args.search_months) < 1 or args.topic_months < 0:
        parser.error("muddatlar musbat bo'lishi kerak")

    from data import get_connection
    conn = get_connection()
    try:
        for label, count_sql, write_sql, params in steps(args):
            try:
                with conn.cursor() as cur:
                    cur.execute(count_sql, params)
                    n = cur.fetchone()[0]
                    if args.yes and n:
                        cur.execute(write_sql, params)
                conn.commit()
                print("%s: %d ta%s" % (label, n, "" if args.yes else " (dry-run)"))
            except Exception as exc:
                conn.rollback()
                print("%s: o'tkazildi (%s)" % (label, str(exc).strip().splitlines()[0]))
        if not args.yes:
            print("DRY-RUN: hech narsa yozilmadi (--yes bilan bajariladi).")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
