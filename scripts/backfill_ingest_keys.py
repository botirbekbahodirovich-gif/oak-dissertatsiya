"""Fill dissertations.name_key / reg_key for rows stored before migration 028.

The scraper links a new announcement to an earlier one by
(name_key, reg_key); rows inserted before 028 have neither, so until this
runs no earlier row can be found.

Only the two key columns are written, and only where they are NULL. `olim`
and `mavzu_raqami` are read, never changed.

  python scripts/backfill_ingest_keys.py            # dry-run: counts only
  python scripts/backfill_ingest_keys.py --yes      # write, 1000 rows per commit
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--yes", action="store_true", help="write (default is a dry run)")
    args = parser.parse_args(argv)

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
