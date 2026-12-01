# College elective allocation portal

The Flask application opens at a **Student / Teacher login**. Teachers can choose between the cycle-based portal allocator and the legacy tag-based allocation mode. Both modes use the single `elective_portal` database; legacy tables and routines use a `lab_` namespace so legacy resets cannot change portal cycles. Starting Flask never initializes or resets data.

## First-time setup

1. Use Python 3.10+ and MySQL 8.0.16+ with InnoDB. Create a virtual environment, activate it, then install the Python dependencies listed in `requirements.txt`. Dataset resets run through PyMySQL, so no MySQL command-line client or Windows `cmd.exe` is needed. On Windows, activate with `.venv\Scripts\activate` if the environment is named `.venv`.
2. Have the database administrator create one new empty database, `elective_portal` (utf8mb4). Never point it at an existing college or lab database. The original `course_recommendation_system` database is not modified.
3. Set `PORTAL_DB_USER` and `PORTAL_DB_PASSWORD` privately in the process environment. Host defaults to `127.0.0.1:3306`; override `MYSQL_HOST`, `MYSQL_PORT`, or `MYSQL_SOCKET` as needed. Set `PORTAL_SECRET_KEY` to a persistent random secret (generate with `python -c "import secrets; print(secrets.token_hex(32))"`). Without it a restart signs everyone out. Enable `PORTAL_HTTPS=1` when serving over HTTPS. Do not reuse any credentials from old lab versions; rotate previously exposed DB passwords.
4. If an existing `elective_sandbox` contains legacy records you need to keep, set `SANDBOX_DB_USER` and `SANDBOX_DB_PASSWORD` to a read-only source account and run `python -m flask --app web.app migrate-sandbox` **before** `setup-live`. It copies legacy rows to empty `lab_*` tables and never writes to the source; it refuses to merge into a non-empty target. Then run `python -m flask --app web.app setup-live`. Setup installs the portal and tag-shortlist schema; additively inserts the 110 master student records (10 portal samples plus 100 roster records), 7 courses, sample tags, and the 10-student sample cycle. It also installs the namespaced legacy schema and loads the [100-student preference fixture](./sql/dataset_100_students.sql) into `lab_*` tables only when those tables are empty. Existing portal cycles and legacy data are preserved. `setup-sandbox` remains as a compatibility alias for installing the legacy namespace in `elective_portal`. Neither setup command creates student login accounts. Use schema-owner credentials for setup. Runtime access needs SELECT/INSERT/UPDATE/DELETE on `elective_portal` and EXECUTE on legacy routines; legacy resets use deletes, not TRUNCATE or DROP.
5. From the administrator's terminal run `python -m flask --app web.app account teacher lecturer` and enter a **new local password** at the hidden prompt. Start `python -m flask --app web.app run` and visit http://127.0.0.1:5000. Use the Teacher toggle to sign in. No shared passwords or automatically privileged demo logins are installed.

## Demonstrate a live cycle

- The main portal uses a cycle-based allocator: students rank every offered course and the teacher publishes results after the deadline. The **Legacy allocation mode** retains the 10/100-student cohort switch, tag/CGPA shortlisting, preference-based allocation, metrics, scenarios, reports and trigger/schema demonstrations. Its data lives in `lab_*` tables in the same database, and its reset controls cannot affect live cycle records. Teachers can also edit catalog tags and shortlist CGPA thresholds; students can save their own interest tags and see only eligible matching courses. Teacher database-wide views remain unavailable to students. No student accounts or shared passwords are seeded. This is local authentication, **not JEMS**: no authorized integration is bundled, and no JEMS password should ever be entered.
- For a fresh cycle, open a window with a future **UTC deadline** and sufficient seats. The roster, CGPAs, equal-CGPA tie draw, courses, and capacities are frozen at opening. Later directory changes apply to future cycles. Students rank every offered course, confirm submission, and may replace their ranking before the deadline. Teacher estimates use only submitted rankings; a blank estimate means there is no simulated allocation to that course yet.
- After the deadline, confirm publication. Missing submissions block publication; extend the deadline to collect them. The allocator walks descending CGPA and, for exact ties, the frozen draw order. Each student takes their highest-ranked available seat. A course’s final cut-off is the lowest CGPA it received, even if it has spare seats; a course with no students has **no cut-off**. Repeated publication returns the same results. Use the cycle selector for reports.
- The **Legacy allocation mode** starts with the 100-student preference fixture when its namespaced tables are empty. Choose Reset to switch fixtures later; reloads replace **legacy-mode data only**. The cycle-based portal allocator retains its separate rules and immutable cycle history.

See [implementation and test notes](./README_DOCS.md) and the [code map](./CODEBASE.md).

---

# Original laboratory project — sandbox reference

The following describes the historical standalone lab and its SQL, **not live portal setup or policy**. For the current Flask launcher and dataset options, follow the instructions above.

**Course:** 24CS520 (Database Management Systems) / 24CS58L (DBMS Laboratory)  
**Institution:** Sri Jayachamarajendra College of Engineering (SJCE), JSS S&TU, Mysuru  
**Academic Semester:** V Semester B.E. (Computer Science & Engineering)  
**Scope:** Pure MySQL 8.0 relational database architecture, stored procedures, triggers, views, and integrity constraints.

---

## 1. Overview & Architecture

The **Student Academic Performance & Course Recommendation System** manages course recommendations and deterministic seat allocations for undergraduate elective courses. It decouples interest-based recommendation from seat allocation into two distinct phases:

1. **Phase 1: Tag-Based Shortlisting (Upstream View)**  
   Students express interest by ranking interest tags (*Programming*, *Scoring*, *Project-Based*, *Theory-Heavy*). The system intersects student tag preferences with course tag classifications and verifies that the student meets the minimum CGPA threshold (`cgpa >= min_cgpa_required`). The view `v_student_shortlist` presents each student with deduplicated, eligible courses ordered by their tag preference rank.

2. **Phase 2: Priority-Based Seat Allocation (Stored Procedures & Triggers)**  
   Students review their shortlist and submit ranked course choices (`student_course_preferences`). When demand exceeds course capacity (`max_allocations`), the database executes an automated allocation engine (`run_full_allocation_cycle()` and `allocate_courses()`) that prioritizes students based on academic merit, preference order, timestamp, and unique identifier.

---

## 2. Allocation Rules & Engine Logic (Plain English)

The seat allocation procedure follows strict, transparent, and deterministic rules:

### A. Cycle Idempotency
Whenever `CALL run_full_allocation_cycle();` is invoked:
- All previous records in `allocations` are deleted.
- All course `current_allocations` counters are reset to `0`.
- The procedure iterates sequentially through all courses in ascending order of `course_id`.

### B. Eligibility & Single Allotment Policy
- A student is eligible for seat allocation in a course only if:
  1. The student explicitly submitted a course preference for that course.
  2. The student's CGPA meets or exceeds the course's `min_cgpa_required`.
  3. The student does **not** already hold an `ALLOTTED` seat in any other course during the current allocation cycle.
- Students who submitted a preference for a course but fail the CGPA cutoff are immediately recorded with status **`REJECTED`**.

### C. Multi-Tier Ranking & Deterministic Tie-Breaking
When multiple eligible students compete for available seats in a course, they are ordered using `ROW_NUMBER()` according to four hierarchical criteria:
1. **Academic Merit (`cgpa DESC`):** Students with higher CGPA receive priority.
2. **Student Choice Priority (`preference_rank ASC`):** If CGPAs are tied, a student who selected the course as a higher choice (e.g., 1st choice vs. 2nd choice) wins the seat.
3. **Submission Timestamp (`submitted_at ASC`):** If CGPA and preference rank are tied, the earlier submission wins (first-come, first-served).
4. **Deterministic Tie-Breaker (`student_id ASC`):** If two submissions have identical CGPA, preference rank, and timestamp, the student with the lower `student_id` is allocated the seat. This guarantees that ties never share a rank and allocation outcomes are 100% reproducible.

### D. Seat Allocation & Waitlisting
- Available capacity is calculated as:  
  $$\text{available} = \text{max\_allocations} - \text{current\_allocations}$$
- Ranked candidates with $\text{rank} \le \text{available}$ receive the status **`ALLOTTED`**.
- Ranked candidates with $\text{rank} > \text{available}$ receive the status **`WAITLISTED`**.

### E. Known System Behavior (Dual Status)
A student can be `WAITLISTED` in an oversubscribed course of higher preference and subsequently become `ALLOTTED` in a lower preference course evaluated later in the cycle (for example, student Rohan Iyer is `WAITLISTED` in *24CS560 Cloud Computing* and `ALLOTTED` in *24CS570 Competitive Programming*). This is intentional by design to ensure students are not left without an elective seat when higher-preference courses are full.

### F. Trigger-Enforced Capacity Integrity
- **`trg_before_allocation_insert` (BEFORE INSERT on `allocations`):**  
  If an insert specifies `status = 'ALLOTTED'` and `current_allocations >= max_allocations`, the trigger raises an unhandled SQL exception (`SQLSTATE '45000'`) with the message `'Course full: cannot allot'`, preventing accidental over-allocation even from external direct inserts.
- **`trg_after_allocation_insert` (AFTER INSERT on `allocations`):**  
  When an `ALLOTTED` row is successfully inserted, the trigger automatically increments `courses.current_allocations` by 1.

---

## Lab artifacts

The legacy allocation mode uses the [10-student fixture](./sql/dataset_10_students.sql), [100-student fixture](./sql/dataset_100_students.sql), course catalog, student explorer, interactive scenarios, seat metrics, schema viewer and database triggers. The [eight-student benchmark](./sql/sample_data.sql), [demonstration queries](./sql/demo_queries.sql), [tests](./sql/tests.sql), [project report](./DBMS_Project_Report.docx) and [ER diagram](./er_diagram.png) remain references to the original lab. The two UI reset choices are 10 and 100 students.
