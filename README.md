# College elective allocation portal

The Flask application opens at a **Student / Teacher login**. Teachers can choose between the cycle-based portal allocator and the legacy tag-based allocation mode. Both modes use the single `elective_portal` database; legacy tables and routines use a `lab_` namespace so legacy resets cannot change portal cycles. Starting Flask never initializes or resets data.

## First-time setup

1. Use Python 3.10+ and MySQL 8.0.16+ with InnoDB. Create a virtual environment, activate it, then install the Python dependencies listed in `requirements.txt`. Dataset resets run through PyMySQL, so no MySQL command-line client or Windows `cmd.exe` is needed. On Windows, activate with `.venv\Scripts\activate` if the environment is named `.venv`.
2. Have the database administrator create one new empty database, `elective_portal` (utf8mb4). Never point it at an existing college or lab database. The original `course_recommendation_system` database is not modified.
3. Set `PORTAL_DB_USER` and `PORTAL_DB_PASSWORD` privately in the process environment. Host defaults to `127.0.0.1:3306`; override `MYSQL_HOST`, `MYSQL_PORT`, or `MYSQL_SOCKET` as needed. Set `PORTAL_SECRET_KEY` to a persistent random secret (generate with `python -c "import secrets; print(secrets.token_hex(32))"`). Without it a restart signs everyone out. Enable `PORTAL_HTTPS=1` when serving over HTTPS. Do not reuse any credentials from old lab versions; rotate previously exposed DB passwords.
4. If an existing `elective_sandbox` contains legacy records you need to keep, set `SANDBOX_DB_USER` and `SANDBOX_DB_PASSWORD` to a read-only source account and run `python -m flask --app web.app migrate-sandbox` **before** `setup-live`. It copies students, courses, tags and preferences to empty `lab_*` tables and never writes to the source; it refuses to merge into a non-empty target. Old allocation outcomes are not copied because they were produced by the retired cut-off-based policy. Then run `python -m flask --app web.app setup-live`. Setup installs the portal schema; additively inserts the 110 master student records (10 portal samples plus 100 roster records), 7 courses, sample tags, and the 10-student sample cycle. It also installs the namespaced legacy schema and loads the [100-student preference fixture](./sql/dataset_100_students.sql) into `lab_*` tables only when those tables are empty. Existing portal cycles and legacy source data are preserved; old sandbox allocations are invalidated once for the new policy. `setup-sandbox` remains a compatibility alias for installing the legacy namespace in `elective_portal`. Neither setup command creates student login accounts. Use schema-owner credentials for setup. Runtime access needs SELECT/INSERT/UPDATE/DELETE on `elective_portal`; legacy resets use deletes, not TRUNCATE or DROP.
5. From the administrator's terminal run `python -m flask --app web.app account teacher lecturer` and enter a **new local password** at the hidden prompt. Start `python -m flask --app web.app run` and visit http://127.0.0.1:5000. Use the Teacher toggle to sign in. No shared passwords or automatically privileged demo logins are installed.

## Optional interactive development helper

For Bash on Linux or WSL, [`portal-dev.sh`](./portal-dev.sh) prompts for database credentials without saving passwords or putting them in command arguments. Activate your virtual environment first, then make the helper executable once:

```bash
chmod +x ./portal-dev.sh
```

The portal and demo sandbox tables both live in `elective_portal`; sandbox tables use the `lab_*` prefix. The helper's setup and run commands therefore prompt for **portal** credentials:

```bash
./portal-dev.sh setup-live
./portal-dev.sh account teacher lecturer
./portal-dev.sh run
```

`setup-live` installs the portal and namespaced sandbox schemas, adds the live sample data, and loads the 100-student sandbox fixture only when the sandbox tables are empty. `setup-sandbox` is a compatibility alias; `setup-all` runs the same setup. These commands preserve existing records apart from the one-time removal of legacy allocation outcomes produced by the retired cutoff-based policy.

To copy student, course, tag, and preference inputs from an existing `elective_sandbox`, run `./portal-dev.sh migrate-sandbox` **before** setup. It prompts for a portal schema-owner account and a read-only source account for `elective_sandbox`. Old allocation outcomes are recalculated under the current policy and are not copied.

For `account`, enter the portal runtime database credentials; Flask then securely prompts for the new local account password. A student account requires an existing profile with a matching verified USN/SR number. For `run`, enter the portal runtime credentials. The helper creates or reuses a private persistent Flask secret key at `${XDG_CONFIG_HOME:-~/.config}/course-recommendation-allocation-system/portal_secret_key` unless `PORTAL_SECRET_KEY` is already set. Its directory is owner-only and the key file has mode `600`; do not commit the key.

The database variables used by the app are `PORTAL_DB_USER` / `PORTAL_DB_PASSWORD` for `elective_portal`. `SANDBOX_DB_USER` / `SANDBOX_DB_PASSWORD` are used only as a read-only source for `migrate-sandbox`; the running demo does not connect to `elective_sandbox`.

Optional connection overrides can be exported before invoking the helper: `MYSQL_HOST`, `MYSQL_PORT`, and `MYSQL_SOCKET`. “Access denied (using password: NO)” means no password reached Flask; run the helper and enter one at the prompt. “Access denied (using password: YES)” means check the username/password pair and MySQL host grant. If tables are missing, run `setup-live` with the schema-owner account. Use MySQL 8.0.16 or newer; MariaDB may not support all routines used by setup.

## Demonstrate a live cycle

- The main portal and **Legacy allocation mode** both allocate by CGPA merit and ranked preferences. The main portal uses a frozen lottery for exact CGPA ties; the sandbox uses ascending student ID as its documented deterministic tie-break. The sandbox keeps its 10/100-student cohorts, interest tags, metrics and scenarios in `lab_*` tables. Tags are for discovery only and do not determine allocation. Its reset does not affect cycle records. No student accounts or shared passwords are seeded. This is local authentication, **not JEMS**: no authorized integration is bundled, and no JEMS password should ever be entered.
- The sandbox preference window has a configurable **IST deadline**. During the open window, each student must rank every offered course once; the teacher can revise CGPAs and rankings. The dashboard labels current cut-off estimates as **PREDICTED / ESTIMATED**. They use complete submitted rankings, current CGPAs and capacities, and never change final allocation.
- After the deadline, the teacher initiates final allocation. Students are processed by descending CGPA, then ascending student ID for equal CGPAs. That stable ID ordering is an explicit administrative tie-break, not a CGPA difference; submission time does not break ties. Each student gets their highest-ranked course with a free seat. Insufficient total capacity or any incomplete ranking blocks publication. Final cut-offs are calculated afterward as the lowest allocated CGPA per course; courses with no allocations have no cut-off. Repeated publication preserves the result.
- For a fresh cycle, open a window with a future **IST deadline** and sufficient seats. The roster, CGPAs, equal-CGPA tie draw, courses, and capacities are frozen at opening. Later directory changes apply to future cycles. Students rank every offered course, confirm submission, and may replace their ranking before the deadline. Teacher estimates use only submitted rankings; a blank estimate means there is no simulated allocation to that course yet.
- After the deadline, confirm publication. Missing submissions block publication; extend the deadline to collect them. The allocator walks descending CGPA and, for exact ties, the frozen draw order. Each student takes their highest-ranked available seat. A course’s final cut-off is the lowest CGPA it received, even if it has spare seats; a course with no students has **no cut-off**. Repeated publication returns the same results. Use the cycle selector for reports.
- The **Legacy allocation mode** starts with the 100-student preference fixture when its namespaced tables are empty. Choose Reset to switch fixtures later; reloads replace **legacy-mode data only**. The cycle-based portal allocator retains its separate rules and immutable cycle history.

See [implementation and test notes](./README_DOCS.md) and the [code map](./CODEBASE.md).

---

# Original laboratory project — sandbox reference

The following describes the historical standalone lab and its SQL, **not live portal setup or policy**. For the current Flask launcher and dataset options, follow the instructions above.

**Course:** 24CS520 (Database Management Systems) / 24CS58L (DBMS Laboratory)  
**Institution:** Sri Jayachamarajendra College of Engineering (SJCE), JSS S&TU, Mysuru  
**Academic Semester:** V Semester B.E. (Computer Science & Engineering)  
**Scope:** Flask allocation logic with MySQL transactions, triggers, views, and integrity constraints.

---

## 1. Overview & Architecture

The system separates informational course discovery from seat allocation. Interest tags can help students explore the catalog, but do not filter courses or affect assignments. Each student submits a complete ranked list before the configured deadline.

---

## 2. Allocation Rules & Engine Logic (Plain English)

Final allocation runs after the deadline in a transaction. The allocator sorts students by descending CGPA and then ascending student ID. The ID rule applies only when CGPAs are equal, is documented as a stable administrative tie-break, and does not imply a merit difference. For each student, it scans preferences from rank 1 and assigns the first course with a remaining seat. A unique allocation constraint and the capacity trigger guard the one-seat-per-student and seat-limit invariants.

The final run requires a complete ranking from every student and total capacity at least equal to the roster size. It fails without publishing partial results if either condition is false. The operation is repeatable: once finalized, subsequent requests return the existing allocation. After assignment, the lowest allocated CGPA becomes each course's final cut-off; empty courses have no cut-off.

Before finalization, the teacher sees predicted cut-offs from complete live rankings, current CGPAs, and course capacities. Estimates are advisory and are never inputs to final allocation. The sandbox has no prior run history to use for estimates.

---

## Lab artifacts

The legacy allocation mode uses the [10-student fixture](./sql/dataset_10_students.sql), [100-student fixture](./sql/dataset_100_students.sql), course catalog, student explorer, interactive scenarios, seat metrics, schema viewer and database triggers. The [eight-student benchmark](./sql/sample_data.sql), [demonstration queries](./sql/demo_queries.sql), [tests](./sql/tests.sql), [project report](./DBMS_Project_Report.docx) and [ER diagram](./er_diagram.png) remain references to the original lab. The two UI reset choices are 10 and 100 students.
