"""Flag pre-2017 single-stage doctorates (dissertations.eski_tizim, migration 030).

The announcement title ("…нинг докторлик диссертацияси …") is not stored in
the database, so the rows are named by oak_id in data/oak_eski_tizim_ids.txt
(built from the OAK titles with utils.oak_degree.is_old_system_title).

Only eski_tizim is written, only from FALSE to TRUE. `daraja` is not touched
here — degree corrections go through the fix log (sprint 2).

  python scripts/backfill_eski_tizim.py            # dry-run: counts only
  python scripts/backfill_eski_tizim.py --yes      # write
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
IDS_FILE = os.path.join(ROOT, "data", "oak_eski_tizim_ids.txt")


def load_ids(path=IDS_FILE):
    with open(path, encoding="utf-8") as fh:
        return sorted({line.strip() for line in fh if line.strip() and not line.startswith("#")},
                      key=int)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--yes", action="store_true", help="write (default is a dry run)")
    args = parser.parse_args(argv)
    ids = load_ids()

    from data import get_connection
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*), COUNT(*) FILTER (WHERE eski_tizim), "
                "COUNT(*) FILTER (WHERE NOT eski_tizim AND UPPER(TRIM(COALESCE(daraja, ''))) = 'DSC'), "
                "COUNT(*) FILTER (WHERE NOT eski_tizim AND UPPER(TRIM(COALESCE(daraja, ''))) <> 'DSC') "
                "FROM dissertations WHERE oak_id::text = ANY(%s)", (ids,))
            found, already, dsc, other = cur.fetchone()
            print(f"ro'yxatda: {len(ids)} | bazada topildi: {found} | allaqachon belgilangan: {already} | "
                  f"belgilanadi: {dsc + other} (daraja DSc: {dsc}, boshqa/bo'sh: {other})")
            if not args.yes:
                conn.rollback()
                print("DRY-RUN: hech narsa yozilmadi (--yes bilan yoziladi).")
                return 0
            cur.execute("UPDATE dissertations SET eski_tizim = TRUE "
                        "WHERE oak_id::text = ANY(%s) AND NOT eski_tizim", (ids,))
            print(f"yozildi: {cur.rowcount} qator")
        conn.commit()
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
