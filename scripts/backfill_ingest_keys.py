"""Fill dissertations.name_key / reg_key for rows stored before migration 028.

The scraper links a new announcement to an earlier one by
(name_key, reg_key); rows inserted before 028 have neither, so until this
runs no earlier row can be found.

Only the two key columns are written, and only where they are NULL. `olim`
and `mavzu_raqami` are read, never changed.

  python scripts/backfill_ingest_keys.py            # dry-run: counts only
  python scripts/backfill_ingest_keys.py --yes      # write, 1000 rows per commit
  python scripts/backfill_ingest_keys.py --recompute [--yes]
        every row: rewrite the keys that differ from the current rule
        (after utils/person_key.py or utils/reg_number.py changes)
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from utils.person_key import person_key      # noqa: E402
from utils.reg_number import reg_key         # noqa: E402

BATCH = 1000


def plan(rows):
    """[(id, olim, mavzu_raqami)] -> [(name_key or None, reg_key or None, id)]."""
    return [(person_key(olim) or None, reg_key(number) or None, row_id)
            for row_id, olim, number in rows]


def recompute(write):
    from data import get_connection
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, olim, mavzu_raqami, name_key, reg_key FROM dissertations ORDER BY id")
            rows = cur.fetchall()
        changed = [(n, r, row_id) for (n, r, row_id), old in
                   zip(plan([row[:3] for row in rows]), rows)
                   if (n, r) != (old[3], old[4])]
        print(f"qatorlar: {len(rows)} | kaliti o'zgaradi: {len(changed)}")
        if not write:
            conn.rollback()
            print("DRY-RUN: hech narsa yozilmadi (--yes bilan yoziladi).")
            return 0
        for start in range(0, len(changed), BATCH):
            with conn.cursor() as cur:
                cur.executemany("UPDATE dissertations SET name_key = %s, reg_key = %s WHERE id = %s",
                                changed[start:start + BATCH])
            conn.commit()
        print(f"yozildi: {len(changed)} qator")
        return 0
    finally:
        conn.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--yes", action="store_true", help="write (default is a dry run)")
    parser.add_argument("--recompute", action="store_true",
                        help="check every row and rewrite keys that differ from the current rule")
    args = parser.parse_args(argv)
    if args.recompute:
        return recompute(args.yes)

    from data import get_connection
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id, olim, mavzu_raqami FROM dissertations "
                        "WHERE name_key IS NULL AND reg_key IS NULL ORDER BY id")
            updates = plan(cur.fetchall())
        with_name = sum(1 for n, _, _ in updates if n)
        with_number = sum(1 for _, r, _ in updates if r)
        both = sum(1 for n, r, _ in updates if n and r)
        print(f"kalitsiz qatorlar: {len(updates)} | ism kaliti: {with_name} | "
              f"raqam kaliti: {with_number} | ikkalasi: {both}")
        if not args.yes:
            conn.rollback()
            print("DRY-RUN: hech narsa yozilmadi (--yes bilan yoziladi).")
            return 0
        done = 0
        for start in range(0, len(updates), BATCH):
            chunk = [u for u in updates[start:start + BATCH] if u[0] or u[1]]
            with conn.cursor() as cur:
                cur.executemany(
                    "UPDATE dissertations SET name_key = %s, reg_key = %s "
                    "WHERE id = %s AND name_key IS NULL AND reg_key IS NULL", chunk)
            conn.commit()
            done += len(chunk)
        print(f"yozildi: {done} qator")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
