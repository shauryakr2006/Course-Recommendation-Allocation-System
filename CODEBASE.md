# Elective portal — code map

| Component | Responsibility |
|---|---|
| [Flask entry point](./web/app.py) | Registers the portal and serves teacher-only legacy allocation APIs against namespaced tables. |
| [Portal routes](./web/portal.py) | Login, role authorization, CSRF, dashboards, student tag filters, teacher management, and account provisioning. |
| [Database adapter](./web/db.py) | Live transactions, legacy SQL namespacing, and allowlisted SQL installers. |
| [Cycle service](./web/cycles.py) | Freeze roster and catalog, validate full preferences/deadline, serialize publication, simulate and derive cut-offs. |
| [Legacy allocator](./web/legacy_allocation.py) | Merit-first sandbox allocation, complete-ranking validation, capacity checks, tie policy, and post-allocation cut-offs. |
| [Live schema](./sql/portal.sql) | Accounts, sessions, directory, interest tags, cycles, snapshots, preferences and published outcomes. |
| [Templates](./web/templates/) | Login, student/teacher cycle dashboards, and the teacher-only legacy allocation workspace. |
| [Legacy schema](./sql/schema.sql) | Source schema for namespaced sandbox data, deadline control, and seat-capacity triggers. |
| [Tests](./tests/) | Allocation invariants and disposable-database HTTP acceptance flow. |

See [README](./README.md) for supported setup and [README_DOCS](./README_DOCS.md) for the security boundary and test instructions.
