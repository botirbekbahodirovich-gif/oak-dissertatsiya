"""Cron jobs call the API with curl and the REMINDERS_API_KEY header.

api_protection() blocks user agents that contain "curl". Before this test the
block ran even for our own cron calls, so the Smart Eslatmalar workflow got
403 "Automated access blocked" on every run. A request with the right key must
pass the user-agent block; any other curl request must still be blocked.
"""
import os
import unittest

os.environ.setdefault('APP_ENV', 'testing')
os.environ.setdefault('SESSION_SECRET', 'api-cron-access-test-secret')

from app import app  # noqa: E402

PROBE = '/api/v1/__cron_access_probe'
CURL = {'User-Agent': 'curl/8.5.0'}
BLOCKED = 'Automated access blocked'


class CronAccessTests(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.get('REMINDERS_API_KEY')
        os.environ['REMINDERS_API_KEY'] = 'cron-test-key'
        self.client = app.test_client()

    def tearDown(self):
        if self._old is None:
            os.environ.pop('REMINDERS_API_KEY', None)
        else:
            os.environ['REMINDERS_API_KEY'] = self._old

    def _post(self, **headers):
        return self.client.post(PROBE, headers={**CURL, **headers})

    def test_curl_with_valid_key_passes_the_user_agent_block(self):
        resp = self._post(**{'X-API-Key': 'cron-test-key'})
        self.assertNotIn(BLOCKED, resp.get_data(as_text=True))

    def test_curl_without_key_is_blocked(self):
        resp = self._post()
        self.assertEqual(resp.status_code, 403)
        self.assertIn(BLOCKED, resp.get_data(as_text=True))

    def test_curl_with_wrong_key_is_blocked(self):
        resp = self._post(**{'X-API-Key': 'wrong'})
        self.assertEqual(resp.status_code, 403)
        self.assertIn(BLOCKED, resp.get_data(as_text=True))

    def test_empty_server_key_never_opens_the_block(self):
        os.environ['REMINDERS_API_KEY'] = ''
        resp = self._post(**{'X-API-Key': ''})
        self.assertEqual(resp.status_code, 403)
        self.assertIn(BLOCKED, resp.get_data(as_text=True))


if __name__ == '__main__':
    unittest.main()
