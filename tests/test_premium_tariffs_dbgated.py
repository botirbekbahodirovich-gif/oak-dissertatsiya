# -*- coding: utf-8 -*-
"""Premium tariflari — haqiqiy Postgres ustidagi to'lov simulyatsiyasi.

TEST_DATABASE_URL sozlanmagan bo'lsa O'TKAZIB YUBORILADI. U lokal vaqtinchalik
yoki staging bazani ko'rsatishi shart — HECH QACHON productionni emas
(test_articles_dbgated.py bilan bir xil siyosat). Bazada sayt sxemasi (users,
dissertations, ...) bo'lishi kerak; to'lov jadvallari bo'lmasa o'zi yaratiladi.

ATMOS kalitlari kerak emas: to'lov kodning o'z simulyatsiya rejimi
(ATMOS_TEST_MODE, kalitlarsiz) orqali o'tadi — /api/pay/create soxta
"test-<id>" tranzaksiya ochadi, /api/pay/atmos/callback uni "to'laydi".
Qalbaki kursor tekshira olmaydigan narsalar shu yerda: muddat hisobi, ustiga
qo'shish, muddat o'tgach Premium o'chishi, takroriy callback, kreditlar,
tarif limiti.

    TEST_DATABASE_URL=postgresql://…/premsim \
        python -m pytest tests/test_premium_tariffs_dbgated.py -v
"""
import datetime
import io
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SESSION_SECRET", "premium-dbgated-test-secret")

TEST_DB = os.environ.get("TEST_DATABASE_URL")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREFIX = "zz-prem-test-"
MINUTE = datetime.timedelta(minutes=1)


@unittest.skipUnless(TEST_DB, "TEST_DATABASE_URL sozlanmagan (lokal yoki staging baza)")
class PremiumDbCase(unittest.TestCase):
    test_mode = True

    @classmethod
    def setUpClass(cls):
        import psycopg2
        cls.psycopg2 = psycopg2
        with io.open(os.path.join(ROOT, "migrations", "031_user_entitlements_plan.sql"),
                     encoding="utf-8") as fh:
            cls.migration = fh.read()
        import app  # noqa: F401 — blueprint'lar app orqali yuklanadi (aylanma import)
        from blueprints import payments, topic_analysis
        conn = cls.connect()
        with conn.cursor() as cur:
            payments._schema_ready = False
            payments._ensure_schema(cur)
            topic_analysis._schema_ready = False
            topic_analysis._ensure_schema(cur)
        conn.commit()
        conn.close()

    @classmethod
    def connect(cls):
        return cls.psycopg2.connect(TEST_DB)

    def setUp(self):
        from app import User, app
        import app as app_module
        from blueprints import payments, topic_analysis
        self.app, self.payments, self.topic = app, payments, topic_analysis
        self._cleanup_rows()
        # Bog'lanmagan jurnal qatorlari (callback, manual, callback_disabled) to'lovga
        # ulanmagan — ularni test boshidagi oxirgi id bo'yicha tozalaymiz.
        self._log_base = self.q("SELECT COALESCE(MAX(id), 0) FROM payments_log")[0][0]
        self.addCleanup(self._cleanup_rows)
        for target, name, value in (
                (payments, "get_connection", self.connect),
                (topic_analysis, "get_connection", self.connect),
                (payments, "ATMOS_CONSUMER_KEY", ""), (payments, "ATMOS_CONSUMER_SECRET", ""),
                (payments, "ATMOS_STORE_ID", ""), (payments, "ATMOS_API_KEY", ""),
                (payments, "ATMOS_TEST_MODE", self.test_mode),
                (app.login_manager, "_user_callback",
                 lambda uid: User(int(uid), PREFIX + "user", PREFIX + "user@test.invalid"))):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        payments._cb_hits.clear()
        payments._status_checked.clear()
        reset = lambda: app_module.cache.delete("rate_limit:127.0.0.1")  # noqa: E731
        reset()
        self.addCleanup(reset)
        old_csrf = app.config.get("WTF_CSRF_ENABLED", True)
        app.config["WTF_CSRF_ENABLED"] = False
        self.addCleanup(app.config.__setitem__, "WTF_CSRF_ENABLED", old_csrf)
        self.uid = self.make_user("user")
        self.client = app.test_client()
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(self.uid)
            sess["_fresh"] = True

    # ── yordamchilar ────────────────────────────────────────────────────────
    def q(self, sql, params=(), fetch=True):
        conn = self.connect()
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall() if fetch and cur.description else None
            conn.commit()
            return rows
        finally:
            conn.close()

    def _cleanup_rows(self):
        like = PREFIX + "%"
        base = getattr(self, "_log_base", None)
        if base is not None:
            self.q("DELETE FROM payments_log WHERE id > %s", (base,), fetch=False)
        ids = "(SELECT id FROM users WHERE username LIKE %s)"
        for sql in (
                f"DELETE FROM payments_log WHERE payment_id IN (SELECT id FROM payments WHERE user_id IN {ids})",
                f"DELETE FROM payments_log WHERE event = 'manual' AND raw LIKE '%%{PREFIX}%%' AND %s <> ''",
                f"DELETE FROM user_entitlements WHERE user_id IN {ids}",
                f"DELETE FROM payments WHERE user_id IN {ids}",
                f"DELETE FROM topic_analysis_log WHERE user_id IN {ids}",
                "DELETE FROM users WHERE username LIKE %s"):
            self.q(sql, (like,), fetch=False)

    def make_user(self, name):
        return self.q("INSERT INTO users (username, email, password_hash) VALUES (%s, %s, 'x') "
                      "RETURNING id", (PREFIX + name, PREFIX + name + "@test.invalid"))[0][0]

    def buy(self, code):
        r = self.client.post("/api/pay/create", json={"product_code": code})
        self.assertEqual(r.status_code, 200, msg=r.get_data(as_text=True)[:200])
        return r.get_json()["payment_id"]

    def callback(self, payment_id, amount):
        return self.client.post("/api/pay/atmos/callback", json={
            "store_id": "", "transaction_id": f"test-{payment_id}",
            "invoice": str(payment_id), "amount": str(amount), "sign": ""})

    def pay(self, code):
        pid = self.buy(code)
        r = self.callback(pid, self.payments.PRICES[code])
        self.assertEqual(r.get_json()["status"], 1)
        return pid

    def premium_rows(self):
        return self.q("SELECT plan, valid_until, source_payment_id FROM user_entitlements "
                      "WHERE user_id = %s AND entitlement = 'premium' ORDER BY id", (self.uid,))

    def now(self):
        return self.q("SELECT NOW()::timestamp")[0][0]


class TariffPurchaseTests(PremiumDbCase):
    def test_each_tariff_costs_and_lasts_what_the_table_says(self):
        for code, som, days, plan in (("premium_week", 15_000, 7, "week"),
                                      ("premium_month", 49_000, 30, "month"),
                                      ("premium_year", 249_000, 365, "year")):
            with self.subTest(code=code):
                self._cleanup_rows()
                self.uid = self.make_user("user")
                with self.client.session_transaction() as sess:
                    sess["_user_id"] = str(self.uid)
                pid = self.pay(code)
                amount, status = self.q("SELECT amount, status FROM payments WHERE id = %s", (pid,))[0]
                self.assertEqual((amount, status), (som * 100, "paid"))
                (got_plan, until, source), = self.premium_rows()
                self.assertEqual((got_plan, source), (plan, pid))
                self.assertLess(abs(until - (self.now() + datetime.timedelta(days=days))), MINUTE)
                self.assertEqual(self.payments.premium_plan(self.uid), plan)
                self.assertTrue(self.payments.user_has_premium(self.uid))
                flag = self.q("SELECT COALESCE(is_premium, FALSE) FROM users WHERE id = %s", (self.uid,))[0][0]
                self.assertFalse(flag, "users.is_premium endi yozilmasligi kerak")
                events = [e for (e,) in self.q("SELECT event FROM payments_log WHERE payment_id = %s", (pid,))]
                self.assertIn("paid_simulated", events)

    def test_second_term_is_added_on_top(self):
        self.pay("premium_week")
        self.pay("premium_month")
        rows = self.premium_rows()
        self.assertEqual([r[0] for r in rows], ["week", "month"])
        self.assertLess(abs(rows[1][1] - (self.now() + datetime.timedelta(days=37))), MINUTE)
        # hozir amalda bo'lgan tarif — birinchi tugaydigani
        self.assertEqual(self.payments.premium_plan(self.uid), "week")

    def test_expired_term_gives_nothing_even_if_the_old_flag_is_set(self):
        self.pay("premium_month")
        self.q("UPDATE user_entitlements SET valid_until = NOW() - INTERVAL '1 second' "
               "WHERE user_id = %s", (self.uid,), fetch=False)
        self.q("UPDATE users SET is_premium = TRUE WHERE id = %s", (self.uid,), fetch=False)
        self.assertFalse(self.payments.user_has_premium(self.uid))
        self.assertIsNone(self.payments.premium_plan(self.uid))
        # Konstruktor: ikkinchi loyiha endi bepul limitga tushadi (paywall obyekti qaytadi)
        html = self.client.get("/premium").get_data(as_text=True)
        self.assertNotIn("Sizda Premium faol", html)

    def test_new_payment_after_expiry_starts_from_now(self):
        self.pay("premium_week")
        self.q("UPDATE user_entitlements SET valid_until = NOW() - INTERVAL '3 days' "
               "WHERE user_id = %s", (self.uid,), fetch=False)
        self.pay("premium_week")
        until = self.premium_rows()[-1][1]
        self.assertLess(abs(until - (self.now() + datetime.timedelta(days=7))), MINUTE)

    def test_duplicate_callback_does_not_grant_twice(self):
        pid = self.pay("premium_week")
        again = self.callback(pid, 1_500_000)
        self.assertEqual(again.get_json()["status"], 1)
        self.assertEqual(len(self.premium_rows()), 1)

    def test_wrong_amount_is_refused(self):
        pid = self.buy("premium_month")
        r = self.callback(pid, 2_900_000)          # eski oylik narx
        self.assertEqual(r.get_json()["status"], 0)
        self.assertEqual(self.premium_rows(), [])
        self.assertEqual(self.q("SELECT status FROM payments WHERE id = %s", (pid,))[0][0], "pending")

    def test_csv_export_is_not_for_sale(self):
        r = self.client.post("/api/pay/create", json={"product_code": "csv_export_1"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.q("SELECT COUNT(*) FROM payments WHERE user_id = %s", (self.uid,))[0][0], 0)

    def test_refund_removes_the_term_it_paid_for(self):
        pid = self.pay("premium_week")
        conn = self.connect()
        with conn.cursor() as cur:
            self.assertTrue(self.payments._revoke_entitlement(
                cur, {"id": pid, "user_id": self.uid, "product_code": "premium_week"}))
        conn.commit()
        conn.close()
        self.assertFalse(self.payments.user_has_premium(self.uid))

    def test_status_poll_does_not_pay_a_simulated_transaction(self):
        pid = self.buy("premium_week")
        self.assertEqual(self.client.get(f"/api/pay/status/{pid}").get_json(), {"status": "pending"})
        self.assertEqual(self.premium_rows(), [])


class CreditTests(PremiumDbCase):
    def test_single_analysis_credit_is_bought_and_spent_once(self):
        pid = self.pay("topic_analysis_1")
        self.assertEqual(self.q("SELECT amount FROM payments WHERE id = %s", (pid,))[0][0], 1_000_000)
        self.assertEqual(self.payments.credits_remaining(self.uid, "topic_analysis_credit"), 1)
        self.assertTrue(self.payments.consume_credit(self.uid, "topic_analysis_credit"))
        self.assertFalse(self.payments.consume_credit(self.uid, "topic_analysis_credit"))
        self.assertFalse(self.payments.user_has_premium(self.uid))

    def test_premium_price_needs_an_unexpired_premium(self):
        r = self.client.post("/api/pay/create", json={"product_code": "topic_analysis_1_premium"})
        self.assertEqual(r.status_code, 403)
        self.pay("premium_week")
        pid = self.pay("topic_analysis_1_premium")
        self.assertEqual(self.q("SELECT amount FROM payments WHERE id = %s", (pid,))[0][0], 500_000)
        self.assertEqual(self.payments.credits_remaining(self.uid, "topic_analysis_credit"), 1)


class PaymentsOffTests(PremiumDbCase):
    """Prod sozlamasi: kalitlar bo'sh, ATMOS_TEST_MODE yo'q."""

    test_mode = False

    def _pending(self):
        return self.q(
            "INSERT INTO payments (user_id, product_code, amount, status, provider_transaction_id, "
            "idempotency_key) VALUES (%s, 'premium_year', 24900000, 'pending', %s, %s) RETURNING id",
            (self.uid, "9001", PREFIX + "idem"))[0][0]

    def test_create_is_refused(self):
        r = self.client.post("/api/pay/create", json={"product_code": "premium_week"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.q("SELECT COUNT(*) FROM payments WHERE user_id = %s", (self.uid,))[0][0], 0)

    def test_callback_and_status_grant_nothing(self):
        pid = self._pending()
        with patch.object(self.payments.requests, "post", side_effect=AssertionError("no network")):
            for tx in ("9001", f"test-{pid}"):
                r = self.client.post("/api/pay/atmos/callback", json={
                    "store_id": "", "transaction_id": tx, "invoice": str(pid),
                    "amount": "24900000", "sign": ""})
                self.assertEqual(r.status_code, 503)
            self.assertEqual(self.client.get(f"/api/pay/status/{pid}").get_json(), {"status": "pending"})
        self.assertEqual(self.premium_rows(), [])
        self.assertEqual(self.q("SELECT status FROM payments WHERE id = %s", (pid,))[0][0], "pending")
        self.assertFalse(self.payments.user_has_premium(self.uid))

    def test_premium_page_shows_notice_not_buttons(self):
        with patch.object(self.payments, "PREMIUM_CONTACT_URL", "https://t.me/olimlaruz_admin"):
            html = self.client.get("/premium").get_data(as_text=True)
        self.assertIn("Onlayn to'lov tez orada ulanadi", html)
        self.assertIn('href="https://t.me/olimlaruz_admin"', html)
        self.assertNotIn("data-product=", html)


class TopicAnalysisLimitTests(PremiumDbCase):
    def _log(self, n, summary="AI xulosa", age="1 hour"):
        for _ in range(n):
            self.q("INSERT INTO topic_analysis_log (user_id, topic, result_summary, created_at) "
                   "VALUES (%s, 'sinov mavzusi', %s, NOW() - %s::interval)",
                   (self.uid, summary, age), fetch=False)

    def _run(self):
        with patch.object(self.topic, "_run_ai", return_value=("AI xulosa matni", True)):
            return self.client.post("/mavzu/tahlil/run", json={"topic": "Raqamli ta'lim metodikasi"})

    def test_free_user_first_run_is_short_and_second_hits_the_paywall(self):
        first = self._run()
        self.assertEqual(first.status_code, 200)
        self.assertTrue(first.get_json()["locked"])
        self.assertIsNone(first.get_json()["analysis"])
        second = self._run()
        self.assertEqual(second.status_code, 402)
        pw = second.get_json()["paywall"]
        self.assertEqual((pw["one_time_product"], pw["one_time_price"]), ("topic_analysis_1", 10_000))
        self.assertIn("10 000", second.get_json()["message"])

    def test_week_plan_allows_ten_full_runs_in_seven_days(self):
        self.pay("premium_week")
        self._log(9)
        self._log(3, summary=self.topic.LOCKED_MARK)      # bepul qisqa natijalar sanalmaydi
        self._log(4, age="8 days")                        # 7 kundan eski — sanalmaydi
        tenth = self._run()
        self.assertEqual(tenth.status_code, 200)
        body = tenth.get_json()
        self.assertFalse(body["locked"])
        self.assertEqual(body["analysis"], "AI xulosa matni")
        self.assertEqual(body["quota"], {"limit": 10, "used": 10, "left": 0, "period": "hafta"})
        eleventh = self._run()
        self.assertEqual(eleventh.status_code, 402)
        pw = eleventh.get_json()["paywall"]
        self.assertEqual((pw["one_time_product"], pw["one_time_price"]), ("topic_analysis_1_premium", 5_000))

    def test_month_plan_allows_thirty_and_then_spends_a_credit(self):
        self.pay("premium_month")
        self._log(30, age="1 minute")
        self.assertEqual(self._run().status_code, 402)
        self.pay("topic_analysis_1_premium")
        paid = self._run()
        self.assertEqual(paid.status_code, 200)
        self.assertTrue(paid.get_json()["credit_used"])
        self.assertEqual(self.payments.credits_remaining(self.uid, "topic_analysis_credit"), 0)

    def test_failed_ai_run_is_not_counted_and_keeps_the_credit(self):
        self.pay("premium_week")
        self._log(10)
        self.pay("topic_analysis_1_premium")
        with patch.object(self.topic, "_run_ai", return_value=("AI xizmati javob bermayapti", False)):
            r = self.client.post("/mavzu/tahlil/run", json={"topic": "Raqamli ta'lim metodikasi"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ai_error"])
        self.assertEqual(self.payments.credits_remaining(self.uid, "topic_analysis_credit"), 1)
        marks = self.q("SELECT COUNT(*) FROM topic_analysis_log WHERE user_id = %s AND result_summary = %s",
                       (self.uid, self.topic.AI_FAILED_MARK))[0][0]
        self.assertEqual(marks, 1)


class ScriptAndMigrationTests(PremiumDbCase):
    def _main(self, module, argv):
        with patch("data.get_connection", self.connect), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            return module.main(argv), out.getvalue()

    def test_migration_031_is_idempotent(self):
        for _ in range(2):
            self.q(self.migration, fetch=False)
        cols = self.q("SELECT data_type, character_maximum_length FROM information_schema.columns "
                      "WHERE table_name = 'user_entitlements' AND column_name = 'plan'")
        self.assertEqual(cols, [("character varying", 10)])

    def test_grant_premium_script(self):
        from scripts import grant_premium
        ident = PREFIX + "user@test.invalid"
        code, out = self._main(grant_premium, [ident, "--plan", "month", "--note", PREFIX + "sinov"])
        self.assertEqual(code, 0)
        self.assertEqual(self.premium_rows(), [], "dry run yozmasligi kerak")
        code, out = self._main(grant_premium, [ident, "--plan", "month", "--note", PREFIX + "sinov", "--yes"])
        self.assertEqual(code, 0)
        (plan, until, source), = self.premium_rows()
        self.assertEqual((plan, source), ("month", None))
        self.assertLess(abs(until - (self.now() + datetime.timedelta(days=30))), MINUTE)
        # ikkinchi marta — amaldagi muddat ustiga
        self._main(grant_premium, [PREFIX + "user", "--plan", "week", "--note", PREFIX + "yana", "--yes"])
        self.assertLess(abs(self.premium_rows()[-1][1] - (self.now() + datetime.timedelta(days=37))), MINUTE)
        logs = self.q("SELECT COUNT(*) FROM payments_log WHERE event = 'manual' AND raw LIKE %s",
                      (f"%user_id={self.uid} %",))[0][0]
        self.assertEqual(logs, 2)
        self.assertEqual(self.q("SELECT COUNT(*) FROM payments WHERE user_id = %s", (self.uid,))[0][0], 0)

    def test_revoke_takes_back_manual_premium_only(self):
        from scripts import grant_premium
        ident = PREFIX + "user"
        self.buy("premium_week")                             # to'langan 7 kun
        self._main(grant_premium, [ident, "--plan", "month", "--note", PREFIX + "xato", "--yes"])
        self.assertEqual(len(self.premium_rows()), 2)
        code, out = self._main(grant_premium, [ident, "--revoke", "--note", PREFIX + "qaytarish"])
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        self.assertEqual(len(self.premium_rows()), 2, "dry run yozmasligi kerak")
        code, out = self._main(grant_premium, [ident, "--revoke", "--note", PREFIX + "qaytarish", "--yes"])
        self.assertEqual(code, 0)
        (plan, until, source), = self.premium_rows()
        self.assertEqual(plan, "week")
        self.assertIsNotNone(source)
        self.assertEqual(self.payments.premium_plan(self.uid), "week")
        logs = self.q("SELECT COUNT(*) FROM payments_log WHERE event = 'manual_revoke' AND raw LIKE %s",
                      (f"%user_id={self.uid} %",))[0][0]
        self.assertEqual(logs, 1)
        code, out = self._main(grant_premium, [ident, "--revoke", "--note", PREFIX + "yana", "--yes"])
        self.assertEqual(code, 1, "ikkinchi marta o'chiradigan narsa yo'q")
        self.assertEqual(len(self.premium_rows()), 1)

    def test_demo_accounts_script(self):
        from scripts import create_demo_premium
        emails = [f"{PREFIX}jury{i}@test.invalid" for i in range(5)]
        until = datetime.datetime(2099, 12, 31, 23, 59, 59)
        args = emails + ["--until", "2099-12-31"]
        code, out = self._main(create_demo_premium, args)
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        count = lambda: self.q(  # noqa: E731
            "SELECT COUNT(*), COUNT(DISTINCT e.user_id) FROM user_entitlements e "
            "JOIN users u ON u.id = e.user_id WHERE u.email = ANY(%s) AND e.valid_until = %s",
            (emails, until))[0]
        self.assertEqual(self.q("SELECT COUNT(*) FROM users WHERE email = ANY(%s)", (emails,))[0][0], 0)
        self._main(create_demo_premium, args + ["--yes"])
        self.assertEqual(count(), (5, 5))
        self._main(create_demo_premium, args + ["--yes"])        # qayta — dublikat yo'q
        self.assertEqual(count(), (5, 5))
        demo_id = self.q("SELECT id FROM users WHERE email = %s", (emails[0],))[0][0]
        self.assertTrue(self.payments.user_has_premium(demo_id))
        self._main(create_demo_premium, args + ["--remove", "--yes"])
        self.assertEqual(count(), (0, 0))
        self.assertFalse(self.payments.user_has_premium(demo_id))
        self.assertEqual(self.q("SELECT COUNT(*) FROM users WHERE email = ANY(%s)", (emails,))[0][0], 5)


if __name__ == "__main__":
    unittest.main()
