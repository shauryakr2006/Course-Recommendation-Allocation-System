# Portal operations and verification

The [quick start](./README.md) describes setup, local account provisioning and the demonstration workflow. Live requests use parameterized PyMySQL queries, with transactions controlled by Flask. The explicit `setup-live` command loads the live schema and additive sample roster/catalog. `setup-sandbox` seeds the 100-student preference fixture only if all tables it resets are empty; otherwise it preserves existing sandbox data. Neither setup command creates student login accounts. No import-time SQL or JEMS credential exchange occurs.

### Access boundaries

- `/login` creates a fresh authenticated session. The browser carries a signed cookie; the server verifies an expiring hashed token and reloads the database role on each protected request. Logout revokes the token. Form writes and sandbox JSON writes require CSRF tokens. Use HTTPS outside localhost; the Flask development server is for demonstration.
- `/` selects a role-specific dashboard. `/api/me` returns the signed-in user's dashboard, never an arbitrary student's profile. `/preferences` is student-only. `/teacher/*` and `/api/teacher/dashboard` are teacher-only. Legacy `/api/*` endpoints and `/sandbox` are also teacher-only, including GETs. The teacher role is assigned only via a trusted administrator terminal.
- Published cycle snapshots are historical records. Do not reload a live schema, manually overwrite deadlines to demonstrate closing, or run legacy SQL tests against it. For a live presentation choose a deadline a few minutes ahead. Keep the database clock synchronized (UTC).

### Verification

Run `python -m unittest discover -s tests` for the allocation tests. The HTTP/MySQL acceptance test is opt-in because it creates accounts, finalizes a cycle and resets **both sandbox fixtures**. Point `MYSQL_SOCKET` or `MYSQL_HOST`/`MYSQL_PORT` at a dedicated disposable server with empty live and sandbox schemas, run both setup commands, and set `ELECTIVE_DISPOSABLE_TEST=1` before running discovery. Never enable this test against a shared instance. It verifies login, self-only data, direct-route permissions, CSRF, deadlines, estimates, concurrent publication, history, logout revocation and sandbox isolation. The original [SQL tests](./sql/tests.sql) are a separate laboratory exercise with different expected rules.
