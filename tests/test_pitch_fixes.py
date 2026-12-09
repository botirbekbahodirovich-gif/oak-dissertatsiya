"""Regressions found while preparing the site for a public demo."""
import os
import re
import unittest
from unittest import mock

os.environ.setdefault('APP_ENV', 'testing')

import data  # noqa: E402
import security  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8') as fh:
        return fh.read()


class SupervisorCountsTests(unittest.TestCase):
    """/analytics-data normalises every dissertation (~38k rows); each row
    asked the shared FileSystemCache for the whole supervisor table, so the
    request never finished and the home page charts stayed on "yuklanmoqda"."""

    def setUp(self):
        data._SUPERVISOR_COUNTS_LOCAL.update(at=0.0, value=None)
        self.addCleanup(data._SUPERVISOR_COUNTS_LOCAL.update, at=0.0, value=None)

    def test_repeated_calls_read_the_shared_cache_once(self):
        with mock.patch.object(data.cache, 'get', return_value={'A': 3}) as get:
            for _ in range(5000):
                self.assertEqual(data.get_supervisor_counts(), {'A': 3})
        self.assertEqual(get.call_count, 1)

    def test_normalising_many_rows_reads_the_shared_cache_once(self):
        row = {'id': 1, 'Olim': 'Karimov A.', 'Ilmiy_rahbar': 'A', 'Sana': '01.01.2024'}
        with mock.patch.object(data.cache, 'get', return_value={'A': 3}) as get:
            out = [data.normalize_row(dict(row)) for _ in range(2000)]
        self.assertEqual(get.call_count, 1)
        self.assertEqual(out[0]['supervisor_count'], 3)

    def test_local_copy_expires(self):
        with mock.patch.object(data.cache, 'get', side_effect=[{'A': 1}, {'A': 2}]):
            self.assertEqual(data.get_supervisor_counts(), {'A': 1})
            data._SUPERVISOR_COUNTS_LOCAL['at'] -= data._SUPERVISOR_COUNTS_LOCAL_TTL + 1
            self.assertEqual(data.get_supervisor_counts(), {'A': 2})


class ConsoleNoiseTests(unittest.TestCase):
    def test_csp_allows_the_sites_own_analytics(self):
        d = {p.split(' ', 1)[0]: p for p in security._CSP.split('; ')}
        self.assertIn('https://static.cloudflareinsights.com', d['script-src'])
        self.assertIn('https://cloudflareinsights.com', d['connect-src'])
        self.assertIn('https://mc.yandex.ru', d['frame-src'])

    def test_guests_do_not_poll_notifications(self):
        js = _read('templates/base.html')
        block = js[js.index("fetch('/api/notifications/count')") - 600:
                   js.index("fetch('/api/notifications/count')")]
        self.assertIn("getElementById('notif-badge')", block)
        self.assertRegex(block, re.compile(r"if \(!b\) return;"))


if __name__ == '__main__':
    unittest.main()
