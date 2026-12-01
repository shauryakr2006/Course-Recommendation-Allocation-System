"""Portal database access; importing this module never connects."""
import os
import re
from contextlib import contextmanager
from pathlib import Path

import pymysql

SQL = Path(__file__).resolve().parents[1] / 'sql'
DATABASES = {'live': 'elective_portal', 'sandbox': 'elective_sandbox'}
SCRIPTS = {'schema.sql', 'dataset_10_students.sql', 'dataset_100_students.sql'}
LEGACY_IMPORT_TABLES = (
    ('students', 'lab_students',
     ('student_id', 'name', 'email', 'semester', 'department', 'cgpa')),
    ('courses', 'lab_courses',
     ('course_id', 'course_code', 'course_name', 'credits', 'min_cgpa_required',
      'max_allocations', 'current_allocations', 'department')),
    ('course_tags', 'lab_course_tags', ('tag_id', 'tag_name')),
    ('course_tag_map', 'lab_course_tag_map', ('course_id', 'tag_id')),
    ('student_tag_preferences', 'lab_student_tag_preferences',
     ('student_id', 'tag_id', 'preference_rank')),
    ('student_course_preferences', 'lab_student_course_preferences',
     ('student_id', 'course_id', 'preference_rank', 'submitted_at')),
    ('allocations', 'lab_allocations',
     ('allocation_id', 'student_id', 'course_id', 'status', 'allocated_at')),
)
LEGACY_IDENTIFIERS = {
    'v_student_shortlist': 'lab_v_student_shortlist',
    'allocate_unallotted_fallback': 'lab_allocate_unallotted_fallback',
    'run_full_allocation_cycle': 'lab_run_full_allocation_cycle',
    'trg_before_allocation_insert': 'lab_trg_before_allocation_insert',
    'trg_after_allocation_insert': 'lab_trg_after_allocation_insert',
    'student_course_preferences': 'lab_student_course_preferences',
    'student_tag_preferences': 'lab_student_tag_preferences',
    'course_tag_map': 'lab_course_tag_map',
    'course_tags': 'lab_course_tags',
    'allocate_courses': 'lab_allocate_courses',
    'allocations': 'lab_allocations',
    'students': 'lab_students',
    'courses': 'lab_courses',
}


def namespace_legacy_sql(sql):
    for source, target in sorted(LEGACY_IDENTIFIERS.items(), key=lambda item: -len(item[0])):
        sql = re.sub(rf'\b{source}\b', target, sql, flags=re.IGNORECASE)
    return sql


def settings(area):
    if area not in DATABASES:
        raise ValueError(f'Unknown database area: {area}')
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
    if area != 'live' or filename not in {'portal.sql', 'portal_sample_data.sql'}:
        raise ValueError('Unknown setup script')
    sql = (SQL / filename).read_text(encoding='utf-8')
    _execute_script(area, sql)


def run_legacy_script(filename):
    if filename not in SCRIPTS:
        raise ValueError('Unknown setup script')
    sql = (SQL / filename).read_text(encoding='utf-8')
    sql = '\n'.join(line for line in sql.splitlines() if line.strip().upper() not in {
        'CREATE DATABASE IF NOT EXISTS COURSE_RECOMMENDATION_SYSTEM;',
        'USE COURSE_RECOMMENDATION_SYSTEM;',
    })
    sql = re.sub(r'\bTRUNCATE\s+TABLE\b', 'DELETE FROM', sql, flags=re.IGNORECASE)
    _execute_script('live', namespace_legacy_sql(sql))


def _execute_script(area, sql):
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
    """Compatibility alias for importing legacy scripts into the shared live database."""
    run_legacy_script(filename)


def migrate_legacy_data():
    """Copy the old sandbox's rows into empty, namespaced tables in the live database."""
    source = connect('sandbox')
    try:
        source_rows = {}
        with source.cursor() as cursor:
            for source_table, _target_table, columns in LEGACY_IMPORT_TABLES:
                cursor.execute(
                    f'SELECT {", ".join(f"`{column}`" for column in columns)} '
                    f'FROM `{source_table}`'
                )
                source_rows[source_table] = cursor.fetchall()
    finally:
        source.close()

    counts = {}
    with transaction('live') as cursor:
        for _source_table, target_table, _columns in LEGACY_IMPORT_TABLES:
            cursor.execute(f'SELECT COUNT(*) AS row_count FROM `{target_table}`')
            counts[target_table] = cursor.fetchone()['row_count']
        if any(counts.values()):
            raise RuntimeError('Legacy namespace is not empty; refusing to merge source rows.')

        for source_table, target_table, columns in LEGACY_IMPORT_TABLES:
            rows = source_rows[source_table]
            if not rows:
                continue
            column_sql = ', '.join(f'`{column}`' for column in columns)
            placeholders = ', '.join(['%s'] * len(columns))
            cursor.executemany(
                f'INSERT INTO `{target_table}` ({column_sql}) VALUES ({placeholders})',
                [tuple(row[column] for column in columns) for row in rows],
            )
    return {target_table: len(source_rows[source_table])
            for source_table, target_table, _columns in LEGACY_IMPORT_TABLES}
