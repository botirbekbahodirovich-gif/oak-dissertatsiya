# -*- coding: utf-8 -*-
"""Premium tariflari: narxlar, muddat nazorati, to'lov holati, paywall'lar.

Bu testlar bazaga ulanmaydi: SQL qalbaki kursorga yoziladi va tekshiruvlar
YUBORILGAN SQL matni hamda HTTP javoblari ustida o'tadi. Haqiqiy SQL
semantikasi (muddat ustiga qo'shish, muddat o'tgach Premium o'chishi, takroriy
callback) tests/test_premium_tariffs_dbgated.py da, TEST_DATABASE_URL bilan.
"""
import datetime
import importlib.util
import inspect
import io
import os
import re
import unittest
from unittest.mock import patch

os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SESSION_SECRET", "premium-tariffs-test-secret")

from app import User, app  # noqa: E402
from blueprints import payments  # noqa: E402
from blueprints import topic_analysis  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class FakeDB:
    """Records every statement; answers by the first rule whose text is in the SQL."""

    def __init__(self, rules=()):
        self.rules = list(rules)
        self.sql = []          # [(normalised sql, params)]
        self.commits = 0

    def answer(self, sql, params):
        for needle, rows in self.rules:
            if needle in sql:
                return rows(params) if callable(rows) else rows
        return []

    def ran(self, needle):
        return [s for s, _ in self.sql if needle in s]

    def connection(self):
        return _FakeConn(self)


class _FakeCursor:
    def __init__(self, db):
        self.db = db
        self._rows = []
        self.rowcount = 0

    def execute(self, sql, params=()):
        flat = " ".join(sql.split())
        self.db.sql.append((flat, params))
        self._rows = list(self.db.answer(flat, params))
        self.rowcount = len(self._rows)

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class _FakeConn:
    def __init__(self, db):
        self.db = db

    def cursor(self, *args, **kwargs):
        return _FakeCursor(self.db)

    def commit(self):
        self.db.commits += 1

    def rollback(self):
        pass

    def close(self):
        pass


PENDING_WEEK = (1, 1, "premium_week", 1_500_000, "pending", "test-1")
GRANT_SQL = ("INSERT INTO user_entitlements", "SET status = 'paid'")


class _PaymentsCase(unittest.TestCase):
    """Common setup: no schema DDL, fixed ATMOS configuration, fake DB."""

    keys = ("", "", "")       # consumer key, secret, store id
    test_mode = False
    rules = ()

    def setUp(self):
        self.db = FakeDB(self.rules)
        for name, value in (("_schema_ready", True),
                            ("ATMOS_CONSUMER_KEY", self.keys[0]),
                            ("ATMOS_CONSUMER_SECRET", self.keys[1]),
                            ("ATMOS_STORE_ID", self.keys[2]),
                            ("ATMOS_API_KEY", ""),
                            ("ATMOS_TEST_MODE", self.test_mode),
                            ("PREMIUM_CONTACT_URL", ""),
                            ("get_connection", self.db.connection)):
            p = patch.object(payments, name, value)
            p.start()
            self.addCleanup(p.stop)
        payments._cb_hits.clear()
        payments._status_checked.clear()
        # app.py limits /api/ to 60 requests a minute per IP and keeps the
        # counter in the (file-backed) cache — reset it so these tests neither
        # trip it nor leave it raised for the tests that run after them.
        self._reset_rate_limit()
        self.addCleanup(self._reset_rate_limit)
        old_csrf = app.config.get("WTF_CSRF_ENABLED", True)
        app.config["WTF_CSRF_ENABLED"] = False
        self.addCleanup(app.config.__setitem__, "WTF_CSRF_ENABLED", old_csrf)
        self.client = app.test_client()

    @staticmethod
    def _reset_rate_limit():
        import app as app_module
        app_module.cache.delete("rate_limit:127.0.0.1")

    def login(self, user_id=1):
        loader = patch.object(app.login_manager, "_user_callback",
                              lambda uid: User(int(uid), "tester", "tester@test.invalid"))
        loader.start()
        self.addCleanup(loader.stop)
        with self.client.session_transaction() as sess:
            sess["_user_id"] = str(user_id)
            sess["_fresh"] = True

    def assert_nothing_granted(self):
        for needle in GRANT_SQL:
            self.assertEqual(self.db.ran(needle), [], msg=needle)


# ── 1. Narx va muddat bitta joyda ────────────────────────────────────────────

class ProductTableTests(unittest.TestCase):
    def test_three_tariffs_price_and_term(self):
        expected = {"premium_week": (15_000, 7, "week"),
                    "premium_month": (49_000, 30, "month"),
                    "premium_year": (249_000, 365, "year")}
        for code, (som, days, plan) in expected.items():
            p = payments.PRODUCTS[code]
            self.assertEqual(payments.price_som(code), som, msg=code)
            self.assertEqual((p["days"], p["plan"], p["entitlement"]), (days, plan, "premium"))
            self.assertTrue(p["on_sale"])
            self.assertEqual(payments.PREMIUM_PLANS[plan]["product"], code)

    def test_single_analysis_prices(self):
        self.assertEqual(payments.price_som("topic_analysis_1"), 10_000)
        self.assertEqual(payments.price_som("topic_analysis_1_premium"), 5_000)
        self.assertTrue(payments.PRODUCTS["topic_analysis_1_premium"]["premium_only"])

    def test_csv_export_is_kept_but_not_on_sale(self):
        self.assertIn("csv_export_1", payments.PRODUCTS)
        self.assertFalse(payments.PRODUCTS["csv_export_1"]["on_sale"])

    def test_derived_tables_follow_products(self):
        self.assertEqual(set(payments.PRICES), set(payments.PRODUCTS))
        for code, p in payments.PRODUCTS.items():
            self.assertEqual(payments.PRICES[code], p["price"])
            self.assertEqual(payments.PRODUCT_LABELS[code], p["label"])
            self.assertEqual(payments.PRODUCT_GRANTS[code][0], p["entitlement"])
        self.assertEqual(payments.PRODUCT_GRANTS["premium_week"], ("premium", 7))
        self.assertEqual(payments.PRODUCT_GRANTS["topic_analysis_1"], ("topic_analysis_credit", 1))

    def test_plan_allowance(self):
        plans = payments.PREMIUM_PLANS
        self.assertEqual((plans["week"]["analysis_limit"], plans["week"]["analysis_window"]), (10, "week"))
        for key in ("month", "year"):
            self.assertEqual((plans[key]["analysis_limit"], plans[key]["analysis_window"]), (30, "month"))

    def test_fmt_som(self):
        self.assertEqual(payments.fmt_som(15000), "15 000")
        self.assertEqual(payments.fmt_som(249000), "249 000")


class NoHardCodedPriceTests(unittest.TestCase):
    """Narx faqat PRODUCTS da: shablon, JS va xabar matnlarida raqam bo'lmasin."""

    FILES = ("static/js/paywall.js", "templates/premium.html", "templates/topic_analysis.html",
             "templates/maqolalar_tahlili.html", "templates/compare.html",
             "templates/partials/paywall_assets.html", "templates/pay_return.html",
             "blueprints/topic_analysis.py", "blueprints/maqolalar.py",
             "blueprints/dissertation.py", "utils/premium_features.py")
    PRICE = re.compile(r"(?<![\d.])(?:5|10|15|29|49|249)[ ,. ]?000(?!\d)\s*(?:so|/oy)", re.I)

    def test_no_price_literal_outside_products(self):
        for rel in self.FILES:
            hits = self.PRICE.findall(_read(rel))
            self.assertEqual(hits, [], msg=f"{rel}: {hits}")

    def test_old_monthly_price_is_gone_everywhere(self):
        for rel in self.FILES + ("blueprints/payments.py",):
            # "29,000+ dissertatsiya" (korpus hajmi) narx emas — faqat narx ko'rinishi.
            self.assertIsNone(re.search(r"29[ ,.]?000\s*(?:so|/oy)|2_900_000", _read(rel)), msg=rel)


# ── 2. Muddat nazorati ───────────────────────────────────────────────────────

class ExpiryTests(_PaymentsCase):
    def _plan(self, rows):
        db = FakeDB([("FROM user_entitlements", rows)])
        return payments.premium_plan(7, db.connection().cursor()), db

    def test_no_unexpired_row_means_no_premium(self):
        plan, db = self._plan([])
        self.assertIsNone(plan)
        self.assertFalse(payments.user_has_premium(7, db.connection().cursor()))

    def test_unexpired_row_gives_its_plan(self):
        for stored, expected in (("week", "week"), ("year", "year"), ("month", "month"),
                                 ("something-else", "month")):
            plan, _ = self._plan([(stored,)])
            self.assertEqual(plan, expected)

    def test_decision_reads_only_the_expiry_date(self):
        _, db = self._plan([("week",)])
        self.assertEqual(len(db.sql), 1)
        sql = db.sql[0][0]
        self.assertIn("valid_until > NOW()", sql)
        self.assertIn("entitlement = 'premium'", sql)
        self.assertNotIn("is_premium", sql)

    def test_is_premium_flag_is_never_read_or_written(self):
        # The only statement that may still name the column is the old lazy
        # "ADD COLUMN IF NOT EXISTS" (kept so the schema stays as it was).
        for line in inspect.getsource(payments).splitlines():
            if "is_premium" not in line:
                continue
            for pattern in (r"\bSELECT\b", r"\bSET\b", r"\bWHERE\b", r"\bUPDATE\b",
                            r"is_premium\s*=\s*(TRUE|EXISTS)"):
                self.assertIsNone(re.search(pattern, line, re.I), msg=line)

    def test_anonymous_has_no_premium(self):
        self.assertIsNone(payments.premium_plan(None))
        self.assertFalse(payments.user_has_premium(0))


class GrantTests(_PaymentsCase):
    UNTIL = datetime.datetime(2026, 12, 5, 12, 0, 0)

    def _db(self, base):
        return FakeDB([("SELECT MAX(valid_until)", [(base,)]),
                       ("INSERT INTO user_entitlements", [(self.UNTIL,)])])

    def test_first_term_starts_now(self):
        db = self._db(None)
        got = payments.grant_premium(db.connection().cursor(), 7, "week")
        self.assertEqual(got, self.UNTIL)
        sql, params = [x for x in db.sql if "INSERT INTO user_entitlements" in x[0]][0]
        self.assertIn("NOW() + make_interval(days => %s)", sql)
        self.assertEqual(params, (7, 7, None, "week"))

    def test_term_is_added_on_top_of_an_unexpired_one(self):
        base = datetime.datetime(2026, 12, 20)
        db = self._db(base)
        payments.grant_premium(db.connection().cursor(), 7, "month")
        sql, params = [x for x in db.sql if "INSERT INTO user_entitlements" in x[0]][0]
        self.assertIn("%s + make_interval(days => %s)", sql)
        self.assertEqual(params, (7, base, 30, None, "month"))

    def test_paid_order_grants_by_product_and_leaves_users_alone(self):
        db = self._db(None)
        payments.grant_entitlement(db.connection().cursor(),
                                   {"id": 3, "user_id": 7, "product_code": "premium_year"})
        _, params = [x for x in db.sql if "INSERT INTO user_entitlements" in x[0]][0]
        self.assertEqual(params, (7, 365, 3, "year"))
        self.assertEqual(db.ran("UPDATE users"), [])

    def test_credit_product_writes_a_credit_row(self):
        db = FakeDB()
        payments.grant_entitlement(db.connection().cursor(),
                                   {"id": 4, "user_id": 7, "product_code": "topic_analysis_1"})
        self.assertEqual(db.sql[0][1], (7, "topic_analysis_credit", 1, 4))

    def test_unknown_plan_is_refused(self):
        with self.assertRaises(ValueError):
            payments.grant_premium(FakeDB().connection().cursor(), 7, "decade")


# ── 3. To'lov holati: o'chiq / simulyatsiya ──────────────────────────────────

class PaymentsDisabledTests(_PaymentsCase):
    """Hozirgi prod sozlamasi: kalitlar bo'sh, ATMOS_TEST_MODE yo'q."""

    rules = (("FROM payments WHERE", [PENDING_WEEK]),
             ("SET status = 'paid'", [(1,)]),
             ("INSERT INTO user_entitlements", [(datetime.datetime(2027, 1, 1),)]))

    def test_state(self):
        self.assertFalse(payments.payments_enabled())
        self.assertFalse(payments._simulation_mode())
        self.assertFalse(payments.premium_ui()["payments_enabled"])

    def test_create_is_refused(self):
        self.login()
        r = self.client.post("/api/pay/create", json={"product_code": "premium_week"})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(self.db.ran("INSERT INTO payments "), [])

    def test_callback_grants_nothing_even_for_a_pending_payment(self):
        with patch.object(payments.requests, "post", side_effect=AssertionError("no network")):
            r = self.client.post("/api/pay/atmos/callback", json={
                "store_id": "", "transaction_id": "test-1", "invoice": "1",
                "amount": "1500000", "sign": ""})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.get_json()["status"], 0)
        self.assert_nothing_granted()
        self.assertTrue(any("callback_disabled" in str(p) for _, p in self.db.sql))

    def test_status_poll_grants_nothing(self):
        self.login()
        with patch.object(payments.requests, "post", side_effect=AssertionError("no network")):
            r = self.client.get("/api/pay/status/1")
        self.assertEqual(r.get_json(), {"status": "pending"})
        self.assert_nothing_granted()

    def test_real_looking_transaction_id_is_not_verified_without_keys(self):
        self.db.rules.insert(0, ("FROM payments WHERE", [(1, 1, "premium_week", 1_500_000,
                                                          "pending", "9001")]))
        self.login()
        with patch.object(payments.requests, "post", side_effect=AssertionError("no network")):
            r = self.client.get("/api/pay/status/1")
            self.assertFalse(payments._verify_with_atmos("9001"))
        self.assertEqual(r.get_json(), {"status": "pending"})
        self.assert_nothing_granted()


class SimulationModeTests(_PaymentsCase):
    """Kalitlarsiz ATMOS_TEST_MODE — faqat sinov; logda aniq ko'rinishi shart."""

    test_mode = True
    rules = (("INSERT INTO payments ", [(1,)]),
             ("FROM payments WHERE", [PENDING_WEEK]),
             ("SET status = 'paid'", [(1,)]),
             ("SELECT MAX(valid_until)", [(None,)]),
             ("INSERT INTO user_entitlements", [(datetime.datetime(2026, 12, 5),)]))

    def _callback(self, amount="1500000"):
        return self.client.post("/api/pay/atmos/callback", json={
            "store_id": "", "transaction_id": "test-1", "invoice": "1",
            "amount": amount, "sign": ""})

    def test_state(self):
        self.assertTrue(payments._simulation_mode())
        self.assertTrue(payments.payments_enabled())

    def test_create_uses_the_server_price(self):
        self.login()
        for code, tiyin in (("premium_week", 1_500_000), ("premium_month", 4_900_000),
                            ("premium_year", 24_900_000), ("topic_analysis_1", 1_000_000)):
            self.db.sql.clear()
            r = self.client.post("/api/pay/create", json={"product_code": code, "amount": 1})
            self.assertEqual(r.status_code, 200, msg=code)
            self.assertTrue(r.get_json()["test_mode"])
            _, params = [x for x in self.db.sql if "INSERT INTO payments " in x[0]][0]
            self.assertEqual(params[1:3], (code, tiyin))

    def test_csv_export_cannot_be_bought(self):
        self.login()
        r = self.client.post("/api/pay/create", json={"product_code": "csv_export_1"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json()["error"], "not_on_sale")
        self.assertEqual(self.db.ran("INSERT INTO payments "), [])

    def test_unknown_product_is_refused(self):
        self.login()
        r = self.client.post("/api/pay/create", json={"product_code": "premium_decade"})
        self.assertEqual(r.status_code, 400)

    def test_premium_price_of_single_analysis_needs_premium(self):
        self.login()
        with patch.object(payments, "user_has_premium", return_value=False):
            r = self.client.post("/api/pay/create", json={"product_code": "topic_analysis_1_premium"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.db.ran("INSERT INTO payments "), [])
        with patch.object(payments, "user_has_premium", return_value=True):
            r = self.client.post("/api/pay/create", json={"product_code": "topic_analysis_1_premium"})
        self.assertEqual(r.status_code, 200)

    def test_callback_grants_and_says_so_loudly(self):
        with self.assertLogs("blueprints.payments", level="WARNING") as logs:
            r = self._callback()
        self.assertEqual(r.get_json()["status"], 1)
        self.assertEqual(len(self.db.ran("INSERT INTO user_entitlements")), 1)
        self.assertTrue(any("SIMULYATSIYA" in line for line in logs.output))
        self.assertTrue(any("paid_simulated" in str(p) for _, p in self.db.sql))

    def test_callback_with_the_old_price_is_refused(self):
        r = self._callback(amount="2900000")
        self.assertEqual(r.get_json()["status"], 0)
        self.assert_nothing_granted()

    def test_already_paid_is_not_granted_twice(self):
        self.db.rules.insert(0, ("FROM payments WHERE", [(1, 1, "premium_week", 1_500_000,
                                                          "paid", "test-1")]))
        r = self._callback()
        self.assertEqual(r.get_json()["status"], 1)
        self.assert_nothing_granted()

    def test_module_load_warns_when_test_mode_is_on(self):
        spec = importlib.util.spec_from_file_location(
            "payments_copy_for_test", os.path.join(ROOT, "blueprints", "payments.py"))
        module = importlib.util.module_from_spec(spec)
        env = {"ATMOS_TEST_MODE": "true", "ATMOS_CONSUMER_KEY": "", "ATMOS_CONSUMER_SECRET": "",
               "ATMOS_STORE_ID": ""}
        with patch.dict(os.environ, env):
            with self.assertLogs("payments_copy_for_test", level="WARNING") as logs:
                spec.loader.exec_module(module)
        self.assertTrue(any("ATMOS_TEST_MODE YOQILGAN" in line and "SIMULYATSIYA" in line
                            for line in logs.output))

    def test_module_load_is_quiet_without_test_mode(self):
        spec = importlib.util.spec_from_file_location(
            "payments_copy_quiet", os.path.join(ROOT, "blueprints", "payments.py"))
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"ATMOS_TEST_MODE": ""}):
            with self.assertNoLogs("payments_copy_quiet", level="WARNING"):
                spec.loader.exec_module(module)


class ConfiguredKeysTests(_PaymentsCase):
    keys = ("key", "secret", "1234")

    def test_keys_bring_the_buttons_back(self):
        self.assertTrue(payments.payments_enabled())
        self.assertFalse(payments._simulation_mode())
        html = self.client.get("/premium").get_data(as_text=True)
        for code in ("premium_week", "premium_month", "premium_year", "topic_analysis_1"):
            self.assertIn(f'data-product="{code}"', html)
        self.assertNotIn("tez orada ulanadi", html)

    def test_verification_asks_atmos(self):
        with patch.object(payments, "_atmos_call",
                          return_value={"store_transaction": {"confirmed": True}}) as call:
            self.assertTrue(payments._verify_with_atmos("77"))
        call.assert_called_once()
        with patch.object(payments, "_atmos_call",
                          return_value={"store_transaction": {"confirmed": False}}):
            self.assertFalse(payments._verify_with_atmos("77"))


# ── 4. /premium sahifasi ─────────────────────────────────────────────────────

class PremiumPageTests(_PaymentsCase):
    def _html(self):
        r = self.client.get("/premium")
        self.assertEqual(r.status_code, 200)
        return r.get_data(as_text=True)

    def test_three_tariffs_with_prices_from_the_table(self):
        html = self._html()
        for text in ("Haftalik", "Oylik", "Yillik", "15 000", "49 000", "249 000",
                     "10 ta tahlil / hafta", "30 ta tahlil / oy"):
            self.assertIn(text, html, msg=text)
        self.assertEqual(html.count("<h1"), 1)

    def test_without_keys_there_is_a_notice_instead_of_buttons(self):
        html = self._html()
        self.assertIn("Onlayn to'lov tez orada ulanadi", html)
        self.assertNotIn("data-product=", html)
        self.assertNotIn("/api/pay/create", html)
        self.assertNotIn("Telegram orqali to'lash", html)

    def test_contact_link_comes_from_the_environment(self):
        with patch.object(payments, "PREMIUM_CONTACT_URL", "https://t.me/olimlaruz_admin"):
            html = self._html()
        self.assertIn('href="https://t.me/olimlaruz_admin"', html)
        self.assertIn("Telegram orqali to'lash", html)

    def test_contact_link_must_be_https(self):
        for bad in ("javascript:alert(1)", "http://t.me/x", "t.me/x"):
            with patch.object(payments, "PREMIUM_CONTACT_URL", bad):
                self.assertEqual(payments.contact_url(), "")
                self.assertNotIn("Telegram orqali to'lash", self._html())

    def test_feature_table_is_honest(self):
        html = self._html()
        for text in ("Hozircha hammaga ochiq", "Tez kunda", "Kafedra hujjatlari",
                     "AI mavzu tahlili (Mavzu pasporti)",
                     "Kengashlar statistikasi (himoyalar soni)", "Hozir: hozircha cheklovsiz"):
            self.assertIn(text, html, msg=text)
        for gone in ("Saqlangan tahlillar", "cheksiz AI", "Cheksiz AI", "5 000 qatorgacha"):
            self.assertNotIn(gone, html, msg=gone)

    def _items(self):
        from utils.premium_features import feature_rows
        return {it["text"]: it["status"] for r in feature_rows() for it in r["items"]}

    def test_table_follows_the_agreed_rows(self):
        from utils.premium_features import feature_rows
        names = [r["name"] for r in feature_rows()]
        self.assertEqual(len(names), 16)
        self.assertEqual(len(set(names)), 16)
        for name in ("Dissertatsiyalar", "Olim profili", "Universitet profili",
                     "Kengashlar, rahbar topish", "Reyting va H-index", "AI yordamchi",
                     "Chuqur AI hisobot", "Maqolalar", "Jurnal tekshiruvi",
                     "Kuzatuv va bildirishnomalar", "Antiplagiat", "Dona mavzu tahlili"):
            self.assertIn(name, names)

    def test_unbuilt_features_are_only_announced(self):
        items = self._items()
        for text in ("Excel/CSV eksport", "Qidiruvni saqlash", "Reyting dinamikasi",
                     "O'z o'rnini kuzatish", "Kengash yuklamasi", "Rahbar va kengash yuklamasi",
                     "O'zbekcha annotatsiya", "Antiplagiat tekshiruvi", "20 tagacha"):
            self.assertEqual(items[text], "soon", msg=text)
        self.assertTrue(any(t.startswith("Haftalik tarif: 5 ta") and s == "soon"
                            for t, s in items.items()))

    def test_open_features_are_not_presented_as_premium_only(self):
        items = self._items()
        for text in ("Ilmiy shajara", "Opponentlik tarixi", "Hamkorlik grafi",
                     "OTMlar bilan solishtirish", "Kengashlar statistikasi (himoyalar soni)",
                     "Rahbarning shogirdlar statistikasi", "Filtrlar", "Kuniga 30 ta savol",
                     "Cheksiz", "Muddat eslatmalari (Telegram)", "Kafedra hujjatlari: to'liq"):
            self.assertEqual(items[text], "open", msg=text)

    def test_live_marks_only_what_the_code_enforces(self):
        """`live` = Premium tekshiruvi kodda bor. Yangi `live` band qo'shilsa, shu
        ro'yxat ham ongli ravishda yangilanishi kerak."""
        from blueprints.maqolalar import PREMIUM_DAILY_SHIELD
        live = sorted(t for t, s in self._items().items() if s == "live")
        self.assertEqual(live, sorted([
            "5 000 so'm (tarif limitidan keyin)",
            "Haftalik tarif: 10 ta / hafta; oylik va yillik: 30 ta / oy — to'liq natija, AI xulosa bilan",
            "Konstruktor: cheksiz loyihalar",
            f"Kuniga {PREMIUM_DAILY_SHIELD} ta qidiruv",
            "Mavzu noyobligining AI bahosi",
        ]))

    def test_rendered_badges_match_the_statuses(self):
        html = self._html()
        statuses = list(self._items().values())
        for status in ("live", "open", "soon"):
            self.assertEqual(html.count(f'data-status="{status}"'), statuses.count(status), msg=status)

    def test_feature_links_point_at_real_routes(self):
        from utils.premium_features import feature_rows
        adapter = app.url_map.bind("localhost")
        hrefs = [r["href"] for r in feature_rows() if r["href"]]
        self.assertTrue(hrefs)
        for href in hrefs:
            adapter.match(href, method="GET")   # raises NotFound for a dead link

    def test_free_column_quotes_the_limits_the_code_enforces(self):
        from blueprints.maqolalar import FREE_DAILY_LIMIT
        from blueprints.subscriptions import MAX_SUBSCRIPTIONS
        from utils.premium_features import feature_rows
        rows = {r["name"]: r for r in feature_rows()}
        self.assertIn(f"Oyiga {topic_analysis.FREE_MONTHLY_LIMIT} ta",
                      rows["AI mavzu tahlili (Mavzu pasporti)"]["free"])
        self.assertEqual(rows["Dona mavzu tahlili"]["free"], "10 000 so'm")
        self.assertEqual(rows["Maqolalar"]["free"], f"Kuniga {FREE_DAILY_LIMIT} ta qidiruv")
        # reja hali kodda yo'q bo'lgan joyda hozirgi holat ochiq aytiladi
        self.assertEqual(rows["Kuzatuv va bildirishnomalar"]["free_now"],
                         f"hozircha hammaga {MAX_SUBSCRIPTIONS} ta")
        for name in ("AI yordamchi", "Jurnal tekshiruvi"):
            self.assertEqual(rows[name]["free_now"], "hozircha cheklovsiz")


# ── 5. Paywall'lar ───────────────────────────────────────────────────────────

class CompareAiGateTests(_PaymentsCase):
    PAYLOAD = {"mavzu": "Raqamli ta'lim metodikasi", "similar_topics": ["a", "b"]}

    def test_page_and_plain_search_stay_public(self):
        r = self.client.get("/compare")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("lock-overlay", html)
        self.assertIn("window.OAK_PREMIUM", html)
        self.assertIn("AI tahlil uchun tizimga kiring", html)

    def test_guest_is_asked_to_sign_in_and_ai_is_not_called(self):
        with patch("services.ai_client.complete", side_effect=AssertionError("AI called")):
            r = self.client.post("/api/mavzu-tahlili/ai", json=self.PAYLOAD)
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.get_json()["error"], "login_required")

    def test_free_user_gets_the_paywall_and_ai_is_not_called(self):
        self.login()
        with patch.object(payments, "user_has_premium", return_value=False), \
                patch("services.ai_client.complete", side_effect=AssertionError("AI called")):
            r = self.client.post("/api/mavzu-tahlili/ai", json=self.PAYLOAD)
        self.assertEqual(r.status_code, 402)
        body = r.get_json()
        self.assertEqual(body["error"], "payment_required")
        self.assertIn("feature_name", body["paywall"])

    def test_premium_user_gets_the_analysis(self):
        self.login()
        answer = '{"uniqueness_score": 7, "analysis": "ok", "suggestions": [], "angles": []}'
        with patch.object(payments, "user_has_premium", return_value=True), \
                patch("services.ai_client.complete", return_value=answer) as ai:
            r = self.client.post("/api/mavzu-tahlili/ai", json=self.PAYLOAD)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["uniqueness_score"], 7)
        ai.assert_called_once()


class TopicAnalysisQuotaTests(unittest.TestCase):
    def test_week_plan_counts_the_last_seven_days(self):
        db = FakeDB([("FROM topic_analysis_log", [(4,)])])
        quota = topic_analysis._premium_quota(db.connection().cursor(), 7, "week")
        self.assertEqual(quota, {"limit": 10, "used": 4, "left": 6, "period": "hafta"})
        sql, params = db.sql[0]
        self.assertIn("INTERVAL '7 days'", sql)
        self.assertEqual(params, (7, topic_analysis.LOCKED_MARK, topic_analysis.AI_FAILED_MARK))

    def test_month_and_year_plans_count_the_calendar_month(self):
        for plan in ("month", "year"):
            db = FakeDB([("FROM topic_analysis_log", [(30,)])])
            quota = topic_analysis._premium_quota(db.connection().cursor(), 7, plan)
            self.assertEqual((quota["limit"], quota["left"], quota["period"]), (30, 0, "oy"))
            self.assertIn("date_trunc('month', NOW())", db.sql[0][0])

    def test_paywall_price_depends_on_premium(self):
        free = topic_analysis.paywall_info(premium=False)
        self.assertEqual((free["one_time_product"], free["one_time_price"]),
                         ("topic_analysis_1", 10_000))
        prem = topic_analysis.paywall_info(premium=True)
        self.assertEqual((prem["one_time_product"], prem["one_time_price"]),
                         ("topic_analysis_1_premium", 5_000))
        self.assertTrue(prem["hide_premium"])

    def test_free_allowance_is_unchanged(self):
        self.assertEqual(topic_analysis.FREE_MONTHLY_LIMIT, 1)
        self.assertFalse(hasattr(topic_analysis, "PREMIUM_DAILY_LIMIT"))


class PaywallAssetsTests(unittest.TestCase):
    def test_modal_reads_price_and_payment_state_from_the_server(self):
        js = _read("static/js/paywall.js")
        for needle in ("window.OAK_PREMIUM", "cfg.from_price", "haftasiga",
                       "Onlayn to\\'lov tez orada ulanadi", "Telegram orqali to\\'lash",
                       "opts.hide_premium"):
            self.assertIn(needle, js, msg=needle)

    def test_every_page_loads_the_modal_through_the_partial(self):
        for rel in ("templates/topic_analysis.html", "templates/maqolalar_tahlili.html",
                    "templates/compare.html", "templates/dissertation/list.html"):
            text = _read(rel)
            self.assertIn('{% include "partials/paywall_assets.html" %}', text, msg=rel)
            self.assertNotIn('src="/static/js/paywall.js', text, msg=rel)

    def test_second_project_opens_the_modal_not_an_alert(self):
        js = _read("static/js/dissertation.js")
        self.assertIn("window.showPaywall(d.paywall)", js)
        self.assertNotIn("/premium", _read("blueprints/dissertation.py").split("def project_create")[1][:1600])

    def test_copy_and_print_notices_no_longer_promise_export(self):
        self.assertNotIn("eksport qil", _read("templates/base.html"))


# ── 6. Skriptlar va migratsiya ───────────────────────────────────────────────

class ScriptTests(unittest.TestCase):
    def setUp(self):
        p = patch.object(payments, "_schema_ready", True)
        p.start()
        self.addCleanup(p.stop)

    def _run(self, module, argv, rules):
        db = FakeDB(rules)
        with patch("data.get_connection", db.connection), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            code = module.main(argv)
        return code, db, out.getvalue()

    def test_grant_premium_dry_run_writes_nothing(self):
        from scripts import grant_premium
        rules = [("FROM users WHERE", [(7, "tester")]), ("SELECT MAX(valid_until)", [(None,)])]
        code, db, out = self._run(grant_premium, ["tester", "--plan", "week", "--note", "sinov"], rules)
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        self.assertEqual(db.ran("INSERT"), [])
        self.assertEqual(db.commits, 0)

    def test_grant_premium_writes_a_dated_row_and_a_manual_log_line(self):
        from scripts import grant_premium
        until = datetime.datetime(2027, 1, 4)
        rules = [("FROM users WHERE", [(7, "tester")]), ("SELECT MAX(valid_until)", [(None,)]),
                 ("INSERT INTO user_entitlements", [(until,)])]
        code, db, out = self._run(
            grant_premium, ["t@test.invalid", "--plan", "month", "--note", "Telegram", "--yes"], rules)
        self.assertEqual(code, 0)
        self.assertEqual(db.commits, 1)
        _, params = [x for x in db.sql if "INSERT INTO user_entitlements" in x[0]][0]
        self.assertEqual(params, (7, 30, None, "month"))
        log = [p for s, p in db.sql if "INSERT INTO payments_log" in s][0]
        self.assertEqual(log[2], "manual")
        self.assertIn("note=Telegram", log[3])
        self.assertEqual(db.ran("UPDATE users"), [])

    def test_grant_premium_unknown_user(self):
        from scripts import grant_premium
        code, db, out = self._run(grant_premium, ["nobody", "--plan", "week", "--note", "x", "--yes"], [])
        self.assertEqual(code, 1)
        self.assertEqual(db.ran("INSERT"), [])

    ROWS = [(31, "month", datetime.datetime(2027, 1, 4), None),
            (32, "week", datetime.datetime(2027, 1, 11), 9)]

    def test_revoke_dry_run_shows_the_change_and_writes_nothing(self):
        from scripts import grant_premium
        rules = [("FROM users WHERE", [(7, "tester")]), ("SELECT id, plan, valid_until", self.ROWS)]
        code, db, out = self._run(grant_premium, ["tester", "--revoke", "--note", "xato"], rules)
        self.assertEqual(code, 0)
        self.assertIn("O'CHIRILADI: qator id=31", out)
        self.assertIn("QOLADI:      qator id=32", out)
        self.assertIn("keyin: Premium 2027-01-11", out)
        self.assertIn("DRY RUN", out)
        self.assertEqual(db.ran("DELETE") + db.ran("INSERT") + db.ran("UPDATE"), [])
        self.assertEqual(db.commits, 0)

    def test_revoke_deletes_only_unpaid_rows_and_logs_it(self):
        from scripts import grant_premium
        rules = [("FROM users WHERE", [(7, "tester")]), ("SELECT id, plan, valid_until", self.ROWS),
                 ("DELETE FROM user_entitlements", [self.ROWS[0][:3]])]
        code, db, out = self._run(
            grant_premium, ["tester", "--revoke", "--note", "xato odam", "--yes"], rules)
        self.assertEqual(code, 0)
        self.assertEqual(db.commits, 1)
        (sql,) = db.ran("DELETE")
        self.assertIn("source_payment_id IS NULL", sql)
        self.assertIn("entitlement = 'premium'", sql)
        self.assertIn("valid_until > NOW()", sql)
        log = [p for s, p in db.sql if "INSERT INTO payments_log" in s][0]
        self.assertEqual(log[2], "manual_revoke")
        self.assertIn("id=31", log[3])
        self.assertIn("note=xato odam", log[3])
        self.assertEqual(db.ran("UPDATE users") + db.ran("FROM payments "), [])

    def test_revoke_with_nothing_to_take_back(self):
        from scripts import grant_premium
        rules = [("FROM users WHERE", [(7, "tester")]), ("SELECT id, plan, valid_until", [self.ROWS[1]])]
        code, db, out = self._run(grant_premium, ["tester", "--revoke", "--note", "x", "--yes"], rules)
        self.assertEqual(code, 1)
        self.assertEqual(db.ran("DELETE"), [])
        self.assertEqual(db.commits, 0)

    def test_revoke_argument_rules(self):
        from scripts import grant_premium
        for argv in (["tester", "--revoke"],                                  # --note majburiy
                     ["tester", "--revoke", "--plan", "week", "--note", "x"],
                     ["tester", "--note", "x"],
                     ["tester", "--revoke", "--note", "  "]):
            with self.assertRaises(SystemExit, msg=argv), patch("sys.stderr", new_callable=io.StringIO):
                grant_premium.main(argv)

    def test_demo_dry_run_writes_nothing(self):
        from scripts import create_demo_premium
        emails = [f"jury{i}@test.invalid" for i in range(5)]
        code, db, out = self._run(create_demo_premium, emails, [])
        self.assertEqual(code, 0)
        self.assertIn("DRY RUN", out)
        self.assertEqual(db.ran("INSERT"), [])
        self.assertEqual(db.ran("DELETE"), [])
        self.assertEqual(db.commits, 0)

    def test_demo_grants_until_the_fixed_date(self):
        from scripts import create_demo_premium
        until = datetime.datetime(2026, 12, 31, 23, 59, 59)
        rules = [("INSERT INTO users", [(11,)]), ("INSERT INTO user_entitlements", [(until,)])]
        with patch.object(create_demo_premium.datetime, "datetime", wraps=datetime.datetime) as fake:
            fake.now.return_value = datetime.datetime(2026, 12, 1)
            code, db, out = self._run(create_demo_premium, ["jury@test.invalid", "--yes"], rules)
        self.assertEqual(code, 0)
        _, params = [x for x in db.sql if "INSERT INTO user_entitlements" in x[0]][0]
        self.assertEqual(params, (11, until, None, "month"))
        self.assertNotIn("password", out.lower())

    def test_demo_is_limited_to_five_accounts(self):
        from scripts import create_demo_premium
        with self.assertRaises(SystemExit), patch("sys.stderr", new_callable=io.StringIO):
            create_demo_premium.main([f"j{i}@test.invalid" for i in range(6)])


class MigrationTests(unittest.TestCase):
    def test_031_adds_only_the_plan_column(self):
        sql = _read("migrations/031_user_entitlements_plan.sql")
        self.assertIn("ALTER TABLE user_entitlements ADD COLUMN IF NOT EXISTS plan VARCHAR(10);", sql)
        body = re.sub(r"--.*", "", sql)
        self.assertEqual(len(re.findall(r"\b(ALTER|CREATE|DROP|UPDATE|DELETE|INSERT)\b", body)), 1)
        down = _read("migrations/rollback/031_user_entitlements_plan.down.sql")
        self.assertIn("DROP COLUMN IF EXISTS plan", down)

    def test_lazy_schema_matches_the_migration(self):
        self.assertIn("ALTER TABLE user_entitlements ADD COLUMN IF NOT EXISTS plan VARCHAR(10)",
                      inspect.getsource(payments._ensure_schema))


if __name__ == "__main__":
    unittest.main()
