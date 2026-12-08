"""Scheduled jobs that touch the database run on the VM, not on GitHub.

The database lives on the VM; a GitHub-hosted runner cannot reach it. The
weekly conference import used to run in GitHub Actions with a DATABASE_URL
secret pointing at the old Neon instance and failed on every run. It now runs
from cron on the VM (deploy/conferences_sync.sh).
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, '.github', 'workflows')
SYNC = os.path.join(ROOT, 'deploy', 'conferences_sync.sh')
INSTALL = os.path.join(ROOT, 'deploy', 'install_conferences_cron.sh')


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


class WorkflowsDoNotTouchTheDatabaseTests(unittest.TestCase):
    def test_no_workflow_uses_a_database_secret(self):
        for name in os.listdir(WORKFLOWS):
            text = _read(os.path.join(WORKFLOWS, name))
            for secret in ('DATABASE_URL', 'POSTGRES_URL'):
                self.assertNotIn(f'secrets.{secret}', text, f'{name} uses secrets.{secret}')

    def test_no_workflow_installs_a_database_driver(self):
        for name in os.listdir(WORKFLOWS):
            self.assertNotIn('psycopg', _read(os.path.join(WORKFLOWS, name)), name)


class ConferenceSyncScriptTests(unittest.TestCase):
    def setUp(self):
        self.sync = _read(SYNC)
        self.install = _read(INSTALL)

    def test_imports_then_dispatches(self):
        imp = self.sync.index('scripts/scrape_conferences_intl.py')
        disp = self.sync.index('/api/v1/conferences/dispatch-alerts')
        self.assertLess(imp, disp)

    def test_stops_on_failure(self):
        self.assertIn('set -euo pipefail', self.sync)

    def test_api_key_is_not_on_the_command_line(self):
        self.assertNotRegex(self.sync, r'-H\s+["\']X-API-Key:\s*\$')
        self.assertIn('-H @-', self.sync)

    def test_cron_runs_weekly_on_monday_0300(self):
        self.assertRegex(self.install, r'\n0 3 \* \* 1 \S+ /bin/bash \S+/deploy/conferences_sync\.sh')

    def test_installer_touches_only_its_own_cron_file(self):
        targets = set(re.findall(r'/etc/cron\.d/[\w-]+', self.install))
        self.assertEqual(targets, {'/etc/cron.d/conferences-sync'})

    def test_job_runs_as_the_owner_of_env_not_the_sudo_caller(self):
        # .env is mode 600 and owned by the app's service user; the admin who
        # runs sudo usually cannot read it.
        self.assertIn('DEPLOY_USER="${RUN_AS:-$(stat -c %U "$APP_DIR/.env")}"', self.install)
        self.assertNotIn('SUDO_USER', self.install)
        self.assertIn("test -r '$APP_DIR/.env'", self.install)

    def test_no_secret_is_written_into_the_cron_file(self):
        self.assertNotIn('DATABASE_URL', self.install)
        self.assertNotIn('REMINDERS_API_KEY', self.install)


if __name__ == '__main__':
    unittest.main()
