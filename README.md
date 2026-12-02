# Course Recommendation & Allocation System

A **FastAPI + MySQL 8.0 (`asyncmy`) + Jinja2 + HTMX + Pico.css** web application for college elective course recommendation and merit-based seat allocation.

## Features

- **Role-Based Access Control:**
  - **God Mode (`/god`):** Auto-seeded from `.env` on startup. Inspects all tables and views in `elective_portal` (with sensitive columns masked) and creates Teacher accounts (`POST /god/teachers`).
  - **Teacher Desk (`/teacher`, `/teacher/db`, `/api/teacher/dashboard`):**
    - Add, edit, and search students (USN/SR), verify self-registered student CGPAs, and create/reset login passwords for any student.
    - Add and edit elective courses with `min_cgpa_required` eligibility floors and `portal_tags`.
    - Open, extend, finalize, and delete allocation cycles with a **Cycle Selector** (`?cycle_id=...`).
    - View live **estimated cut-offs** (from submitted rankings while a cycle is open), **previous cycle cut-offs**, per-course 1st-choice demand, submission progress, and outstanding students.
    - Inspect scoped academic views (`/teacher/db`).
  - **Student Portal (`/student`, `/register`, `/api/me`):**
    - Self-register (pending teacher CGPA verification) or sign in with USN/SR and password (seeded students automatically receive `DEFAULT_STUDENT_PASSWORD` from `.env` on startup).
    - Assign explicit priority ranks (`1, 2, 3...`) to interest tags and filter eligible recommendations (`v_student_recommendations`) live with HTMX.
    - Submit/update complete course rankings before the IST deadline, and inspect past cycle results via the cycle selector.
- **Minimal Cut-Off Allocation Engine (`app/allocator.py`):**
  - Merit-first allocation (`cgpa DESC`, then frozen randomized `tie_draw ASC`).
  - Enforces `min_cgpa_required` eligibility floors snapshotted into `cycle_courses`.
  - Computes minimal cut-offs: lowest admitted CGPA for full courses, or `min_cgpa_required` for unfilled courses.
  - Handles `UNALLOTTED` students cleanly and persists per-student explanations.
- **DBMS Invariants:**
  - MySQL `VIEW`s (`v_student_recommendations`, `v_teacher_students`, `v_teacher_allocations`).
  - `BEFORE INSERT` trigger `trg_cycle_result_capacity` enforcing course seat capacity at the database tier.

## Quick Start (Demo)

### 1. Configure `.env`

Edit [`.env`](./.env) in the project root first (no manual `export` commands required):

```ini
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=<insert password here>
MYSQL_DB=elective_portal

GOD_USERNAME=god
GOD_PASSWORD=god
DEFAULT_STUDENT_PASSWORD=student123
```

*(Setting `DEFAULT_STUDENT_PASSWORD` automatically provisions a default login on startup for any seeded student who does not yet have an account. Leave it blank to disable.)*

### 2. Initialize MySQL 8.0 Database

Start your MySQL server, create the `elective_portal` database, and load the schema, sample data, and v2 upgrade:

```bash
# For Docker users:
docker exec elective-mysql mysql -uroot -pdaddy -e "CREATE DATABASE IF NOT EXISTS elective_portal CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
docker exec -i elective-mysql mysql -uroot -pdaddy elective_portal < sql/portal.sql
docker exec -i elective-mysql mysql -uroot -pdaddy elective_portal < sql/portal_sample_data.sql
docker exec -i elective-mysql mysql -uroot -pdaddy elective_portal < sql/portal_v2_upgrade.sql

# For local MySQL users:
mysql -uroot -p -e "CREATE DATABASE IF NOT EXISTS elective_portal CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -uroot -p elective_portal < sql/portal.sql
mysql -uroot -p elective_portal < sql/portal_sample_data.sql
mysql -uroot -p elective_portal < sql/portal_v2_upgrade.sql
```

> **Linux note (`Error 1698: Access denied for user 'root'@'localhost'`):** On Ubuntu/Debian, `root` uses `auth_socket` by default. Create a dedicated TCP user (e.g., `portal`) matching `.env`, or switch `root` to `caching_sha2_password`.

### 3. Install Dependencies & Run

```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open **http://127.0.0.1:8000**:
- Sign in as **God Mode** (`god` / `god`) to create a Teacher account.
- Sign in as any **seeded student** using their USN or SR (e.g., `DEMO-USN-001`) and `student123`.

## Running Tests

```bash
python -m unittest discover -s tests -v
```
