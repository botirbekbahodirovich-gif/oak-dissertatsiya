"""Startup check: is the database schema up to date with migrations/?

The application no longer creates tables or columns at runtime; the schema is
owned by migrations/*.sql and applied by hand with scripts/migrate.py
(deploy policy: migration_mode=manual-only). This module only *reads* the
schema_migrations ledger and logs loudly when files are pending or changed,
so a missed migration shows up in the log at boot instead of as 500 errors
on whichever page first touches the missing column.
"""
import hashlib
import os
import re

MIGRATIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              'migrations')


def migration_files(directory=MIGRATIONS_DIR):
    """Same order as scripts/migrate.py: numbered (NNN_*) first, then the rest."""
    names = [n for n in os.listdir(directory) if n.endswith('.sql')]
    numbered = sorted(n for n in names if re.match(r'^\d{3}_', n))
    return numbered + sorted(n for n in names if n not in numbered)


def _checksum(name, directory=MIGRATIONS_DIR):
    with open(os.path.join(directory, name), 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def schema_status(cur, directory=MIGRATIONS_DIR):
    """Return {'ledger': bool, 'pending': [...], 'changed': [...]} (read-only)."""
    cur.execute("SELECT to_regclass('schema_migrations') IS NOT NULL")
    if not cur.fetchone()[0]:
        return {'ledger': False, 'pending': migration_files(directory), 'changed': []}
    cur.execute('SELECT filename, checksum FROM schema_migrations')
    applied = {r[0]: r[1] for r in cur.fetchall()}
    pending, changed = [], []
    for name in migration_files(directory):
        if name not in applied:
            pending.append(name)
        elif applied[name] != _checksum(name, directory):
            changed.append(name)
    return {'ledger': True, 'pending': pending, 'changed': changed}


def log_schema_status(get_connection, logger):
    """Log pending/changed migrations once at startup. Never raises."""
    try:
        conn = get_connection()
    except Exception as exc:  # no DB (tests, local without DATABASE_URL)
        logger.info('schema check skipped: %s', exc)
        return None
    try:
        with conn.cursor() as cur:
            status = schema_status(cur)
        conn.rollback()
    except Exception as exc:
        logger.warning('schema check failed: %s', exc)
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass
    if not status['ledger']:
        logger.error('SCHEMA: schema_migrations ledger is missing — run '
                     '`python scripts/migrate.py detect` and record a baseline '
                     '(see docs/migrations.md)')
    elif status['pending'] or status['changed']:
        logger.error('SCHEMA: %d pending migration(s) %s, %d changed %s — run '
                     '`python scripts/migrate.py status`',
                     len(status['pending']), status['pending'],
                     len(status['changed']), status['changed'])
    return status
