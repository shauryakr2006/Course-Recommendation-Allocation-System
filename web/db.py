"""Separate live and disposable databases; importing this module never connects."""
import os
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
    if filename not in (SCRIPTS if area == 'sandbox' else {'portal.sql', 'portal_sample_data.sql'}):
        raise ValueError('Unknown setup script')
    sql = (SQL / filename).read_text(encoding='utf-8')
    if area == 'sandbox':
        # Original lab scripts explicitly select the legacy database. Never execute those directives.
        sql = '\n'.join(line for line in sql.splitlines() if line.strip() not in {
            'CREATE DATABASE IF NOT EXISTS course_recommendation_system;', 'USE course_recommendation_system;'})
    # Execute through PyMySQL instead of a platform-specific mysql.exe/cmd.exe
    # wrapper. DELIMITER is a mysql-client directive, so honor it while keeping
    # semicolons inside stored routines intact.
    delimiter = ';'
    statement = []
    with connect(area) as conn:
        try:
            with conn.cursor() as cursor:
                for line in sql.splitlines():
                    stripped = line.strip()
                    if stripped.upper().startswith('DELIMITER '):
                        delimiter = stripped.split(None, 1)[1]
                        continue
                    statement.append(line)
                    if stripped.endswith(delimiter):
                        command = '\n'.join(statement).strip()
                        statement.clear()
                        command = command[:-len(delimiter)].strip()
                        if command:
                            cursor.execute(command)
                remaining = '\n'.join(statement).strip()
                if remaining:
                    cursor.execute(remaining)
            conn.commit()
        except Exception:
            conn.rollback()
            raise


def run_sandbox_script(filename):
    run_script('sandbox', filename)
