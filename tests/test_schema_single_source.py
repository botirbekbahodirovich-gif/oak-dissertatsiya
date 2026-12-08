"""migrations/ is the only place that defines the database schema.

The application used to create ~450 tables/columns/indexes at runtime
(_ensure_schema helpers, app._run_startup_migrations). They now live in
migrations/000_runtime_schema_baseline.sql; these tests keep DDL from
creeping back into request-time code.
"""
import ast
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIGRATIONS = os.path.join(ROOT, 'migrations')

DDL = re.compile(r'^\s*(CREATE\s+(UNIQUE\s+)?(TABLE|INDEX|EXTENSION|VIEW|FUNCTION|TRIGGER|SEQUENCE)'
                 r'|CREATE\s+OR\s+REPLACE|ALTER\s+TABLE|DROP\s+(TABLE|INDEX|VIEW)|DO\s+\$\$)',
                 re.I)
# Not application code: hand-run tools and one-off scripts.
SKIP_DIRS = {'.git', 'tests', 'scripts', 'migrations', 'static', 'templates',
             'venv', '.venv', 'node_modules', 'deploy', 'docs', 'data', 'flask_cache'}
SKIP_FILES = {'migrate_columns.py', 'migrate_institutions.py'}


def _app_files():
    for d, dirs, files in os.walk(ROOT):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith('.')]
        for f in files:
            if f.endswith('.py') and f not in SKIP_FILES:
                yield os.path.join(d, f)


def _strings(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.lineno, node.value
        elif isinstance(node, ast.JoinedStr):
            yield node.lineno, ''.join(v.value if isinstance(v, ast.Constant) else '{}'
                                       for v in node.values)


class NoRuntimeDDLTests(unittest.TestCase):
    def test_application_code_issues_no_ddl(self):
        hits = []
        for path in _app_files():
            with open(path, encoding='utf-8') as fh:
                tree = ast.parse(fh.read())
            # docstrings may mention DDL; only flag strings that start with it
            for lineno, text in _strings(tree):
                if DDL.match(text):
                    hits.append(f'{os.path.relpath(path, ROOT)}:{lineno}: {text.strip()[:70]}')
        self.assertEqual(hits, [], 'schema changes belong in migrations/*.sql:\n' + '\n'.join(hits))

    def test_nothing_calls_the_removed_schema_helpers(self):
        # Scripts included: a hand-run script calling a removed helper fails
        # only when someone runs it, long after the change was merged.
        removed = re.compile(r'\b(_ensure_schema|_ensure_prefs_schema|_ensure_dashboard_schema'
                             r'|_ensure_user_type_column|ensure_identity_schema'
                             r'|_ensure_extra_columns|_run_startup_migrations)\s*\('
                             r'|\b(persistence|saved_queries|scheduler_persistence'
                             r'|journal_check)\.ensure_schema\s*\(')
        hits = []
        for d, dirs, files in os.walk(ROOT):
            dirs[:] = [x for x in dirs if x not in {'.git', 'tests', 'venv', '.venv',
                                                    'node_modules', 'flask_cache'}]
            for f in files:
                if f.endswith('.py'):
                    path = os.path.join(d, f)
                    with open(path, encoding='utf-8') as fh:
                        for n, line in enumerate(fh, 1):
                            code = line.split('#', 1)[0]
                            if removed.search(code) and not code.lstrip().startswith('def '):
                                hits.append(f'{os.path.relpath(path, ROOT)}:{n}: {line.strip()}')
        self.assertEqual(hits, [], '\n'.join(hits))


class BaselineMigrationTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(MIGRATIONS, '000_runtime_schema_baseline.sql'),
                  encoding='utf-8') as fh:
            self.sql = fh.read()

    def test_baseline_sorts_first(self):
        from utils.schema_status import migration_files
        self.assertEqual(migration_files()[0], '000_runtime_schema_baseline.sql')

    def test_baseline_creates_the_core_tables(self):
        for table in ('users', 'dissertations', 'olim_profiles', 'universities',
                      'journals', 'grants', 'conferences', 'notifications'):
            self.assertRegex(self.sql, rf'CREATE TABLE IF NOT EXISTS {table} \(')

    def test_baseline_is_idempotent(self):
        body = re.sub(r'--[^\n]*', '', self.sql)
        for stmt in re.findall(r'^(CREATE (?:UNIQUE )?(?:TABLE|INDEX)\b[^\n]*)', body, re.M):
            self.assertIn('IF NOT EXISTS', stmt, stmt)
        for stmt in re.findall(r'^(ALTER TABLE[^\n]*ADD COLUMN[^\n]*)', body, re.M):
            self.assertIn('IF NOT EXISTS', stmt, stmt)


class SchemaStatusTests(unittest.TestCase):
    class _Cur:
        def __init__(self, ledger, rows):
            self.ledger, self.rows, self._last = ledger, rows, None

        def execute(self, sql, params=None):
            self._last = sql

        def fetchone(self):
            return (self.ledger,)

        def fetchall(self):
            return self.rows

    def test_missing_ledger_reports_everything_pending(self):
        from utils.schema_status import migration_files, schema_status
        st = schema_status(self._Cur(False, []))
        self.assertFalse(st['ledger'])
        self.assertEqual(st['pending'], migration_files())

    def test_pending_and_changed_files_are_reported(self):
        from utils.schema_status import _checksum, migration_files, schema_status
        files = migration_files()
        rows = [(n, _checksum(n)) for n in files[1:]]
        rows[0] = (rows[0][0], '0' * 64)
        st = schema_status(self._Cur(True, rows))
        self.assertEqual(st['pending'], [files[0]])
        self.assertEqual(st['changed'], [files[1]])

    def test_log_never_raises_without_a_database(self):
        from utils.schema_status import log_schema_status

        def boom():
            raise RuntimeError('no db')

        class _Log:
            def __getattr__(self, name):
                return lambda *a, **k: None

        self.assertIsNone(log_schema_status(boom, _Log()))


if __name__ == '__main__':
    unittest.main()
