# -*- coding: utf-8 -*-
"""Oferta va qaytarish siyosati: narxlar PRODUCTS dan, bajarilmaydigan va'da yo'q."""
import io
import os
import re
import unittest

os.environ.setdefault("APP_ENV", "testing")
os.environ.setdefault("SESSION_SECRET", "premium-oferta-test-secret")

from app import app  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PRICE = re.compile(r"(?<![\d.])(?:5|10|15|29|49|249)[ ,. ]?000(?!\d)\s*so", re.I)


def _read(rel):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


class OfertaTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_sources_carry_no_price_literal(self):
        for rel in ("templates/legal_oferta.html", "templates/legal_refund.html"):
            self.assertEqual(PRICE.findall(_read(rel)), [], msg=rel)

    def test_offer_lists_the_three_tariffs_at_current_prices(self):
        r = self.client.get("/oferta")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        for text in ("Premium obuna (1 hafta, 7 kun) — <strong>15 000 so'm</strong>",
                     "Premium obuna (1 oy, 30 kun) — <strong>49 000 so'm</strong>",
                     "Premium obuna (1 yil, 365 kun) — <strong>249 000 so'm</strong>",
                     "AI mavzu tahlili (1 marta) — <strong>10 000 so'm</strong>",
                     "<strong>5 000 so'm</strong>", "(7, 30 yoki 365 kun)",
                     "haftalik, oylik yoki yillik",
                     "Kredit Premium obuna muddati tugaganidan keyin ham amal qiladi"):
            self.assertIn(text, html, msg=text)
        for gone in ("29 000 so'm", "eksport", "CSV", "cheksiz AI mavzu tahlili"):  # oferta
            self.assertNotIn(gone, html, msg=gone)

    def test_revision_date_comes_from_the_deploy_setting(self):
        from unittest.mock import patch
        from blueprints import payments
        for path in ("/oferta", "/tolovni-qaytarish"):
            with patch.object(payments, "LEGAL_REVISION_DATE", "2026-12-01"):
                html = self.client.get(path).get_data(as_text=True)
            self.assertIn("Oxirgi yangilanish: 2026-yil 1-dekabr", html, msg=path)
            self.assertNotIn("17-iyul", html, msg=path)
            for bad in ("", "01.12.2026", "2026-13-40"):
                with patch.object(payments, "LEGAL_REVISION_DATE", bad):
                    html = self.client.get(path).get_data(as_text=True)
                self.assertIn("Oxirgi yangilanish: 2026-yil 17-iyul", html, msg=(path, bad))

    def test_refund_rule_is_the_same_for_every_tariff(self):
        r = self.client.get("/tolovni-qaytarish")
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn("Barcha tariflar (haftalik, oylik, yillik) uchun qoida bir xil", html)
        self.assertIn("birinchi 3 (uch) kun ichida", html)
        self.assertNotIn("eksport", html)


if __name__ == "__main__":
    unittest.main()
