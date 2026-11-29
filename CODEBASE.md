# Elective portal — code map

| Component | Responsibility |
|---|---|
| [Flask entry point](./web/app.py) | Registers the live portal and serves the teacher-only legacy sandbox APIs. |
| [Portal routes](./web/portal.py) | Login, authorization, CSRF, dashboards, teacher management, account provisioning and form handling. |
| [Database adapter](./web/db.py) | Separate live/sandbox connections, transaction boundaries, allowlisted installer. |
| [Cycle service](./web/cycles.py) | Freeze roster and catalog, validate full preferences/deadline, serialize publication, simulate and derive cut-offs. |
| [Live schema](./sql/portal.sql) | Accounts, sessions, directory, cycles, snapshots, preferences and immutable published outcomes. |
| [Templates](./web/templates/) | Separate login/student/teacher screens; the original index template is the teacher sandbox. |
| [Legacy schema](./sql/schema.sql) | Original triggers, shortlist, course-first routines; retained for the laboratory only. |
| [Tests](./tests/) | Allocation invariants and disposable-database HTTP acceptance flow. |

See [README](./README.md) for supported setup and [README_DOCS](./README_DOCS.md) for the security boundary and test instructions.
