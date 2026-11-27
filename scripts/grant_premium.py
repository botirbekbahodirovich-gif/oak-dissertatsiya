"""Give one user a Premium term by hand (bank transfer, Telegram payment, support case).

Adds a dated row to user_entitlements — the term is added ON TOP of an
unexpired one, exactly like a paid order (blueprints/payments.grant_premium) —
and writes a 'manual' line to payments_log. Nothing else is touched: no
payments row, no users.is_premium.

  python scripts/grant_premium.py someone@example.com --plan month --note "Telegram orqali to'lov, 02.12"
  python scripts/grant_premium.py tg_123456 --plan week --note "..." --yes

Default is a dry run: it shows the account and the resulting expiry date and
writes nothing. --yes writes.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def find_user(cur, ident):
    """(id, username) for an e-mail or username; None if absent; raises on ambiguity."""
    ident = (ident or '').strip()
    if '@' in ident:
        cur.execute("SELECT id, username FROM users WHERE LOWER(email) = LOWER(%s)", (ident,))
    else:
        cur.execute("SELECT id, username FROM users WHERE LOWER(username) = LOWER(%s)", (ident,))
    rows = cur.fetchall()
    if len(rows) > 1:
        raise SystemExit(f"'{ident}' bo'yicha {len(rows)} ta hisob topildi — aniqroq ko'rsating")
    return (rows[0][0], rows[0][1]) if rows else None


def current_until(cur, user_id):
    cur.execute(
        "SELECT MAX(valid_until) FROM user_entitlements "
        "WHERE user_id = %s AND entitlement = 'premium' AND valid_until > NOW()", (user_id,))
    return cur.fetchone()[0]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("user", help="e-mail or username")
    parser.add_argument("--plan", required=True, choices=("week", "month", "year"))
    parser.add_argument("--note", required=True, help="why (kept in payments_log)")
    parser.add_argument("--yes", action="store_true", help="write (default is a dry run)")
    args = parser.parse_args(argv)
    if not args.note.strip():
        parser.error("--note bo'sh bo'lmasligi kerak")

    from blueprints import payments
    from data import get_connection
    days = payments.PRODUCTS[payments.PREMIUM_PLANS[args.plan]['product']]['days']

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            payments._ensure_schema(cur)
            user = find_user(cur, args.user)
            if user is None:
                print(f"topilmadi: '{args.user}' — foydalanuvchi avval saytga kirgan bo'lishi kerak")
                conn.rollback()
                return 1
            user_id, username = user
            before = current_until(cur, user_id)
            print(f"hisob: id={user_id} username={username}")
            print(f"hozirgi Premium: {before or 'yo`q'}")
            print(f"tarif: {args.plan} (+{days} kun"
                  f"{', amaldagi muddat ustiga' if before else ', hozirdan'})")
            if not args.yes:
                conn.rollback()
                print("DRY RUN — hech narsa yozilmadi. Yozish uchun: --yes")
                return 0
            until = payments.grant_premium(cur, user_id, args.plan)
            payments.log_manual_grant(cur, user_id, args.plan, until, args.note)
        conn.commit()
        print(f"YOZILDI: Premium {until} gacha; payments_log: manual")
        return 0
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
