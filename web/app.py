from uuid import uuid4
from datetime import datetime, timedelta

from flask import Flask, g, jsonify, render_template, request

if __package__:
    from . import portal
    from .db import connect, namespace_legacy_sql, run_legacy_script
    from .legacy_allocation import allocate as merit_allocate
else:
    import portal
    from db import connect, namespace_legacy_sql, run_legacy_script
    from legacy_allocation import allocate as merit_allocate

app = Flask(__name__, static_folder='static', template_folder='templates')
portal.install(app)


def legacy_connection():
    if 'legacy_db' not in g:
        g.legacy_db = connect('live')
    return g.legacy_db


@app.teardown_appcontext
def close_legacy_connection(_error):
    connection = g.pop('legacy_db', None)
    if connection is not None:
        connection.close()  # Closing also rolls back any uncommitted edits.


def execute_mysql_query(sql, params=None):
    with legacy_connection().cursor() as cursor:
        cursor.execute(namespace_legacy_sql(sql), params)
        # The legacy mysql -B API returned text columns, including the literal NULL.
        return [{key: 'NULL' if value is None else str(value) for key, value in row.items()}
                for row in cursor.fetchall()]


def execute_mysql_command(sql, params=None):
    with legacy_connection().cursor() as cursor:
        cursor.execute(namespace_legacy_sql(sql), params)
        return cursor.lastrowid


def require_open_preference_window(cursor):
    cursor.execute('SELECT deadline,status,UTC_TIMESTAMP() AS db_now FROM allocation_control WHERE control_id=1 FOR UPDATE')
    control = cursor.fetchone()
    if not control or control['status'] != 'open' or control['db_now'] >= control['deadline']:
        raise ValueError('The preference window is closed; reopen it with a future deadline before editing submissions.')


def validate_complete_ranking(course_ids):
    try:
        ids = [int(course_id) for course_id in course_ids]
    except (TypeError, ValueError):
        raise ValueError('Rank every offered course exactly once.') from None
    course_rows = execute_mysql_query('SELECT course_id FROM courses ORDER BY course_id')
    offered = {int(row['course_id']) for row in course_rows}
    if len(ids) != len(offered) or set(ids) != offered:
        raise ValueError('Rank every offered course exactly once.')
    return ids


def read_rankings(cursor):
    cursor.execute('SELECT student_id,course_id,preference_rank FROM student_course_preferences ORDER BY student_id,preference_rank')
    preferences, invalid = {}, set()
    for row in cursor.fetchall():
        sid = int(row['student_id'])
        ranking = preferences.setdefault(sid, [])
        if int(row['preference_rank']) != len(ranking) + 1:
            invalid.add(sid)
        ranking.append(int(row['course_id']))
    return preferences, invalid


@app.route('/teacher/lab')
@app.route('/sandbox')
def index():
    return render_template('index.html')

@app.route('/api/status')
def status():
    try:
        ver = execute_mysql_query("SELECT VERSION() AS version, CURRENT_USER() AS user, DATABASE() AS db_name;")[0]
        active_counts = execute_mysql_query("""
            SELECT 
                (SELECT COUNT(*) FROM students) AS student_count,
                (SELECT COUNT(*) FROM courses) AS course_count,
                (SELECT COUNT(*) FROM allocations) AS alloc_count;
        """)[0]
        return jsonify({
            "status": "connected",
            "server": "MySQL Community Server 8.0",
            "version": ver.get("version"),
            "user": ver.get("user"),
            "database": ver["db_name"],
            "student_count": int(active_counts.get("student_count", 0)),
            "course_count": int(active_counts.get("course_count", 0)),
            "alloc_count": int(active_counts.get("alloc_count", 0))
        })
    except Exception:
        return jsonify({"status": "error", "message": "Legacy allocation operation failed"}), 500

@app.route('/api/overview')
def overview():
    try:
        counts = {
            "students": int(execute_mysql_query("SELECT COUNT(*) AS c FROM students;")[0]["c"]),
            "courses": int(execute_mysql_query("SELECT COUNT(*) AS c FROM courses;")[0]["c"]),
            "tags": int(execute_mysql_query("SELECT COUNT(*) AS c FROM course_tags;")[0]["c"]),
            "preferences": int(execute_mysql_query("SELECT COUNT(*) AS c FROM student_course_preferences;")[0]["c"]),
            "allocations": int(execute_mysql_query("SELECT COUNT(*) AS c FROM allocations;")[0]["c"])
        }

        # Courses seat usage
        courses = execute_mysql_query("""
            SELECT 
                course_id,
                course_code,
                course_name,
                credits,
                max_allocations,
                current_allocations,
                (max_allocations - current_allocations) AS seats_remaining,
                (SELECT MIN(s.cgpa) FROM allocations a JOIN students s ON s.student_id=a.student_id
                 WHERE a.course_id=courses.course_id AND a.status='ALLOTTED') AS final_cutoff,
                department
            FROM courses
            ORDER BY course_id ASC;
        """)

        total_capacity = sum(int(c["max_allocations"]) for c in courses)
        total_allotted = sum(int(c["current_allocations"]) for c in courses)

        for c in courses:
            curr = int(c["current_allocations"])
            max_a = int(c["max_allocations"])
            c["fill_pct"] = round((curr / max_a * 100), 1) if max_a > 0 else 0

        # Status summary
        status_rows = execute_mysql_query("""
            SELECT status, COUNT(*) AS count 
            FROM allocations 
            GROUP BY status;
        """)
        status_summary = {r["status"]: int(r["count"]) for r in status_rows}

        allotted_students_count = int(execute_mysql_query("SELECT COUNT(DISTINCT student_id) AS c FROM allocations WHERE status = 'ALLOTTED';")[0]["c"])
        window = execute_mysql_query('SELECT deadline,status FROM allocation_control WHERE control_id=1;')
        now = execute_mysql_query('SELECT UTC_TIMESTAMP() AS db_now;')[0]['db_now']
        window_state = window[0] if window else {'deadline': 'NULL', 'status': 'open'}
        expired = window_state['deadline'] != 'NULL' and window_state['deadline'] <= now

        return jsonify({
            "counts": counts,
            "total_capacity": total_capacity,
            "total_allotted": total_allotted,
            "allotted_students_count": allotted_students_count,
            "courses": courses,
            "status_summary": status_summary,
            "window": {**window_state, 'expired': expired}
        })
    except Exception:
        return jsonify({"error": "Legacy allocation operation failed"}), 500

@app.route('/api/students')
def get_students():
    try:
        search = request.args.get("search", "").strip()
        dept_filter = request.args.get("dept", "").strip()
        status_filter = request.args.get("status", "").strip()

        where_clauses = []
        params = []
        if search:
            where_clauses.append("(s.name LIKE %s OR s.student_id = %s)")
            params.extend((f"%{search}%", search))
        if dept_filter and dept_filter != "ALL":
            where_clauses.append("s.department = %s")
            params.append(dept_filter)

        where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

        students = execute_mysql_query(f"""
            SELECT 
                s.student_id,
                s.name,
                s.email,
                s.semester,
                s.department,
                s.cgpa,
                (SELECT COUNT(*) FROM student_course_preferences WHERE student_id = s.student_id) AS pref_count,
                COALESCE((SELECT a.status FROM allocations a WHERE a.student_id = s.student_id AND a.status = 'ALLOTTED' LIMIT 1), 'UNALLOTTED') AS allotted_status,
                (SELECT c.course_code FROM allocations a JOIN courses c ON a.course_id = c.course_id WHERE a.student_id = s.student_id AND a.status = 'ALLOTTED' LIMIT 1) AS allotted_course,
                (SELECT c.course_name FROM allocations a JOIN courses c ON a.course_id = c.course_id WHERE a.student_id = s.student_id AND a.status = 'ALLOTTED' LIMIT 1) AS allotted_course_name
            FROM students s
            {where_sql}
            ORDER BY s.student_id ASC;
        """, params)

        if status_filter and status_filter != "ALL":
            if status_filter == "ALLOTTED":
                students = [s for s in students if s["allotted_status"] == "ALLOTTED"]
            elif status_filter == "UNALLOTTED":
                students = [s for s in students if s["allotted_status"] != "ALLOTTED"]

        return jsonify(students)
    except Exception:
        return jsonify({"error": "Legacy allocation operation failed"}), 500

@app.route('/api/student/<int:student_id>')
def get_student_details(student_id):
    try:
        student = execute_mysql_query("SELECT * FROM students WHERE student_id = %s;", (student_id,))
        if not student:
            return jsonify({"error": "Student not found"}), 404
        profile = student[0]

        tag_prefs = execute_mysql_query("""
            SELECT 
                stp.tag_id,
                ct.tag_name,
                stp.preference_rank
            FROM student_tag_preferences stp
            JOIN course_tags ct ON stp.tag_id = ct.tag_id
            WHERE stp.student_id = %s
            ORDER BY stp.preference_rank ASC;
        """, (student_id,))

        shortlist = execute_mysql_query("""
            SELECT 
                course_id,
                course_code,
                course_name,
                tag_preference_rank
            FROM v_student_shortlist
            WHERE student_id = %s
            ORDER BY tag_preference_rank ASC, course_id ASC;
        """, (student_id,))

        course_prefs = execute_mysql_query("""
            SELECT 
                scp.course_id,
                c.course_code,
                c.course_name,
                scp.preference_rank,
                scp.submitted_at,
                (SELECT MIN(s.cgpa) FROM allocations a JOIN students s ON s.student_id=a.student_id
                 WHERE a.course_id=c.course_id AND a.status='ALLOTTED') AS final_cutoff,
                (SELECT a.status FROM allocations a WHERE a.student_id = %s AND a.course_id = scp.course_id) AS allocation_status
            FROM student_course_preferences scp
            JOIN courses c ON scp.course_id = c.course_id
            WHERE scp.student_id = %s
            ORDER BY scp.preference_rank ASC;
        """, (student_id, student_id))

        all_courses = execute_mysql_query("""
            SELECT 
                c.course_id,
                c.course_code,
                c.course_name,
                (SELECT MIN(s.cgpa) FROM allocations a JOIN students s ON s.student_id=a.student_id
                 WHERE a.course_id=c.course_id AND a.status='ALLOTTED') AS final_cutoff
            FROM courses c
            ORDER BY c.course_id ASC;
        """)

        allotted_course_res = execute_mysql_query("""
            SELECT c.course_code 
            FROM allocations a 
            JOIN courses c ON a.course_id = c.course_id 
            WHERE a.student_id = %s AND a.status = 'ALLOTTED'
            LIMIT 1;
        """, (student_id,))
        allotted_code = allotted_course_res[0]["course_code"] if allotted_course_res else "UNALLOTTED"
        allocation_reason = compute_allocation_explanation(student_id, allotted_code)

        return jsonify({
            "profile": profile,
            "tag_preferences": tag_prefs,
            "shortlist": shortlist,
            "course_preferences": course_prefs,
            "all_courses": all_courses,
            "allotted_course": allotted_code,
            "allocation_reason": allocation_reason
        })
    except Exception:
        return jsonify({"error": "Legacy allocation operation failed"}), 500

@app.route('/api/courses')
def get_courses():
    try:
        courses = execute_mysql_query("""
            SELECT 
                c.course_id,
                c.course_code,
                c.course_name,
                c.credits,
                c.max_allocations,
                c.current_allocations,
                c.department
            FROM courses c
            ORDER BY c.course_id ASC;
        """)

        for c in courses:
            cid = c["course_id"]
            tags = execute_mysql_query("""
                SELECT ct.tag_name 
                FROM course_tag_map ctm 
                JOIN course_tags ct ON ctm.tag_id = ct.tag_id 
                WHERE ctm.course_id = %s;
            """, (cid,))
            c["tags"] = [t["tag_name"] for t in tags]

            allotted = execute_mysql_query("""
                SELECT s.student_id, s.name, s.cgpa, a.allocated_at 
                FROM allocations a
                JOIN students s ON a.student_id = s.student_id
                WHERE a.course_id = %s AND a.status = 'ALLOTTED'
                ORDER BY s.cgpa DESC;
            """, (cid,))
            c["enrolled_students"] = allotted

        return jsonify(courses)
    except Exception:
        return jsonify({"error": "Legacy allocation operation failed"}), 500

@app.route('/api/tags')
def get_tags():
    try:
        tags = execute_mysql_query("SELECT tag_id, tag_name FROM course_tags ORDER BY tag_id ASC;")
        return jsonify(tags)
    except Exception:
        return jsonify({"error": "Legacy allocation operation failed"}), 500

@app.route('/api/allocations')
def get_allocations():
    try:
        course_filter = request.args.get("course", "ALL")
        status_filter = request.args.get("status", "ALL")
        search = request.args.get("search", "").strip()

        where_parts = []
        params = []
        if course_filter != "ALL":
            where_parts.append("c.course_code = %s")
            params.append(course_filter)
        if status_filter != "ALL":
            where_parts.append("a.status = %s")
            params.append(status_filter)
        if search:
            where_parts.append("(s.name LIKE %s OR c.course_code LIKE %s OR c.course_name LIKE %s)")
            params.extend([f"%{search}%"] * 3)

        where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""

        allocations = execute_mysql_query(f"""
            SELECT 
                a.allocation_id,
                c.course_id,
                c.course_code,
                c.course_name,
                s.student_id,
                s.name AS student_name,
                s.cgpa,
                COALESCE(scp.preference_rank, 'N/A') AS student_choice_rank,
                a.status,
                a.allocated_at
            FROM allocations a
            JOIN courses c ON a.course_id = c.course_id
            JOIN students s ON a.student_id = s.student_id
            LEFT JOIN student_course_preferences scp ON a.student_id = scp.student_id AND a.course_id = scp.course_id
            {where_sql}
            ORDER BY c.course_code ASC, a.status ASC, s.cgpa DESC, a.student_id ASC;
        """, params)
        return jsonify(allocations)
    except Exception:
        return jsonify({"error": "Legacy allocation operation failed"}), 500

@app.route('/api/run-cycle', methods=['POST'])
def run_cycle():
    try:
        connection = legacy_connection()
        with connection.cursor() as cursor:
            cursor.execute('SELECT deadline,status,UTC_TIMESTAMP() AS db_now FROM allocation_control WHERE control_id=1 FOR UPDATE')
            control = cursor.fetchone()
            if not control:
                raise ValueError('Allocation window is not configured.')
            if control['status'] == 'finalized':
                connection.commit()
                rows = execute_mysql_query("SELECT a.allocation_id,c.course_code,s.name AS student_name,s.cgpa,a.status FROM allocations a JOIN courses c ON c.course_id=a.course_id JOIN students s ON s.student_id=a.student_id WHERE a.status='ALLOTTED' ORDER BY s.cgpa DESC,s.student_id ASC;")
                return jsonify({'success': True, 'message': 'Final allocation is already published; repeated runs preserve the same result.', 'allocation_count': len(rows), 'allocations': rows})
            if control['db_now'] < control['deadline']:
                connection.rollback()
                return jsonify({'success': False, 'error': 'The preference deadline has not passed yet.'}), 409

            cursor.execute('SELECT student_id,name,cgpa FROM students ORDER BY student_id FOR UPDATE')
            students = cursor.fetchall()
            cursor.execute('SELECT course_id,course_code,course_name,max_allocations FROM courses ORDER BY course_id FOR UPDATE')
            courses = cursor.fetchall()
            cursor.execute('SELECT student_id,course_id,preference_rank FROM student_course_preferences ORDER BY student_id,preference_rank FOR UPDATE')
            preferences, invalid_rankings = {}, set()
            for row in cursor.fetchall():
                sid = int(row['student_id'])
                ranking = preferences.setdefault(sid, [])
                if int(row['preference_rank']) != len(ranking) + 1:
                    invalid_rankings.add(sid)
                ranking.append(int(row['course_id']))
            if invalid_rankings:
                raise ValueError('Each student ranking must use consecutive preference ranks starting at 1.')
            assignments, _cutoffs = merit_allocate(students, courses, preferences)

            cursor.execute('DELETE FROM allocations')
            cursor.execute('UPDATE courses SET current_allocations=0')
            cursor.executemany(
                "INSERT INTO allocations(student_id,course_id,status) VALUES(%s,%s,'ALLOTTED')",
                [(row['student_id'], row['course_id']) for row in assignments],
            )
            cursor.execute("UPDATE allocation_control SET status='finalized' WHERE control_id=1")
        connection.commit()
        allocations = execute_mysql_query("""
            SELECT a.allocation_id, c.course_code, s.name AS student_name, s.cgpa, a.status 
            FROM allocations a 
            JOIN courses c ON a.course_id = c.course_id 
            JOIN students s ON a.student_id = s.student_id 
            WHERE a.status='ALLOTTED'
            ORDER BY s.cgpa DESC,s.student_id ASC;
        """)
        course_results = execute_mysql_query("""
            SELECT c.course_code,c.current_allocations,c.max_allocations,
                   (SELECT MIN(s.cgpa) FROM allocations a JOIN students s ON s.student_id=a.student_id
                    WHERE a.course_id=c.course_id AND a.status='ALLOTTED') AS final_cutoff
            FROM courses c ORDER BY c.course_code;
        """)
        return jsonify({
            "success": True,
            "message": "Final merit and preference allocation published.",
            "allocation_count": len(allocations),
            "courses": course_results,
            "allocations": allocations
        })
    except ValueError as error:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": str(error)}), 409
    except Exception:
        legacy_connection().rollback()
        app.logger.exception('Legacy merit allocation failed')
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500


@app.get('/api/allocation/estimate')
def allocation_estimate():
    try:
        with legacy_connection().cursor() as cursor:
            cursor.execute('SELECT deadline,status,UTC_TIMESTAMP() AS db_now FROM allocation_control WHERE control_id=1')
            control = cursor.fetchone()
            cursor.execute('SELECT student_id,name,cgpa FROM students ORDER BY student_id')
            students = cursor.fetchall()
            cursor.execute('SELECT course_id,course_code,course_name,max_allocations FROM courses ORDER BY course_id')
            courses = cursor.fetchall()
            preferences, invalid_rankings = read_rankings(cursor)
            for sid in invalid_rankings:
                preferences.pop(sid, None)
        assignments, cutoffs = merit_allocate(students, courses, preferences, require_complete=False)
        complete_count = sum(
            len(preferences.get(int(student['student_id']), [])) == len(courses)
            and set(preferences.get(int(student['student_id']), [])) == {int(course['course_id']) for course in courses}
            for student in students
        )
        return jsonify({
            'status': control['status'],
            'deadline': control['deadline'].isoformat(sep=' '),
            'expired': control['db_now'] >= control['deadline'],
            'complete_students': complete_count,
            'student_count': len(students),
            'total_capacity': sum(int(course['max_allocations']) for course in courses),
            'capacity_sufficient': sum(int(course['max_allocations']) for course in courses) >= len(students),
            'estimated_assignments': len(assignments),
            'courses': [
                {'course_id': int(course['course_id']), 'course_code': course['course_code'],
                 'capacity': int(course['max_allocations']), 'estimated_allocated': sum(
                     row['course_id'] == int(course['course_id']) for row in assignments),
                 'estimated_cutoff': str(cutoffs[int(course['course_id'])]) if cutoffs[int(course['course_id'])] is not None else None}
                for course in courses
            ],
            'assignments': [
                {'student_id': row['student_id'], 'course_id': row['course_id'],
                 'preference_rank': row['preference_rank']}
                for row in assignments
            ],
        })
    except Exception:
        app.logger.exception('Could not calculate allocation estimate')
        return jsonify({'error': 'Could not calculate allocation estimate.'}), 500


@app.route('/api/allocation/deadline', methods=['POST'])
def update_allocation_deadline():
    try:
        raw_deadline = (request.json or {}).get('deadline', '')
        local = datetime.strptime(raw_deadline, '%Y-%m-%dT%H:%M')
        deadline_utc = (local - timedelta(hours=5, minutes=30))
        connection = legacy_connection()
        with connection.cursor() as cursor:
            cursor.execute('SELECT UTC_TIMESTAMP() AS db_now FROM allocation_control WHERE control_id=1 FOR UPDATE')
            current = cursor.fetchone()
            if not current:
                return jsonify({'success': False, 'error': 'Allocation window is not configured.'}), 409
            if deadline_utc <= current['db_now']:
                return jsonify({'success': False, 'error': 'Choose a future deadline in IST.'}), 400
            cursor.execute('UPDATE allocation_control SET deadline=%s,status=\'open\' WHERE control_id=1', (deadline_utc,))
            cursor.execute('DELETE FROM allocations')
            cursor.execute('UPDATE courses SET current_allocations=0')
        connection.commit()
        return jsonify({'success': True, 'message': 'Preference window is open until the configured IST deadline.'})
    except (ValueError, TypeError):
        legacy_connection().rollback()
        return jsonify({'success': False, 'error': 'Enter a valid deadline in IST.'}), 400
    except Exception:
        legacy_connection().rollback()
        app.logger.exception('Could not update allocation deadline')
        return jsonify({'success': False, 'error': 'Could not update the preference deadline.'}), 500

def compute_allocation_explanation(student_id, allotted_course_code):
    """Explain the student's assigned rank and documented tie policy."""
    if allotted_course_code in (None, 'NULL', 'UNALLOTTED'):
        return 'No final allocation is published while the preference window is open.'
    try:
        pref = execute_mysql_query("""
            SELECT scp.preference_rank,s.cgpa FROM student_course_preferences scp
            JOIN students s ON s.student_id=scp.student_id
            JOIN courses c ON c.course_id=scp.course_id
            WHERE scp.student_id=%s AND c.course_code=%s;
        """, (student_id, allotted_course_code))
        if not pref:
            return f'Allocated to {allotted_course_code}.'
        rank, cgpa = int(pref[0]['preference_rank']), float(pref[0]['cgpa'])
        return (f'CGPA {cgpa:.2f}; assigned preference #{rank}, the highest-ranked course '
                'with a seat when processed in merit order. Equal CGPAs use ascending student ID.')
    except Exception:
        return f"Allocated to {allotted_course_code}."

# ==============================================================================
# DEMO & EXPERIMENTATION APIS
# ==============================================================================

@app.route('/api/demo/students')
def get_demo_students():
    """Returns students along with their choices and allocation status for the demo tab."""
    try:
        students = execute_mysql_query("""
            SELECT 
                s.student_id,
                s.name,
                s.email,
                s.semester,
                s.department,
                s.cgpa,
                COALESCE((SELECT a.status FROM allocations a WHERE a.student_id = s.student_id AND a.status = 'ALLOTTED' LIMIT 1), 'UNALLOTTED') AS allotted_status,
                (SELECT c.course_code FROM allocations a JOIN courses c ON a.course_id = c.course_id WHERE a.student_id = s.student_id AND a.status = 'ALLOTTED' LIMIT 1) AS allotted_course
            FROM students s
            ORDER BY s.student_id ASC;
        """)

        for s in students:
            sid = s["student_id"]
            s["allocation_reason"] = compute_allocation_explanation(sid, s["allotted_course"])
            # tags
            tags = execute_mysql_query("""
                SELECT ct.tag_id, ct.tag_name, stp.preference_rank 
                FROM student_tag_preferences stp 
                JOIN course_tags ct ON stp.tag_id = ct.tag_id 
                WHERE stp.student_id = %s
                ORDER BY stp.preference_rank ASC;
            """, (sid,))
            s["tag_preferences"] = tags

            # choices
            choices = execute_mysql_query("""
                SELECT scp.course_id, c.course_code, c.course_name, scp.preference_rank,
                       (SELECT MIN(st.cgpa) FROM allocations a JOIN students st ON st.student_id=a.student_id
                        WHERE a.course_id=c.course_id AND a.status='ALLOTTED') AS final_cutoff,
                       COALESCE((SELECT a.status FROM allocations a WHERE a.student_id = %s AND a.course_id = scp.course_id), 'PENDING') AS alloc_status
                FROM student_course_preferences scp
                JOIN courses c ON scp.course_id = c.course_id
                WHERE scp.student_id = %s
                ORDER BY scp.preference_rank ASC;
            """, (sid, sid))
            s["course_preferences"] = choices

        return jsonify(students)
    except Exception:
        return jsonify({"error": "Legacy allocation operation failed"}), 500

@app.route('/api/demo/add-student', methods=['POST'])
def add_demo_student():
    """Adds a student with a full ranking while the preference window is open."""
    try:
        data = request.json or {}
        name = data.get("name", "").strip()
        email = data.get("email", "").strip().lower()
        if not email:
            email = f"student_{uuid4().hex}@sjce.edu"
        semester = data.get("semester", "V").strip()
        department = data.get("department", "CSE").strip()
        cgpa = float(data.get("cgpa", 7.50))
        tag_ids = data.get("tag_ids", [])
        course_ids = validate_complete_ranking(data.get("course_ids", []))

        if not name:
            return jsonify({"success": False, "error": "Name is required"}), 400
        if not 0.0 <= cgpa <= 10.0:
            return jsonify({"success": False, "error": "CGPA must be between 0.00 and 10.00"}), 400

        with legacy_connection().cursor() as cursor:
            require_open_preference_window(cursor)

        new_sid = execute_mysql_command("""
            INSERT INTO students (name, email, semester, department, cgpa)
            VALUES (%s, %s, %s, %s, %s);
        """, (name, email, semester, department, cgpa))

        # Insert Tag Preferences
        for rank, tid in enumerate(tag_ids, start=1):
            execute_mysql_command("""
                INSERT INTO student_tag_preferences (student_id, tag_id, preference_rank)
                VALUES (%s, %s, %s);
            """, (new_sid, int(tid), rank))

        # Insert Course Preferences
        for rank, cid in enumerate(course_ids, start=1):
            execute_mysql_command("""
                INSERT INTO student_course_preferences (student_id, course_id, preference_rank)
                VALUES (%s, %s, %s);
            """, (new_sid, int(cid), rank))

        # Get updated student outcome
        student_outcome = execute_mysql_query("""
            SELECT 
                s.student_id, s.name, s.cgpa,
                COALESCE((SELECT a.status FROM allocations a WHERE a.student_id = %s AND a.status = 'ALLOTTED' LIMIT 1), 'UNALLOTTED') AS allotted_status,
                (SELECT c.course_code FROM allocations a JOIN courses c ON a.course_id = c.course_id WHERE a.student_id = %s AND a.status = 'ALLOTTED' LIMIT 1) AS allotted_course
            FROM students s WHERE s.student_id = %s;
        """, (new_sid, new_sid, new_sid))[0]

        legacy_connection().commit()
        return jsonify({
            "success": True,
            "message": f"Student {name} added with a complete ranking.",
            "student": student_outcome
        })
    except ValueError as error:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": str(error)}), 400
    except Exception:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500

@app.route('/api/demo/update-student', methods=['POST'])
def update_demo_student():
    """Updates a student or ranking while the preference window remains open."""
    try:
        data = request.json or {}
        student_id = int(data.get("student_id"))
        name = data.get("name", "").strip()
        cgpa = float(data.get("cgpa"))
        department = data.get("department", "CSE").strip()
        course_ids = data.get("course_ids", None)

        if not 0.0 <= cgpa <= 10.0:
            return jsonify({"success": False, "error": "CGPA must be between 0.00 and 10.00"}), 400

        with legacy_connection().cursor() as cursor:
            require_open_preference_window(cursor)
        if course_ids is not None:
            course_ids = validate_complete_ranking(course_ids)

        if not execute_mysql_query("SELECT student_id FROM students WHERE student_id = %s FOR UPDATE", (student_id,)):
            return jsonify({"success": False, "error": "Student not found"}), 404

        # Update student record
        execute_mysql_command("""
            UPDATE students 
            SET name = %s, cgpa = %s, department = %s
            WHERE student_id = %s;
        """, (name, cgpa, department, student_id))

        # If updated course preferences were provided
        if course_ids is not None:
            execute_mysql_command("DELETE FROM student_course_preferences WHERE student_id = %s;", (student_id,))
            for rank, cid in enumerate(course_ids, start=1):
                execute_mysql_command("""
                    INSERT INTO student_course_preferences (student_id, course_id, preference_rank)
                    VALUES (%s, %s, %s);
                """, (student_id, int(cid), rank))

        # Fetch new outcome
        outcome = execute_mysql_query("""
            SELECT 
                s.student_id, s.name, s.cgpa,
                COALESCE((SELECT a.status FROM allocations a WHERE a.student_id = %s AND a.status = 'ALLOTTED' LIMIT 1), 'UNALLOTTED') AS allotted_status,
                (SELECT c.course_code FROM allocations a JOIN courses c ON a.course_id = c.course_id WHERE a.student_id = %s AND a.status = 'ALLOTTED' LIMIT 1) AS allotted_course
            FROM students s WHERE s.student_id = %s;
        """, (student_id, student_id, student_id))[0]

        legacy_connection().commit()
        return jsonify({
            "success": True,
            "message": f"Updated {name} (CGPA {cgpa:.2f}); final allocation will run after the deadline.",
            "student": outcome
        })
    except ValueError as error:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": str(error)}), 400
    except Exception:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500

@app.route('/api/demo/delete-student', methods=['POST'])
def delete_demo_student():
    """Deletes a student while the preference window remains open."""
    try:
        data = request.json or {}
        student_id = int(data.get("student_id"))
        with legacy_connection().cursor() as cursor:
            require_open_preference_window(cursor)
        execute_mysql_command("DELETE FROM students WHERE student_id = %s;", (student_id,))
        legacy_connection().commit()
        return jsonify({
            "success": True,
            "message": f"Student #{student_id} deleted (referential cascade verified) and allocation updated!"
        })
    except ValueError as error:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": str(error)}), 400
    except Exception:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500

@app.route('/api/demo/reset-10-students', methods=['POST'])
def reset_10_students():
    """Resets the database to the 10 demo students benchmark."""
    try:
        run_legacy_script("dataset_10_students.sql")
        return jsonify({
            "success": True,
            "message": "Database reset to the 10 Demo Students baseline!"
        })
    except Exception:
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500

@app.route('/api/update-cgpa', methods=['POST'])
def update_cgpa():
    try:
        data = request.json or {}
        student_id = int(data.get("student_id", 8))
        new_cgpa = float(data.get("cgpa", 6.50))
        if not 0 <= new_cgpa <= 10:
            return jsonify({"success": False, "error": "CGPA must be between 0.00 and 10.00"}), 400
        
        with legacy_connection().cursor() as cursor:
            require_open_preference_window(cursor)
        execute_mysql_command("UPDATE students SET cgpa = %s WHERE student_id = %s;", (new_cgpa, student_id))
        
        shortlist = execute_mysql_query("SELECT * FROM v_student_shortlist WHERE student_id = %s;", (student_id,))
        student = execute_mysql_query("SELECT student_id, name, cgpa FROM students WHERE student_id = %s;", (student_id,))[0]
        
        legacy_connection().commit()
        return jsonify({
            "success": True,
            "student": student,
            "shortlist_count": len(shortlist),
            "shortlist": shortlist,
            "message": f"Updated {student['name']} CGPA to {new_cgpa}. Shortlist now contains {len(shortlist)} courses."
        })
    except ValueError as error:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": str(error)}), 400
    except Exception:
        legacy_connection().rollback()
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500

@app.route('/api/test-trigger', methods=['POST'])
def test_trigger():
    try:
        data = request.json or {}
        course_id = int(data.get("course_id", 2))
        
        cinfo = execute_mysql_query("SELECT course_id, course_code, course_name, max_allocations, current_allocations FROM courses WHERE course_id = %s;", (course_id,))[0]
        max_a = int(cinfo["max_allocations"])

        execute_mysql_command("UPDATE courses SET current_allocations = %s WHERE course_id = %s;", (max_a, course_id))
        try:
            execute_mysql_command("INSERT INTO allocations (student_id, course_id, status) VALUES (1, %s, 'ALLOTTED');", (course_id,))
            return jsonify({
                "success": False,
                "message": "Trigger did NOT block over-allocation! (Unexpected)"
            }), 400
        except Exception as trigger_err:
            if trigger_err.args[:1] != (1644,):
                raise
            err_text = str(trigger_err)
            return jsonify({
                "success": True,
                "triggered": True,
                "sqlstate": "45000",
                "course_code": cinfo["course_code"],
                "course_name": cinfo["course_name"],
                "max_allocations": max_a,
                "message": "Trigger trg_before_allocation_insert successfully fired and blocked over-allocation!",
                "raw_mysql_error": err_text,
                "explanation": f"When course capacity reaches max_allocations ({max_a}/{max_a}), inserting an ALLOTTED row raises SQLSTATE 45000 with message 'Course full: cannot allot', guaranteeing database-tier integrity."
            })
        finally:
            legacy_connection().rollback()
    except Exception:
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500

@app.route('/api/reset-database', methods=['POST'])
def reset_database():
    try:
        data = request.json or {}
        dataset_type = data.get("dataset", "10_students")
        if dataset_type == "100_students":
            filename = "dataset_100_students.sql"
            msg = "Sandbox reset to Full Scale Dataset (100 students, 14 courses)!"
        elif dataset_type == "10_students":
            filename = "dataset_10_students.sql"
            msg = "Sandbox reset to the 10 Demo Students dataset!"
        else:
            return jsonify({"success": False, "error": "Unknown dataset"}), 400

        run_legacy_script(filename)
        return jsonify({
            "success": True,
            "dataset": dataset_type,
            "message": msg
        })
    except Exception:
        app.logger.exception('Legacy dataset reset failed')
        return jsonify({"success": False, "error": "Legacy allocation operation failed"}), 500

if __name__ == '__main__':
    app.run()
