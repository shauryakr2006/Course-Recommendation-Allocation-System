"""Merit and preference based allocation for the teacher demo workspace."""
from decimal import Decimal


def allocate(students, courses, preferences, *, require_complete=True):
    """Return assignments and course cutoffs without mutating inputs.

    Equal CGPAs are ordered by ascending student_id. This stable administrative
    tie-break is not treated as a CGPA difference and does not use submission time.
    """
    students = list(students)
    courses = list(courses)
    offered = {int(course['course_id']) for course in courses}
    capacity = {int(course['course_id']): int(course['max_allocations']) for course in courses}
    if not courses:
        raise ValueError('Publish at least one elective course before allocating.')
    if not students:
        if require_complete:
            raise ValueError('Add at least one student before final allocation.')
        return [], {course_id: None for course_id in offered}
    if require_complete and sum(capacity.values()) < len(students):
        raise ValueError('Insufficient total seat capacity for every student.')

    normalized = {}
    for student in students:
        sid = int(student['student_id'])
        ranking = [int(course_id) for course_id in preferences.get(sid, [])]
        if len(ranking) != len(offered) or set(ranking) != offered:
            if require_complete:
                raise ValueError(f"{student['name']} must rank every offered course exactly once.")
            continue
        normalized[sid] = ranking

    remaining = dict(capacity)
    assignments = []
    cutoffs = {course_id: None for course_id in offered}
    for student in sorted(students, key=lambda row: (-Decimal(str(row['cgpa'])), int(row['student_id']))):
        sid = int(student['student_id'])
        ranking = normalized.get(sid)
        if ranking is None:
            continue
        for rank, course_id in enumerate(ranking, start=1):
            if remaining[course_id] <= 0:
                continue
            remaining[course_id] -= 1
            cgpa = Decimal(str(student['cgpa']))
            cutoff = cutoffs[course_id]
            cutoffs[course_id] = cgpa if cutoff is None else min(cutoff, cgpa)
            assignments.append({
                'student_id': sid,
                'course_id': course_id,
                'preference_rank': rank,
                'cgpa': cgpa,
            })
            break
    if require_complete and len(assignments) != len(students):
        raise ValueError('Some students could not be allocated; verify preferences and total capacity.')
    return assignments, cutoffs
