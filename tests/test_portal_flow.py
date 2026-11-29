"""Opt-in HTTP/DB acceptance test. Use freshly provisioned, disposable schemas only."""
import os
import secrets
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from web import db
from web.app import app


@unittest.skipUnless(os.getenv('ELECTIVE_DISPOSABLE_TEST') == '1', 'requires empty disposable DBs')
class PortalFlow(unittest.TestCase):
    def test_publish_and_reset_isolation(self):
        for area in ('live', 'sandbox'):
            with db.transaction(area) as cur:
                cur.execute('SELECT COUNT(*) AS n FROM students')
                self.assertEqual(cur.fetchone()['n'], 0, 'Fresh disposable schemas required')
        with db.transaction() as cur:
            cur.execute('SELECT COUNT(*) AS n FROM accounts')
            self.assertEqual(cur.fetchone()['n'], 0)
        password = secrets.token_urlsafe(16)
        teacher = app.test_client()
        runner = app.test_cli_runner()

        def provision(role, identity):
            rv = runner.invoke(args=['account', role, identity], input=f'{password}\n{password}\n')
            self.assertEqual(rv.exit_code, 0, rv.output)

        def post(client, path, **values):
            with client.session_transaction() as session:
                csrf = session['csrf']
            return client.post(path, data=dict(csrf=csrf, **values))

        def login(client, role, identity):
            self.assertEqual(client.get('/login').status_code, 200)
            rv = post(client, '/login', role=role, identity=identity, password=password)
            self.assertEqual(rv.location, '/')

        self.assertEqual(teacher.get('/api/students').status_code, 401)
        provision('teacher', 'lecturer')
        login(teacher, 'teacher', 'lecturer')
        self.assertEqual(teacher.get('/').status_code, 200)
        self.assertEqual(teacher.post('/teacher/open').status_code, 403)
        for i, name in enumerate(('First student', 'Second student'), 1):
            post(teacher, '/teacher/student', name=name, usn=f'U{i}', sr=f'R{i}', cgpa=str(10-i), department='CS', semester='5')
            provision('student', f'U{i}')
        for code in ['A', 'B', 'C']:
            post(teacher, '/teacher/course', course_code=code, course_name=code, description='Elective', capacity=1)
        end = datetime.now(timezone.utc) + timedelta(days=1)
        post(teacher, '/teacher/open', deadline=end.strftime('%Y-%m-%dT%H:%M'))
        state = teacher.get('/api/teacher/dashboard').get_json()['state']
        cid = state['cycle']['cycle_id']
        ids = [c['course_id'] for c in state['courses']]
        ranked = [ids[1], ids[0], ids[2]]
        students = [app.test_client(), app.test_client()]
        for i, client in enumerate(students, 1):
            login(client, 'student', f'R{i}')
            self.assertEqual(client.get('/').status_code, 200)
            for path in ['/api/teacher/dashboard', '/api/courses', '/api/student/1', '/sandbox']:
                self.assertEqual(client.get(path).status_code, 403)
            self.assertEqual(post(client, '/teacher/finalize', cycle_id=cid).status_code, 403)
            post(client, '/preferences', cycle_id=cid, course_id=ranked, confirmation='yes', student_id=100-i)
            post(client, '/preferences', cycle_id=cid, course_id=ranked[:1], confirmation='yes')
            self.assertEqual(client.get('/api/me').get_json()['state']['choices'], ranked)
        state = teacher.get('/api/me').get_json()['state']
        self.assertEqual([c['estimated_cutoff'] for c in state['courses']], ['8.00','9.00',None])
        post(teacher, '/teacher/finalize', cycle_id=cid, confirmation='yes')
        self.assertEqual(teacher.get('/api/me').get_json()['state']['cycle']['status'], 'open')
        # Advance the disposable cycle's clock without making the test wait for a real deadline.
        with db.transaction() as cur:
            cur.execute('UPDATE cycles SET opened_at=UTC_TIMESTAMP()-INTERVAL 2 DAY,deadline=UTC_TIMESTAMP()-INTERVAL 1 DAY WHERE cycle_id=%s', (cid,))
        post(students[0], '/preferences', cycle_id=cid, course_id=ids, confirmation='yes')
        self.assertEqual(students[0].get('/api/me').get_json()['state']['choices'], ranked)
        def publish(_):
            other = app.test_client()
            login(other, 'teacher', 'lecturer')
            return post(other, '/teacher/finalize', cycle_id=cid, confirmation='yes').status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(publish, range(2))), [302,302])
        report = teacher.get('/api/teacher/dashboard').get_json()['state']
        self.assertEqual([r['course_code'] for r in report['results']], ['B','A'])
        self.assertEqual([c['final_cutoff'] for c in report['courses']], ['8.00','9.00',None])
        personal = students[0].get('/api/me?student_id=2')
        self.assertNotIn(b'Second student', personal.data)
        self.assertNotIn(b'demand_by_rank', personal.data)
        self.assertNotIn(b'8.00', personal.data)
        self.assertEqual(students[1].get('/api/me').get_json()['state']['result']['preference_rank'], 2)
        self.assertEqual(teacher.get('/sandbox').status_code, 200)
        with teacher.session_transaction() as session:
            headers = {'X-CSRF-Token':session['csrf']}
        for dataset,count in [('10_students',10),('100_students',100)]:
            rv = teacher.post('/api/reset-database', json={'dataset':dataset}, headers=headers)
            self.assertEqual(rv.status_code, 200, rv.data)
            self.assertEqual(len(teacher.get('/api/students').get_json()), count)
            self.assertEqual(teacher.get('/api/me').get_json()['state']['results'], report['results'])
            trigger = teacher.post('/api/test-trigger', json={'course_id': 2}, headers=headers)
            self.assertTrue(trigger.get_json()['triggered'])
        post(teacher, '/teacher/course', course_id=ids[1], course_code='B', course_name='Revised B', description='Updated', capacity=5)
        post(teacher, '/teacher/open', deadline=end.strftime('%Y-%m-%dT%H:%M'))
        next_state = teacher.get('/api/me').get_json()['state']
        self.assertEqual(next_state['courses'][1]['previous']['final_cutoff'], '9.00')
        self.assertIsNone(next_state['courses'][1]['estimated_cutoff'])
        self.assertEqual(next_state['stats']['missing_count'], 2)
        self.assertEqual(teacher.get(f'/api/me?cycle_id={cid}').get_json()['state']['results'], report['results'])
        self.assertEqual(students[0].get(f'/?cycle_id={cid}').status_code, 200)
        old_cookie = students[0].get_cookie('session').value
        post(students[0], '/logout')
        students[0].set_cookie('session', old_cookie)
        self.assertEqual(students[0].get('/api/me').status_code, 401)
