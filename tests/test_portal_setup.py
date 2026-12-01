import unittest
from unittest.mock import MagicMock, call, patch

from web.app import app
from web import db


class PortalSetup(unittest.TestCase):
    def test_setup_live_loads_additive_sample_data(self):
        with patch('web.portal.db.run_script') as run_script:
            result = app.test_cli_runner().invoke(args=['setup-live'])

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn('Live schema and sample data ready.', result.output)
        self.assertEqual(run_script.call_args_list, [
            call('live', 'portal.sql'),
            call('live', 'portal_sample_data.sql'),
        ])

    def test_setup_sandbox_seeds_only_when_all_fixture_tables_are_empty(self):
        with patch('web.portal.db.run_sandbox_script') as run_script, \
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
        self.assertIn('100-student preference demo ready.', result.output)
        self.assertEqual(run_script.call_args_list, [
            call('schema.sql'),
            call('dataset_100_students.sql'),
        ])
        transaction.assert_called_once_with('sandbox')
        cursor.execute.assert_called_once()

    def test_setup_sandbox_preserves_existing_data(self):
        with patch('web.portal.db.run_sandbox_script') as run_script, \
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
        self.assertIn('existing sandbox data was preserved', result.output)
        self.assertEqual(run_script.call_args_list, [call('schema.sql')])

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
        self.assertNotIn('cycle_students', script)
        self.assertNotIn('DEMO100-', script)
        connection.commit.assert_called_once()


if __name__ == '__main__':
    unittest.main()
