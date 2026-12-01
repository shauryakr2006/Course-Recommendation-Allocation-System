"""Live portal routes. The legacy Flask endpoints are teacher-only by default."""
import hashlib
import os
import secrets
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

import click
import pymysql
from flask import (Blueprint, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

if __package__:
    from . import cycles, db
else:
    import cycles, db

bp = Blueprint('portal', __name__)
DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(24))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def is_api():
    return request.path.startswith('/api/')


def text(key, limit, required=True):
    value = request.form.get(key, '').strip()
    if (required and not value) or len(value) > limit:
        raise ValueError(f'Check the {key.replace("_", " ")} field.')
    return value or None


def number(key):
    try:
        value = int(request.form.get(key, ''))
        if not 0 < value <= 2147483647:
            raise ValueError
        return value
    except ValueError:
        raise ValueError(f'Invalid {key.replace("_", " ")}.') from None


def deadline():
    try:
        return datetime.strptime(request.form.get('deadline', ''), '%Y-%m-%dT%H:%M')
    except ValueError:
        raise ValueError('Enter a valid deadline in UTC.') from None


def find_student(cur, identity):
    cur.execute('SELECT student_id FROM students WHERE usn=%s OR sr=%s', (identity, identity))
    rows = cur.fetchall()
    return rows[0]['student_id'] if len(rows) == 1 else None


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'GET':
        return render_template('login.html')
    identity = request.form.get('identity', '').strip()
    role = request.form.get('role')
    with db.transaction() as cur:
        if role == 'student':
            sid = find_student(cur, identity)
            cur.execute("SELECT * FROM accounts WHERE student_id=%s AND role='student'", (sid,))
        else:
            cur.execute("SELECT * FROM accounts WHERE username=%s AND role='teacher'", (identity,))
        account = cur.fetchone()
        correct = check_password_hash(account['password_hash'] if account else DUMMY_HASH,
                                      request.form.get('password', ''))
        if not correct or not account or account['role'] != role:
            flash('Login failed. Check your portal identifier, password, and selected role.', 'error')
            return render_template('login.html'), 401
        token = secrets.token_urlsafe(32)
        cur.execute('DELETE FROM web_sessions WHERE token_hash=%s OR expires_at<=UTC_TIMESTAMP()',
                    (digest(session.get('token', '')),))
        cur.execute('INSERT INTO web_sessions(token_hash,account_id,expires_at) VALUES(%s,%s,UTC_TIMESTAMP()+INTERVAL 4 HOUR)',
                    (digest(token), account['account_id']))
    session.clear()
    session.update(token=token, csrf=secrets.token_urlsafe(32))
    session.permanent = True
    return redirect(url_for('portal.home'))


@bp.post('/logout')
def logout():
    with db.transaction() as cur:
        cur.execute('DELETE FROM web_sessions WHERE token_hash=%s', (digest(session['token']),))
    session.clear()
    return redirect(url_for('portal.login'))


@bp.get('/api/teacher/dashboard')
@bp.get('/api/me')
@bp.get('/')
def home():
    sid = g.account['student_id'] if g.account['role'] == 'student' else None
    cid = request.args.get('cycle_id', type=int)
    with db.transaction() as cur:
        state = cycles.dashboard(cur, student_id=sid, cycle_id=cid)
        if g.account['role'] == 'student':
            cur.execute('SELECT name,usn,sr,cgpa,department,semester FROM students WHERE student_id=%s', (sid,))
            context = dict(student=cur.fetchone(), state=state)
            return jsonify(context) if is_api() else render_template('student.html', **context)
        cur.execute('SELECT student_id,name,usn,sr,cgpa,department,semester FROM students ORDER BY name')
        students = cur.fetchall()
        cur.execute('SELECT * FROM courses ORDER BY course_code')
        context = dict(students=students, courses=cur.fetchall(), state=state)
        return jsonify(context) if is_api() else render_template('teacher.html', **context)


@bp.post('/preferences')
def preferences():
    if request.form.get('confirmation') != 'yes':
        raise ValueError('Confirm the ranked order before submitting.')
    try:
        order = [int(value) for value in request.form.getlist('course_id')]
    except ValueError:
        raise ValueError('Invalid course in ranking.') from None
    with db.transaction() as cur:
        cycles.submit(cur, number('cycle_id'), g.account['student_id'], order)
    flash('Your ranked preferences have been saved.', 'success')
    return redirect(url_for('portal.home'))


@bp.post('/teacher/student')
def student_record():
    name, usn, sr = text('name', 100), text('usn', 32, False), text('sr', 32, False)
    if not (usn or sr):
        raise ValueError('Supply at least one verified USN or SR number.')
    try:
        cgpa = Decimal(request.form.get('cgpa', ''))
        if not cgpa.is_finite() or not 0 <= cgpa <= 10 or cgpa != cgpa.quantize(Decimal('0.01')):
            raise ValueError
    except (ValueError, InvalidOperation):
        raise ValueError('CGPA must be 0–10 with at most two decimal places.') from None
    sid = number('student_id') if request.form.get('student_id') else 0
    with db.transaction() as cur:
        cur.execute('SELECT student_id FROM students WHERE (usn IN (%s,%s) OR sr IN (%s,%s)) AND student_id<>%s FOR UPDATE',
                    (usn, sr, usn, sr, sid))
        if cur.fetchone():
            raise ValueError('This USN or SR number is already in use.')
        args = (name, usn, sr, cgpa, text('department', 50), text('semester', 10))
        if sid:
            cur.execute('UPDATE students SET name=%s,usn=%s,sr=%s,cgpa=%s,department=%s,semester=%s WHERE student_id=%s', args+(sid,))
        else:
            cur.execute('INSERT INTO students(name,usn,sr,cgpa,department,semester) VALUES(%s,%s,%s,%s,%s,%s)', args)
    flash('Student record saved. Provision new logins with the account command.', 'success')
    return redirect(url_for('portal.home'))


@bp.post('/teacher/course')
def course_record():
    args = (text('course_code', 20), text('course_name', 100), text('description', 2000), number('capacity'))
    with db.transaction() as cur:
        if request.form.get('course_id'):
            cur.execute('UPDATE courses SET course_code=%s,course_name=%s,description=%s,capacity=%s WHERE course_id=%s', args+(number('course_id'),))
        else:
            cur.execute('INSERT INTO courses(course_code,course_name,description,capacity) VALUES(%s,%s,%s,%s)', args)
    flash('Course saved. Published cycle offerings are unchanged.', 'success')
    return redirect(url_for('portal.home'))


@bp.post('/teacher/open')
def open_cycle():
    with db.transaction() as cur:
        cycles.open_cycle(cur, deadline())
    flash('Preference window opened.', 'success')
    return redirect(url_for('portal.home'))


@bp.post('/teacher/extend')
def extend_cycle():
    with db.transaction() as cur:
        cycles.extend_cycle(cur, number('cycle_id'), deadline())
    flash('Deadline extended.', 'success')
    return redirect(url_for('portal.home'))


@bp.post('/teacher/finalize')
def finalize():
    if request.form.get('confirmation') != 'yes':
        raise ValueError('Confirm before publishing final results.')
    with db.transaction() as cur:
        cycles.finalize(cur, number('cycle_id'))
    flash('Final allocation published.', 'success')
    return redirect(url_for('portal.home'))


def install(app):
    app.config.update(SECRET_KEY=os.environ.get('PORTAL_SECRET_KEY') or secrets.token_urlsafe(48),
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                      SESSION_COOKIE_SECURE=os.getenv('PORTAL_HTTPS') == '1',
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=4), MAX_CONTENT_LENGTH=1024*1024)
    app.register_blueprint(bp)

    @app.before_request
    def authorize():
        if request.endpoint in (None, 'static'):
            return
        session.setdefault('csrf', secrets.token_urlsafe(32))
        if request.endpoint != 'portal.login':
            token = session.get('token')
            account = None
            if token:
                with db.transaction() as cur:
                    cur.execute('SELECT a.account_id,a.role,a.student_id FROM web_sessions w JOIN accounts a ON a.account_id=w.account_id WHERE w.token_hash=%s AND w.expires_at>UTC_TIMESTAMP()', (digest(token),))
                    account = cur.fetchone()
            if not account or (account['role'] == 'student' and account['student_id'] is None):
                if is_api():
                    return jsonify(error='Authentication required'), 401
                return redirect(url_for('portal.login'))
            g.account = account
            if request.endpoint == 'portal.preferences':
                if account['role'] != 'student':
                    abort(403)
            elif request.endpoint not in ('portal.home', 'portal.logout') or request.path == '/api/teacher/dashboard':
                if account['role'] != 'teacher':
                    abort(403)
        if request.method not in ('GET','HEAD','OPTIONS'):
            given = request.headers.get('X-CSRF-Token') or request.form.get('csrf', '')
            if not secrets.compare_digest(session['csrf'].encode(), given.encode()):
                abort(403)

    @app.after_request
    def privacy(response):
        if request.endpoint != 'static':
            response.headers['Cache-Control'] = 'no-store'
            response.headers['X-Frame-Options'] = 'DENY'
            response.headers['X-Content-Type-Options'] = 'nosniff'
        return response

    @app.errorhandler(ValueError)
    @app.errorhandler(pymysql.IntegrityError)
    def invalid(error):
        message = str(error) if isinstance(error, ValueError) else 'A record conflicts with an existing identifier or constraint.'
        if is_api() or request.method == 'GET':
            return jsonify(error=message), 400
        flash(message, 'error')
        return redirect(url_for('portal.home'), code=303)

    @app.errorhandler(pymysql.MySQLError)
    def db_failure(error):
        # Keep database details out of the browser response, but include the
        # traceback in the Flask terminal log so setup and permission failures
        # can be diagnosed without guessing.
        app.logger.exception('Database operation failed (%s)', type(error).__name__)
        return 'Database unavailable. Check configuration and run portal setup.', 503

    @app.cli.command('setup-live')
    def setup_live():
        """Install live tables and additive sample records."""
        db.run_script('live', 'portal.sql')
        db.run_script('live', 'portal_sample_data.sql')
        click.echo('Live schema and sample data ready.')

    @app.cli.command('setup-sandbox')
    def setup_sandbox():
        """Install lab routines and seed an empty sandbox with the 100-student demo."""
        db.run_sandbox_script('schema.sql')
        with db.transaction('sandbox') as cur:
            cur.execute(
                'SELECT '
                '(SELECT COUNT(*) FROM allocations) AS allocations, '
                '(SELECT COUNT(*) FROM student_course_preferences) AS course_preferences, '
                '(SELECT COUNT(*) FROM student_tag_preferences) AS tag_preferences, '
                '(SELECT COUNT(*) FROM course_tag_map) AS course_tag_map, '
                '(SELECT COUNT(*) FROM course_tags) AS course_tags, '
                '(SELECT COUNT(*) FROM courses) AS courses, '
                '(SELECT COUNT(*) FROM students) AS students'
            )
            has_data = any(cur.fetchone().values())
        if has_data:
            click.echo('Sandbox schema ready; existing sandbox data was preserved.')
            return
        db.run_sandbox_script('dataset_100_students.sql')
        click.echo('Sandbox schema and 100-student preference demo ready.')

    @app.cli.command('account')
    @click.argument('role', type=click.Choice(['student','teacher']))
    @click.argument('identity')
    @click.password_option(confirmation_prompt=True)
    def account_command(role, identity, password):
        """Provision a local account; students must already have a verified USN/SR."""
        if not password:
            raise click.ClickException('Password cannot be empty.')
        with db.transaction() as cur:
            sid = find_student(cur, identity) if role == 'student' else None
            if role == 'student' and sid is None:
                raise click.ClickException('No unique student matches this USN/SR.')
            cur.execute('INSERT INTO accounts(role,student_id,username,password_hash) VALUES(%s,%s,%s,%s)',
                        (role, sid, identity if role == 'teacher' else None, generate_password_hash(password)))
        click.echo('Local account created.')
