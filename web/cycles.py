"""Live allocation service. Callers own the transaction (including rollback on error).

All mutations first lock the relevant cycle. Current reads after that lock avoid
stale transaction snapshots, and the UTC time check occurs *after* lock waits.
Dashboard reads should share one repeatable-read transaction.
"""
from collections import defaultdict
from datetime import datetime
from secrets import SystemRandom


def _now(cur):
    cur.execute('SELECT UTC_TIMESTAMP(6) AS db_now')
    return cur.fetchone()['db_now']


def _deadline(deadline, now):
    if not isinstance(deadline, datetime) or deadline.tzinfo is not None or deadline <= now:
        raise ValueError('Provide a future deadline in IST.')


def _lock(cur, cycle_id):
    cur.execute('SELECT * FROM cycles WHERE cycle_id=%s FOR UPDATE', (cycle_id,))
    cycle = cur.fetchone()
    if not cycle:
        raise ValueError('Unknown cycle.')
    return cycle


def _capacity(roster, courses):
    if not roster or not courses:
        raise ValueError('A nonempty roster and course catalog are required.')
    deficit = len(roster) - sum(c['capacity'] for c in courses)
    if deficit > 0:
        raise ValueError(f'Insufficient capacity: {deficit} additional seat(s) required.')


def open_cycle(cur, deadline):
    cur.execute('SELECT guard_id FROM cycle_guard WHERE guard_id=1 FOR UPDATE')
    if not cur.fetchone():
        raise RuntimeError('Live portal setup is incomplete.')
    cur.execute("SELECT cycle_id FROM cycles WHERE active_slot=1 FOR UPDATE")
    if cur.fetchone():
        raise ValueError('Finalize the current cycle before opening another.')
    cur.execute('SELECT student_id,name,usn,sr,cgpa,department,semester FROM students ORDER BY student_id FOR UPDATE')
    roster = list(cur.fetchall())
    cur.execute('SELECT course_id,course_code,course_name,description,capacity FROM courses ORDER BY course_id FOR UPDATE')
    courses = cur.fetchall()
    _capacity(roster, courses)
    now = _now(cur)
    _deadline(deadline, now)
    cur.execute("INSERT INTO cycles (status,opened_at,deadline) VALUES ('open',%s,%s)", (now, deadline))
    cid = cur.lastrowid
    SystemRandom().shuffle(roster)
    cur.executemany('INSERT INTO cycle_students (cycle_id,student_id,name,usn,sr,cgpa,department,semester,tie_draw) '
                    'VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                    [(cid, s['student_id'], s['name'], s['usn'], s['sr'], s['cgpa'], s['department'], s['semester'], n)
                     for n, s in enumerate(roster, 1)])
    cur.executemany('INSERT INTO cycle_courses (cycle_id,course_id,course_code,course_name,description,capacity) '
                    'VALUES (%s,%s,%s,%s,%s,%s)', [(cid, c['course_id'], c['course_code'], c['course_name'],
                                                     c['description'], c['capacity']) for c in courses])
    return cid


def update_deadline(cur, cycle_id, deadline):
    cycle = _lock(cur, cycle_id)
    _deadline(deadline, _now(cur))
    if cycle['status'] != 'open':
        raise ValueError('Only an unpublished cycle deadline can be changed.')
    cur.execute('UPDATE cycles SET deadline=%s WHERE cycle_id=%s', (deadline, cycle_id))
    return cycle_id


def delete_cycle(cur, cycle_id):
    # Serialize with cycle creation so an open cycle cannot appear mid-delete.
    cur.execute('SELECT guard_id FROM cycle_guard WHERE guard_id=1 FOR UPDATE')
    if not cur.fetchone():
        raise RuntimeError('Live portal setup is incomplete.')
    _lock(cur, cycle_id)
    for table in ('cycle_results', 'cycle_choices', 'cycle_students', 'cycle_courses'):
        cur.execute(f'DELETE FROM {table} WHERE cycle_id=%s', (cycle_id,))
    cur.execute('DELETE FROM cycles WHERE cycle_id=%s', (cycle_id,))
    return cycle_id


def _check_ranking(ranking, offered):
    if (not isinstance(ranking, (list, tuple)) or not ranking or
            any(type(cid) is not int for cid in ranking) or
            len(ranking) != len(offered) or set(ranking) != offered):
        raise ValueError('Rank every offered course exactly once.')


def submit(cur, cycle_id, student_id, course_ids):
    cycle = _lock(cur, cycle_id)
    now = _now(cur)
    if cycle['status'] != 'open' or now >= cycle['deadline']:
        raise ValueError('The preference window is closed.')
    cur.execute('SELECT student_id FROM cycle_students WHERE cycle_id=%s AND student_id=%s FOR UPDATE',
                (cycle_id, student_id))
    if not cur.fetchone():
        raise ValueError('Student is not on this cycle’s roster.')
    cur.execute('SELECT course_id FROM cycle_courses WHERE cycle_id=%s FOR UPDATE', (cycle_id,))
    _check_ranking(course_ids, {c['course_id'] for c in cur.fetchall()})
    cur.execute('DELETE FROM cycle_choices WHERE cycle_id=%s AND student_id=%s', (cycle_id, student_id))
    cur.executemany('INSERT INTO cycle_choices (cycle_id,student_id,course_id,preference_rank) VALUES (%s,%s,%s,%s)',
                    [(cycle_id, student_id, cid, pos) for pos, cid in enumerate(course_ids, 1)])
    cur.execute('UPDATE cycle_students SET submitted_at=%s WHERE cycle_id=%s AND student_id=%s',
                (now, cycle_id, student_id))
    return cycle_id


def allocate(roster, courses, rankings):
    """Return awards and derived minimum accepted CGPAs (None for empty courses)."""
    seats = {c['course_id']: c['capacity'] for c in courses}
    codes = {c['course_id']: c['course_code'] for c in courses}
    offered = set(seats)
    cutoffs = dict.fromkeys(seats)
    awards = []
    if roster:
        _capacity(roster, courses)
    for s in sorted(roster, key=lambda s: (-s['cgpa'], s['tie_draw'])):
        ranking = rankings.get(s['student_id'])
        _check_ranking(ranking, offered)
        for rank, cid in enumerate(ranking, 1):
            if seats[cid]:
                seats[cid] -= 1
                cutoffs[cid] = s['cgpa']
                earlier = ', '.join(codes[k] for k in ranking[:rank-1])
                why = (f'Higher choices ({earlier}) were full at your turn. ' if earlier else '')
                why += f'{codes[cid]} was your highest available choice (rank {rank}).'
                awards.append({'student_id': s['student_id'], 'course_id': cid,
                               'preference_rank': rank, 'explanation': why})
                break
    return awards, cutoffs


def _inputs(cur, cid, lock=False):
    suffix = ' FOR UPDATE' if lock else ''
    cur.execute('SELECT * FROM cycle_students WHERE cycle_id=%s ORDER BY student_id' + suffix, (cid,))
    roster = cur.fetchall()
    cur.execute('SELECT * FROM cycle_courses WHERE cycle_id=%s ORDER BY course_code' + suffix, (cid,))
    courses = cur.fetchall()
    cur.execute('SELECT student_id,course_id,preference_rank FROM cycle_choices WHERE cycle_id=%s '
                'ORDER BY student_id,preference_rank' + suffix, (cid,))
    rankings = defaultdict(list)
    for row in cur.fetchall():
        rankings[row['student_id']].append(row['course_id'])
    return roster, courses, rankings


def finalize(cur, cycle_id):
    cycle = _lock(cur, cycle_id)
    if cycle['status'] == 'finalized':
        return cycle_id
    now = _now(cur)
    if now < cycle['deadline']:
        raise ValueError('Allocation cannot be published before the deadline.')
    roster, courses, rankings = _inputs(cur, cycle_id, lock=True)
    _capacity(roster, courses)
    missing = sum(s['submitted_at'] is None for s in roster)
    if missing:
        raise ValueError(f'{missing} student(s) still need to submit. Change the deadline to collect rankings.')
    awards, cutoffs = allocate(roster, courses, rankings)
    cur.executemany('INSERT INTO cycle_results (cycle_id,student_id,course_id,preference_rank,explanation) '
                    'VALUES (%s,%s,%s,%s,%s)', [(cycle_id, a['student_id'], a['course_id'],
                                                 a['preference_rank'], a['explanation']) for a in awards])
    cur.executemany('UPDATE cycle_courses SET final_cutoff=%s WHERE cycle_id=%s AND course_id=%s',
                    [(value, cycle_id, cid) for cid, value in cutoffs.items()])
    cur.execute("UPDATE cycles SET finalized_at=%s,status='finalized' WHERE cycle_id=%s", (now, cycle_id))
    return cycle_id


def _student_dashboard(cur, data, student_id):
    cycle = data['cycle']
    args = (cycle['cycle_id'], student_id)
    cur.execute('SELECT student_id,name,usn,sr,cgpa,department,semester,tie_draw,submitted_at '
                'FROM cycle_students WHERE cycle_id=%s AND student_id=%s', args)
    student = cur.fetchone()
    cur.execute('SELECT course_id FROM cycle_choices WHERE cycle_id=%s AND student_id=%s ORDER BY preference_rank', args)
    choices = [r['course_id'] for r in cur.fetchall()]
    cur.execute('SELECT course_id,course_code,course_name,description,capacity FROM cycle_courses '
                'WHERE cycle_id=%s ORDER BY course_code', (args[0],))
    courses = list(cur.fetchall())
    data.update(student=student, eligible=True, can_edit=cycle['status'] == 'open' and not cycle['expired'],
                choices=choices, submitted_at=student['submitted_at'], courses=courses)
    if cycle['status'] == 'finalized':
        cur.execute('SELECT r.course_id,r.preference_rank,r.explanation,c.final_cutoff,c.course_name,c.course_code '
                    'FROM cycle_results r JOIN cycle_courses c ON c.cycle_id=r.cycle_id AND c.course_id=r.course_id '
                    'WHERE r.cycle_id=%s AND r.student_id=%s', args)
        result = cur.fetchone()
        if result:
            data['result'] = dict(student, **result)
            for c in courses:
                if c['course_id'] == result['course_id']:
                    c['final_cutoff'] = result['final_cutoff']
    return data


def dashboard(cur, student_id=None, cycle_id=None):
    now = _now(cur)
    query = 'SELECT c.cycle_id,c.status,c.deadline,c.opened_at,c.finalized_at FROM cycles c'
    if student_id is not None:
        query += ' JOIN cycle_students s ON c.cycle_id=s.cycle_id WHERE s.student_id=%s'
    cur.execute(query + ' ORDER BY c.cycle_id DESC', (student_id,) if student_id is not None else ())
    history = list(cur.fetchall())
    for c in history:
        c['expired'] = c['deadline'] <= now
    cycle = next((c for c in history if cycle_id is None or c['cycle_id'] == cycle_id), None)
    if cycle_id is not None and not cycle:
        raise ValueError('Cycle is unavailable.')
    stats = dict(roster_count=0, submitted_count=0, missing_count=0, total_capacity=0)
    data = dict(cycle=cycle, cycles=history, courses=[], as_of=now)
    if student_id is None:
        data.update(stats=stats, results=[])
    else:
        data.update(student=None, eligible=False, can_edit=False, choices=[], submitted_at=None, result=None)
    if not cycle:
        return data
    if student_id is not None:
        return _student_dashboard(cur, data, student_id)
    cid = cycle['cycle_id']
    roster, courses, rankings = _inputs(cur, cid)
    data['courses'] = list(courses)
    by_course = {c['course_id']: c for c in courses}
    by_student = {s['student_id']: s for s in roster}
    submitted = [s for s in roster if s['submitted_at'] is not None]
    published = cycle['status'] == 'finalized'
    stats.update(roster_count=len(roster), submitted_count=len(submitted), missing_count=len(roster)-len(submitted),
                 total_capacity=sum(c['capacity'] for c in courses))
    data['outstanding'] = [s for s in roster if s['submitted_at'] is None]
    estimates = {}
    previous = {}
    if not published:
        _, estimates = allocate(submitted, courses, rankings)
        cur.execute('SELECT cc.course_id,cc.cycle_id,cc.final_cutoff FROM cycle_courses cc '
                    'JOIN cycles c ON c.cycle_id=cc.cycle_id WHERE c.status=%s AND cc.cycle_id<%s '
                    'ORDER BY cc.cycle_id DESC', ('finalized', cid))
        for row in cur.fetchall():
            previous.setdefault(row['course_id'], row)
    for c in courses:
        c.update(allocated=0, first_choices=0, demand_by_rank={}, estimated_cutoff=estimates.get(c['course_id']),
                 previous=previous.get(c['course_id']))
    for ranking in rankings.values():
        for pos, course in enumerate(ranking, 1):
            c = by_course[course]
            c['demand_by_rank'][pos] = c['demand_by_rank'].get(pos, 0) + 1
            if pos == 1:
                c['first_choices'] += 1
    if published:
        cur.execute('SELECT student_id,course_id,preference_rank,explanation FROM cycle_results WHERE cycle_id=%s', (cid,))
        for award in cur.fetchall():
            course = by_course[award['course_id']]
            course['allocated'] += 1
            student = by_student[award['student_id']]
            result = {**student, **award, 'course_code': course['course_code'], 'course_name': course['course_name'],
                      'final_cutoff': course['final_cutoff']}
            data['results'].append(result)
        data['results'].sort(key=lambda s: (-s['cgpa'], s['tie_draw']))
    return data
