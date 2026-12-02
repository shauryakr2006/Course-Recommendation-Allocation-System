"""One-click dataset switcher for live DBMS viva and demo cohorts."""
from pathlib import Path

SQL_DIR = Path(__file__).resolve().parents[1] / "sql"

_DEMO_10_STUDENTS = [
    ("Aarav Shah", "DEMO-USN-001", "DEMO-SR-001", "8.70", "CSE", "V"),
    ("Diya Reddy", "DEMO-USN-002", "DEMO-SR-002", "9.10", "CSE", "V"),
    ("Kabir Rao", "DEMO-USN-003", "DEMO-SR-003", "6.80", "CSE", "V"),
    ("Meera Nair", "DEMO-USN-004", "DEMO-SR-004", "7.95", "CSE", "V"),
    ("Rohan Iyer", "DEMO-USN-005", "DEMO-SR-005", "8.40", "CSE", "V"),
    ("Sana Khan", "DEMO-USN-006", "DEMO-SR-006", "7.10", "CSE", "V"),
    ("Vihaan Pillai", "DEMO-USN-007", "DEMO-SR-007", "9.40", "CSE", "V"),
    ("Anika Joshi", "DEMO-USN-008", "DEMO-SR-008", "6.50", "CSE", "V"),
    ("Aditya Sharma", "DEMO-USN-009", "DEMO-SR-009", "8.60", "CSE", "V"),
    ("Sneha Gowda", "DEMO-USN-010", "DEMO-SR-010", "7.40", "ISE", "V"),
]

_DEMO_7_COURSES = [
    ("24CS540", "Artificial Intelligence", "Foundations and applications of artificial intelligence.", 3, "7.00"),
    ("24CS551", "Image Processing", "Techniques for digital image analysis and processing.", 4, "6.50"),
    ("24CS560", "Cloud Computing", "Cloud platforms, services, and distributed application design.", 2, "7.20"),
    ("24CS570", "Competitive Programming", "Algorithmic problem solving and programming contest practice.", 3, "8.00"),
    ("24CS581", "Deep Learning & Neural Networks", "Neural network architectures and deep learning applications.", 3, "7.80"),
    ("24CS582", "Cyber Security & Ethical Hacking", "Security principles, threat analysis, and defensive testing.", 4, "6.80"),
    ("24CS583", "Full-Stack Web Development", "Design and implementation of modern end-to-end web applications.", 5, "6.00"),
]

_BENCH_8_STUDENTS = [
    ("Aarav Shah", "BENCH-USN-001", "BENCH-SR-001", "8.70", "CSE", "V"),
    ("Diya Reddy", "BENCH-USN-002", "BENCH-SR-002", "9.10", "CSE", "V"),
    ("Kabir Rao", "BENCH-USN-003", "BENCH-SR-003", "6.80", "CSE", "V"),
    ("Meera Nair", "BENCH-USN-004", "BENCH-SR-004", "7.95", "CSE", "V"),
    ("Rohan Iyer", "BENCH-USN-005", "BENCH-SR-005", "8.40", "CSE", "V"),
    ("Sana Khan", "BENCH-USN-006", "BENCH-SR-006", "7.10", "CSE", "V"),
    ("Vihaan Pillai", "BENCH-USN-007", "BENCH-SR-007", "9.40", "CSE", "V"),
    ("Anika Joshi", "BENCH-USN-008", "BENCH-SR-008", "6.50", "CSE", "V"),
]

_BENCH_4_COURSES = [
    ("24CS540", "Artificial Intelligence", "Foundations and applications of artificial intelligence.", 3, "7.00"),
    ("24CS551", "Image Processing", "Techniques for digital image analysis and processing.", 4, "6.50"),
    ("24CS560", "Cloud Computing", "Cloud platforms, services, and distributed application design.", 2, "7.50"),
    ("24CS570", "Competitive Programming", "Algorithmic problem solving and programming contest practice.", 3, "8.00"),
]


async def _clear_cohort_data(cur):
    for table in (
        "cycle_results",
        "cycle_choices",
        "cycle_students",
        "cycle_courses",
        "cycles",
        "portal_student_tag_preferences",
        "portal_course_tag_map",
        "portal_course_eligibility",
        "portal_tags",
        "courses",
        "students",
    ):
        await cur.execute(f"DELETE FROM {table}")


async def _insert_courses_and_tags(cur, courses_spec, tag_names, tag_map):
    await cur.executemany(
        "INSERT INTO courses (course_code, course_name, description, capacity) VALUES (%s, %s, %s, %s)",
        [(code, name, desc, cap) for code, name, desc, cap, _ in courses_spec],
    )
    await cur.execute("SELECT course_id, course_code FROM courses")
    course_ids = {r["course_code"]: r["course_id"] for r in await cur.fetchall()}

    await cur.executemany(
        "INSERT INTO portal_course_eligibility (course_id, min_cgpa_required) VALUES (%s, %s)",
        [(course_ids[code], min_cgpa) for code, _, _, _, min_cgpa in courses_spec],
    )
    await cur.executemany(
        "INSERT INTO portal_tags (tag_name) VALUES (%s)",
        [(t,) for t in tag_names],
    )
    await cur.execute("SELECT tag_id, tag_name FROM portal_tags")
    tag_ids = {r["tag_name"]: r["tag_id"] for r in await cur.fetchall()}

    await cur.executemany(
        "INSERT INTO portal_course_tag_map (course_id, tag_id) VALUES (%s, %s)",
        [(course_ids[code], tag_ids[tname]) for code, tname in tag_map if code in course_ids and tname in tag_ids],
    )
    return course_ids, tag_ids


async def switch_dataset(cur, dataset_name: str) -> str:
    """Reset cohort data and load one of: 10_students, 100_students, 8_students."""
    if dataset_name not in {"10_students", "100_students", "8_students"}:
        raise ValueError("Unknown dataset choice.")

    await _clear_cohort_data(cur)

    if dataset_name == "100_students":
        raw_sql = (SQL_DIR / "portal_sample_data.sql").read_text(encoding="utf-8")
        for stmt in raw_sql.split(";"):
            cleaned = "\n".join(
                line for line in stmt.splitlines() if not line.strip().startswith("--")
            ).strip()
            if cleaned:
                await cur.execute(cleaned)
        return "Loaded 100+ student institutional cohort (110 students, 7 courses, sample cycle)."

    if dataset_name == "10_students":
        await cur.executemany(
            "INSERT INTO students (name, usn, sr, cgpa, department, semester, cgpa_verified) "
            "VALUES (%s, %s, %s, %s, %s, %s, TRUE)",
            _DEMO_10_STUDENTS,
        )
        tags = ["Programming", "Scoring", "Project-Based", "Theory-Heavy", "AI-ML", "Web-Dev", "Research-Oriented"]
        tag_map = [
            ("24CS540", "Project-Based"), ("24CS540", "Theory-Heavy"), ("24CS540", "AI-ML"),
            ("24CS551", "Project-Based"), ("24CS551", "Scoring"), ("24CS551", "AI-ML"),
            ("24CS560", "Programming"), ("24CS560", "Project-Based"),
            ("24CS570", "Programming"), ("24CS570", "Scoring"),
            ("24CS581", "Programming"), ("24CS581", "AI-ML"), ("24CS581", "Research-Oriented"),
            ("24CS582", "Programming"), ("24CS582", "Project-Based"),
            ("24CS583", "Programming"), ("24CS583", "Web-Dev"), ("24CS583", "Project-Based"),
        ]
        await _insert_courses_and_tags(cur, _DEMO_7_COURSES, tags, tag_map)
        await cur.execute(
            """
            INSERT INTO portal_student_tag_preferences (student_id, tag_id, preference_rank)
            SELECT p.student_id, p.tag_id,
                   ROW_NUMBER() OVER (PARTITION BY p.student_id ORDER BY p.tag_order)
            FROM (
                SELECT s.student_id, t.tag_id, MOD(s.student_id + t.tag_id, 7) AS tag_order
                FROM students s
                CROSS JOIN portal_tags t
                WHERE MOD(s.student_id + t.tag_id, 7) < 3
            ) AS p
            """
        )
        return "Loaded 10-student demo cohort (10 students, 7 courses)."

    # 8_students benchmark
    await cur.executemany(
        "INSERT INTO students (name, usn, sr, cgpa, department, semester, cgpa_verified) "
        "VALUES (%s, %s, %s, %s, %s, %s, TRUE)",
        _BENCH_8_STUDENTS,
    )
    tags = ["Programming", "Scoring", "Project-Based", "Theory-Heavy"]
    tag_map = [
        ("24CS540", "Project-Based"), ("24CS540", "Theory-Heavy"),
        ("24CS551", "Project-Based"), ("24CS551", "Scoring"),
        ("24CS560", "Programming"), ("24CS560", "Project-Based"),
        ("24CS570", "Programming"), ("24CS570", "Scoring"),
    ]
    await _insert_courses_and_tags(cur, _BENCH_4_COURSES, tags, tag_map)
    return "Loaded 8-student benchmark cohort (8 students, 4 courses)."
