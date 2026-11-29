"""Separate live and disposable databases; importing this module never connects."""
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

import pymysql

SQL = Path(__file__).resolve().parents[1] / 'sql'
DATABASES = {'live': 'elective_portal', 'sandbox': 'elective_sandbox'}
SCRIPTS = {'schema.sql', 'dataset_10_students.sql', 'dataset_100_students.sql'}


def settings(area):
    prefix = 'PORTAL_' if area == 'live' else 'SANDBOX_'
    return dict(host=os.getenv('MYSQL_HOST', '127.0.0.1'), port=int(os.getenv('MYSQL_PORT', '3306')),
                unix_socket=os.getenv('MYSQL_SOCKET'), database=DATABASES[area],
                user=os.getenv(prefix + 'DB_USER', DATABASES[area]),
                password=os.getenv(prefix + 'DB_PASSWORD', ''))


def connect(area):
    return pymysql.connect(**settings(area), charset='utf8mb4',
                           cursorclass=pymysql.cursors.DictCursor, connect_timeout=5,
                           init_command="SET time_zone = '+00:00'")


@contextmanager
def transaction(area='live'):
    with connect(area) as conn:
        try:
            with conn.cursor() as cur:
                yield cur
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def run_script(area, filename):
    cfg = settings(area)
    if filename not in (SCRIPTS if area == 'sandbox' else {'portal.sql'}):
        raise ValueError('Unknown setup script')
    sql = (SQL / filename).read_text(encoding='utf-8')
    if area == 'sandbox':
        # Original lab scripts explicitly select the legacy database. Never execute those directives.
        sql = '\n'.join(line for line in sql.splitlines() if line.strip() not in {
            'CREATE DATABASE IF NOT EXISTS course_recommendation_system;', 'USE course_recommendation_system;'})
    cmd = [os.getenv('MYSQL_BIN', 'mysql'), '--no-defaults', '--default-character-set=utf8mb4',
           '--user=' + cfg['user'], '--database=' + cfg['database']]
    if cfg['unix_socket']:
        cmd += ['--protocol=SOCKET', '--socket=' + cfg['unix_socket']]
    else:
        cmd += ['--protocol=TCP', '--host=' + cfg['host'], '--port=' + str(cfg['port'])]
    proc = subprocess.run(cmd, input=sql, text=True, capture_output=True,
                          env={**os.environ, 'MYSQL_PWD': cfg['password']}, timeout=90)
    if proc.returncode:
        raise RuntimeError(f'{filename} failed on {cfg["database"]}; verify database version and grants.')


def run_sandbox_script(filename):
    run_script('sandbox', filename)
