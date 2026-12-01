import re
import unittest
from decimal import Decimal
from unittest.mock import MagicMock, call, patch

from flask import g

from web.app import app, reset_database
from web import db, portal


class PortalSetup(unittest.TestCase):
    def test_setup_live_loads_additive_sample_data(self):
        with patch('web.portal.db.run_script') as run_script, \
                patch('web.portal.db.run_legacy_script') as run_legacy_script, \
                patch('web.portal.db.transaction') as transaction:
            cursor = MagicMock()
            transaction.return_value.__enter__.return_value = cursor
            cursor.fetchone.return_value = {
                'allocations': 0,
                'course_preferences': 0,
                'tag_preferences': 0,
                'course_tag_map': 0,
                'course_tags': 0,
                'courses': 0,
                'students': 0,
            }
            result = app.test_cli_runner().invoke(args=['setup-live'])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('Live schema and sample data ready.', result.output)
        self.assertIn('Legacy mode seeded with 100 students.', result.output)
        self.assertEqual(run_script.call_args_list, [
            call('live', 'portal.sql'),
            call('live', 'portal_sample_data.sql'),
        ])
        self.assertEqual(run_legacy_script.call_args_list, [
            call('schema.sql'),
            call('dataset_100_students.sql'),
        ])
        transaction.assert_called_once_with()
        cursor.execute.assert_called_once()

    def test_setup_sandbox_seeds_only_when_all_fixture_tables_are_empty(self):
        with patch('web.portal.db.run_legacy_script') as run_script, \
                patch('web.portal.db.transaction') as transaction:
            cursor = MagicMock()
            transaction.return_value.__enter__.return_value = cursor
            cursor.fetchone.return_value = {
                'allocations': 0,
                'course_preferences': 0,
                'tag_preferences': 0,
                'course_tag_map': 0,
                'course_tags': 0,
                'courses': 0,
                'students': 0,
            }
            result = app.test_cli_runner().invoke(args=['setup-sandbox'])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('Legacy mode seeded with 100 students.', result.output)
        self.assertEqual(run_script.call_args_list, [
            call('schema.sql'),
            call('dataset_100_students.sql'),
        ])
        transaction.assert_called_once_with()
        cursor.execute.assert_called_once()

    def test_setup_sandbox_preserves_existing_data(self):
        with patch('web.portal.db.run_legacy_script') as run_script, \
                patch('web.portal.db.transaction') as transaction:
            cursor = MagicMock()
            transaction.return_value.__enter__.return_value = cursor
            cursor.fetchone.return_value = {
                'allocations': 0,
                'course_preferences': 0,
                'tag_preferences': 0,
                'course_tag_map': 0,
                'course_tags': 0,
                'courses': 1,
                'students': 0,
            }
            result = app.test_cli_runner().invoke(args=['setup-sandbox'])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('Existing legacy-mode data was preserved.', result.output)
        self.assertEqual(run_script.call_args_list, [call('schema.sql')])

    def test_legacy_sql_uses_namespaced_tables_and_routines(self):
        namespaced = db.namespace_legacy_sql(
            'SELECT * FROM students JOIN courses; '
            'CALL run_full_allocation_cycle(); '
            'SELECT * FROM v_student_shortlist; '
            'SELECT student_id FROM allocations;'
        )

        self.assertIn('FROM lab_students JOIN lab_courses', namespaced)
        self.assertIn('CALL lab_run_full_allocation_cycle()', namespaced)
        self.assertIn('FROM lab_v_student_shortlist', namespaced)
        self.assertIn('FROM lab_allocations', namespaced)
        self.assertIn('student_id', namespaced)

    def test_legacy_fixture_runs_against_live_database_with_namespaced_rows(self):
        connection = MagicMock()
        cursor = MagicMock()
        with patch('web.db.connect') as connect:
            connect.return_value.__enter__.return_value = connection
            connection.cursor.return_value.__enter__.return_value = cursor
            db.run_legacy_script('dataset_100_students.sql')

        connect.assert_called_once_with('live')
        script = '\n'.join(entry.args[0] for entry in cursor.execute.call_args_list)
        self.assertIn('DELETE FROM lab_allocations', script)
        self.assertIn('INSERT INTO lab_students', script)
        self.assertIn('CALL lab_run_full_allocation_cycle()', script)
        self.assertNotIn('TRUNCATE TABLE', script)
        self.assertNotIn('USE course_recommendation_system', script)
        connection.commit.assert_called_once()

    def test_legacy_schema_installs_only_namespaced_objects(self):
        connection = MagicMock()
        cursor = MagicMock()
        with patch('web.db.connect') as connect:
            connect.return_value.__enter__.return_value = connection
            connection.cursor.return_value.__enter__.return_value = cursor
            db.run_legacy_script('schema.sql')

        script = '\n'.join(entry.args[0] for entry in cursor.execute.call_args_list)
        self.assertIn('CREATE TABLE IF NOT EXISTS lab_students', script)
        self.assertIn('CREATE OR REPLACE VIEW lab_v_student_shortlist', script)
        self.assertIn('CREATE TRIGGER lab_trg_before_allocation_insert', script)
        self.assertIn('CREATE PROCEDURE lab_run_full_allocation_cycle', script)
        self.assertNotIn('CREATE TABLE IF NOT EXISTS students', script)
        connection.commit.assert_called_once()

    def test_student_tag_update_uses_authenticated_student_id(self):
        cursor = MagicMock()
        cursor.fetchall.return_value = [{'tag_id': 2}, {'tag_id': 5}]
        with app.test_request_context(
                '/student/tags',
                method='POST',
                data={'tag_id': ['5', '2'], 'student_id': '999'}):
            g.account = {'role': 'student', 'student_id': 37}
            with patch('web.portal.db.transaction') as transaction:
                transaction.return_value.__enter__.return_value = cursor
                response = portal.student_tags()

        self.assertEqual(response.status_code, 302)
        cursor.execute.assert_any_call(
            'DELETE FROM portal_student_tag_preferences WHERE student_id=%s',
            (37,),
        )
        cursor.executemany.assert_called_once_with(
            'INSERT INTO portal_student_tag_preferences(student_id,tag_id,preference_rank) VALUES(%s,%s,%s)',
            [(37, 2, 1), (37, 5, 2)],
        )

    def test_teacher_course_edit_saves_tag_filter_and_cgpa_threshold(self):
        cursor = MagicMock()
        cursor.fetchall.return_value = [{'tag_id': 2}, {'tag_id': 5}]
        with app.test_request_context(
                '/teacher/course',
                method='POST',
                data={
                    'course_id': '8',
                    'course_code': 'NEW101',
                    'course_name': 'New elective',
                    'description': 'A new course',
                    'capacity': '12',
                    'min_cgpa_required': '7.25',
                    'tag_id': ['5', '2'],
                }):
            with patch('web.portal.db.transaction') as transaction:
                transaction.return_value.__enter__.return_value = cursor
                response = portal.course_record()

        self.assertEqual(response.status_code, 302)
        cursor.execute.assert_any_call(
            'INSERT INTO portal_course_eligibility(course_id,min_cgpa_required) VALUES(%s,%s) '
            'ON DUPLICATE KEY UPDATE min_cgpa_required=VALUES(min_cgpa_required)',
            (8, Decimal('7.25')),
        )
        cursor.executemany.assert_called_once_with(
            'INSERT INTO portal_course_tag_map(course_id,tag_id) VALUES(%s,%s)',
            [(8, 2), (8, 5)],
        )

    def test_existing_sandbox_rows_copy_to_empty_namespace(self):
        source = MagicMock()
        source_cursor = MagicMock()
        source.cursor.return_value.__enter__.return_value = source_cursor
        source_cursor.fetchall.side_effect = [
            [{column: 1 for column in columns}]
            for _source_table, _target_table, columns in db.LEGACY_IMPORT_TABLES
        ]
        target_cursor = MagicMock()
        target_cursor.fetchone.side_effect = [{'row_count': 0}] * len(db.LEGACY_IMPORT_TABLES)

        with patch('web.db.connect', return_value=source) as connect, \
                patch('web.db.transaction') as transaction:
            transaction.return_value.__enter__.return_value = target_cursor
            counts = db.migrate_legacy_data()

        connect.assert_called_once_with('sandbox')
        source.close.assert_called_once()
        transaction.assert_called_once_with('live')
        self.assertEqual(len(target_cursor.executemany.call_args_list), len(db.LEGACY_IMPORT_TABLES))
        self.assertTrue(all(
            call.args[0].startswith('INSERT INTO `lab_')
            for call in target_cursor.executemany.call_args_list
        ))
        self.assertEqual(sum(counts.values()), len(db.LEGACY_IMPORT_TABLES))

    def test_existing_sandbox_migration_refuses_nonempty_target(self):
        source = MagicMock()
        source.cursor.return_value.__enter__.return_value = MagicMock()
        source.cursor.return_value.__enter__.return_value.fetchall.return_value = []
        target_cursor = MagicMock()
        target_cursor.fetchone.side_effect = (
            [{'row_count': 1}] + [{'row_count': 0}] * (len(db.LEGACY_IMPORT_TABLES) - 1)
        )

        with patch('web.db.connect', return_value=source), \
                patch('web.db.transaction') as transaction:
            transaction.return_value.__enter__.return_value = target_cursor
            with self.assertRaisesRegex(RuntimeError, 'refusing to merge'):
                db.migrate_legacy_data()

        target_cursor.executemany.assert_not_called()

    def test_student_cannot_open_legacy_database_workspace(self):
        client = app.test_client()
        with client.session_transaction() as session:
            session.update(token='student-token', csrf='csrf-token')
        cursor = MagicMock()
        cursor.fetchone.return_value = {
            'account_id': 1,
            'role': 'student',
            'student_id': 37,
        }

        with patch('web.portal.db.transaction') as transaction:
            transaction.return_value.__enter__.return_value = cursor
            response = client.get('/teacher/lab')

        self.assertEqual(response.status_code, 403)

    def test_live_sample_sql_is_allowlisted_and_additive(self):
        connection = MagicMock()
        cursor = MagicMock()
        with patch('web.db.connect') as connect:
            connect.return_value.__enter__.return_value = connection
            connection.cursor.return_value.__enter__.return_value = cursor
            db.run_script('live', 'portal_sample_data.sql')

        statements = [entry.args[0] for entry in cursor.execute.call_args_list]
        script = '\n'.join(statements)
        self.assertIn('INSERT IGNORE INTO students', script)
        self.assertIn('INSERT IGNORE INTO courses', script)
        student_rows = re.findall(
            r"\('([^']+)', '([^']+)', '([^']+)', ([0-9.]+), '([^']+)', '([^']+)'\)",
            script,
        )
        self.assertEqual(len(student_rows), 110)
        self.assertEqual(sum(row[1].startswith('DEMO-USN-') for row in student_rows), 10)
        self.assertEqual(sum(row[1].startswith('DEMO100-USN-') for row in student_rows), 100)
        self.assertEqual(len({row[1] for row in student_rows}), 110)
        self.assertEqual(len({row[2] for row in student_rows}), 110)
        course_seed = next(
            statement for statement in statements
            if statement.startswith('INSERT IGNORE INTO courses ')
        )
        self.assertEqual(len(re.findall(r"\('24CS\d{3}',", course_seed)), 7)
        self.assertIn('INSERT IGNORE INTO portal_tags', script)
        self.assertIn('INSERT IGNORE INTO portal_course_tag_map', script)
        self.assertIn('INSERT IGNORE INTO portal_student_tag_preferences', script)
        self.assertIn('INSERT INTO cycles', script)
        self.assertIn('INSERT INTO cycle_students', script)
        self.assertIn('INSERT INTO cycle_courses', script)
        self.assertIn('INSERT INTO cycle_choices', script)
        self.assertIn("WHERE s.usn LIKE 'DEMO-USN-%'", script)
        self.assertIn('WHERE NOT EXISTS (SELECT 1 FROM cycles)', script)
        self.assertIn('MOD(offering.course_rank - roster.student_rank + offering_count.course_count', script)
        self.assertIn('COALESCE(SUM(capacity), 0)', script)
        self.assertNotIn('INSERT INTO accounts', script)
        self.assertNotIn('INSERT INTO cycle_results', script)
        connection.commit.assert_called_once()

    def test_sandbox_reset_logs_database_failure(self):
        with app.test_request_context(
                '/api/reset-database',
                method='POST',
                json={'dataset': '100_students'}):
            with patch('web.app.run_legacy_script', side_effect=RuntimeError('database detail')), \
                    patch.object(app.logger, 'exception') as log_exception:
                response, status = reset_database()

        self.assertEqual(status, 500)
        self.assertEqual(response.get_json()['error'], 'Legacy allocation operation failed')
        log_exception.assert_called_once_with('Legacy dataset reset failed')


if __name__ == '__main__':
    unittest.main()
