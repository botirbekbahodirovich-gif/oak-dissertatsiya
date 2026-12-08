"""Demo Premium for the jury: up to 5 accounts, valid until a fixed date.

The site has no password sign-in for the main account (Google and Telegram
only), so a demo account is a Google e-mail that gets Premium attached in
advance: the first Google sign-in with that address lands on a ready Premium
account. Each address gets

  * a users row if it has none yet (same shape the Google sign-in creates;
    no password is set or printed), and
  * one Premium row in user_entitlements ending on --until at 23:59:59,
    plus a 'manual' line in payments_log (note "demo").

  python scripts/create_demo_premium.py a@gmail.com b@gmail.com c@gmail.com d@gmail.com e@gmail.com
  python scripts/create_demo_premium.py a@gmail.com ... --yes
  python scripts/create_demo_premium.py a@gmail.com ... --remove --yes   # take the demo Premium back

Default is a dry run. --yes writes. Running it twice does not add a second
row. --remove deletes only the demo Premium rows written by this script (same
end date, not tied to a payment); the accounts themselves are kept.
"""
import argparse
import datetime
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DEFAULT_UNTIL = "2026-12-31"
MAX_ACCOUNTS = 5
PLAN = "month"          # 30 full analyses per calendar month
NOTE = "demo"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _until(day):
    d = datetime.date.fromisoformat(day)
    return datetime.datetime(d.year, d.month, d.day, 23, 59, 59)


def _unique_username(cur, base):
    base = (base or "").strip()[:60] or "user"
    cand, i = base, 0
    while True:
        cur.execute("SELECT 1 FROM users WHERE username = %s", (cand,))
        if not cur.fetchone():
            return cand
        i += 1
        cand = base[:55] + str(i)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("emails", nargs="+", help="Google e-mail addresses of the demo accounts")
    parser.add_argument("--until", default=DEFAULT_UNTIL, help="last day, YYYY-MM-DD (default %(default)s)")
    parser.add_argument("--remove", action="store_true", help="delete the demo Premium rows instead")
    parser.add_argument("--yes", action="store_true", help="write (default is a dry run)")
    args = parser.parse_args(argv)

    emails = []
    for e in args.emails:
        e = e.strip().lower()
        if not _EMAIL.match(e):
            parser.error(f"e-mail emas: {e}")
        if e not in emails:
            emails.append(e)
    if len(emails) > MAX_ACCOUNTS:
        parser.error(f"ko'pi bilan {MAX_ACCOUNTS} ta manzil")
    until = _until(args.until)
    if not args.remove and until <= datetime.datetime.now():
        parser.error("--until o'tmishda")

    from blueprints import payments
    from data import get_connection

    conn = get_connection()
    done = 0
    try:
        with conn.cursor() as cur:
            payments._ensure_schema(cur)
            for email in emails:
                cur.execute("SELECT id FROM users WHERE LOWER(email) = %s", (email,))
                row = cur.fetchone()
                user_id = row[0] if row else None
                if args.remove:
                    if user_id is None:
                        print(f"{email}: hisob yo'q — o'tkazib yuborildi")
                        continue
                    cur.execute(
                        "SELECT COUNT(*) FROM user_entitlements WHERE user_id = %s "
                        "AND entitlement = 'premium' AND source_payment_id IS NULL "
                        "AND valid_until = %s", (user_id, until))
                    n = cur.fetchone()[0]
                    if args.yes and n:
                        cur.execute(
                            "DELETE FROM user_entitlements WHERE user_id = %s "
                            "AND entitlement = 'premium' AND source_payment_id IS NULL "
                            "AND valid_until = %s", (user_id, until))
                    print(f"{email}: id={user_id}, demo Premium qatorlari: {n}")
                    done += n
                    continue
                have = None
                if user_id is not None:
                    cur.execute(
                        "SELECT MAX(valid_until) FROM user_entitlements WHERE user_id = %s "
                        "AND entitlement = 'premium' AND valid_until > NOW()", (user_id,))
                    have = cur.fetchone()[0]
                    if have and have >= until:
                        print(f"{email}: id={user_id} (mavjud hisob), Premium allaqachon "
                              f"{have} gacha — o'zgarmaydi")
                        continue
                state = "mavjud hisob" if user_id is not None else "yangi hisob"
                done += 1
                if not args.yes:
                    # Dry run: no INSERT at all (a rolled-back INSERT would still
                    # use up a users.id sequence value).
                    print(f"{email}: {state}"
                          f"{f' id={user_id}' if user_id is not None else ''}, "
                          f"Premium {until} gacha qo'yiladi")
                    continue
                if user_id is None:
                    username = _unique_username(cur, email.split("@")[0])
                    cur.execute(
                        "INSERT INTO users (username, email, password_hash) VALUES (%s, %s, %s) "
                        "RETURNING id", (username, email, "google_oauth"))
                    user_id = cur.fetchone()[0]
                got = payments.grant_premium(cur, user_id, PLAN, until=until)
                payments.log_manual_grant(cur, user_id, PLAN, got, NOTE)
                print(f"{email}: id={user_id} ({state}), Premium {got} gacha")
        if args.yes:
            conn.commit()
            print(f"YOZILDI: {done} ta o'zgarish.")
        else:
            conn.rollback()
            print(f"DRY RUN — hech narsa yozilmadi ({done} ta o'zgarish bo'lar edi). Yozish uchun: --yes")
        return 0
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
