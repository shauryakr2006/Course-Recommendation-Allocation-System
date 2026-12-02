"""FastAPI routes for Auth, Student, Teacher, and God Mode."""
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from decimal import Decimal
from urllib.parse import quote_plus
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Form, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app import allocator, auth, datasets, db

load_dotenv()
IST = ZoneInfo("Asia/Kolkata")
TEMPLATES = Jinja2Templates(directory="app/templates")

TEACHER_ALLOWED_VIEWS = (
    "v_teacher_students",
    "courses",
    "portal_course_eligibility",
    "portal_tags",
    "cycles",
    "v_teacher_allocations",
)
MASKED_COLUMNS = {"password_hash", "token_hash", "csrf_token"}


def ist_time(value: datetime | None, fmt: str = "%Y-%m-%d %H:%M IST") -> str:
    """Format a naive UTC datetime from MySQL as an IST string."""
    if value is None:
        return ""
    return value.replace(tzinfo=timezone.utc).astimezone(IST).strftime(fmt)


TEMPLATES.env.filters["ist_time"] = ist_time


def _parse_ist_deadline(deadline_ist: str) -> datetime:
    """Convert an HTML datetime-local string in IST to naive UTC."""
    try:
        local_dt = datetime.strptime(deadline_ist.strip(), "%Y-%m-%dT%H:%M").replace(tzinfo=IST)
    except ValueError as exc:
        raise ValueError("Enter a valid deadline in IST.") from exc
    return local_dt.astimezone(timezone.utc).replace(tzinfo=None)


def _redirect_with_msg(path: str, *, msg: str | None = None, err: str | None = None) -> RedirectResponse:
    if err:
        return RedirectResponse(f"{path}?err={quote_plus(err)}", status_code=303)
    if msg:
        return RedirectResponse(f"{path}?msg={quote_plus(msg)}", status_code=303)
    return RedirectResponse(path, status_code=303)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await db.init_pool()
    await auth.seed_god_account()
    await auth.seed_default_student_accounts()
    yield
    await db.close_pool()


app = FastAPI(title="Course Recommendation & Allocation System", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="app/static"), name="static")


# ---------------- AUTH & REGISTRATION ----------------

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, err: str | None = None, registered: str | None = None):
    return TEMPLATES.TemplateResponse(request, "login.html", {
        "user": None, "err": err, "registered": registered,
    })


@app.post("/login")
async def login_submit(
    identity: str = Form(...),
    password: str = Form(...),
):
    identity = identity.strip()
    async with db.transaction() as cur:
        await cur.execute(
            """
            SELECT a.account_id, a.role, a.password_hash
            FROM accounts a
            LEFT JOIN students s ON s.student_id = a.student_id
            WHERE a.is_active = TRUE
              AND (a.username = %s OR s.usn = %s OR s.sr = %s)
            LIMIT 1
            """,
            (identity, identity, identity),
        )
        account = await cur.fetchone()
        if not account or not auth.verify_password(account["password_hash"], password):
            return RedirectResponse("/login?err=invalid", status_code=303)

        token = secrets.token_urlsafe(32)
        csrf = secrets.token_hex(32)
        await cur.execute(
            """
            INSERT INTO web_sessions (token_hash, account_id, csrf_token, expires_at)
            VALUES (%s, %s, %s, UTC_TIMESTAMP() + INTERVAL 4 HOUR)
            """,
            (auth.digest(token), account["account_id"], csrf),
        )

    resp = RedirectResponse("/", status_code=303)
    resp.set_cookie(auth.COOKIE_NAME, token, httponly=True, samesite="lax", max_age=14400)
    return resp


@app.post("/logout")
async def logout(
    request: Request,
    user: dict = Depends(auth.require_role("god", "teacher", "student")),
    csrf: str = Form(...),
):
    auth.verify_csrf(user, csrf)
    token = request.cookies.get(auth.COOKIE_NAME, "")
    async with db.transaction() as cur:
        await cur.execute("DELETE FROM web_sessions WHERE token_hash = %s", (auth.digest(token),))
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(auth.COOKIE_NAME)
    return resp


@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, err: str | None = None):
    return TEMPLATES.TemplateResponse(request, "register.html", {"user": None, "err": err})


@app.post("/register")
async def student_self_register(
    name: str = Form(...),
    usn: str = Form(...),
    cgpa: Decimal = Form(...),
    department: str = Form(...),
    semester: str = Form(...),
    password: str = Form(...),
):
    """Students can self-register; role is hardcoded to 'student' server-side."""
    if not (Decimal("0.00") <= cgpa <= Decimal("10.00")):
        return _redirect_with_msg("/register", err="CGPA must be between 0.00 and 10.00.")
    if not password.strip():
        return _redirect_with_msg("/register", err="Password cannot be empty.")
    try:
        async with db.transaction() as cur:
            await cur.execute(
                "INSERT INTO students (name, usn, cgpa, department, semester, cgpa_verified) "
                "VALUES (%s, %s, %s, %s, %s, FALSE)",
                (name.strip(), usn.strip().upper(), cgpa, department.strip(), semester.strip()),
            )
            sid = cur.lastrowid
            await cur.execute(
                "INSERT INTO accounts (role, student_id, password_hash) VALUES ('student', %s, %s)",
                (sid, auth.hash_password(password)),
            )
    except Exception:
        return _redirect_with_msg("/register", err="USN already registered or invalid input.")
    return RedirectResponse("/login?registered=1", status_code=303)


# ---------------- HOME ROUTER ----------------

@app.get("/")
async def home(user: dict = Depends(auth.require_role("god", "teacher", "student"))):
    if user["role"] == "student":
        return RedirectResponse("/student", status_code=303)
    if user["role"] == "teacher":
        return RedirectResponse("/teacher", status_code=303)
    return RedirectResponse("/god", status_code=303)


# ---------------- STUDENT MODE ----------------

async def _fetch_recommendations(cur, student_id: int, tag_id: int | None = None):
    if tag_id:
        await cur.execute(
            """
            SELECT r.*
            FROM v_student_recommendations r
            JOIN portal_course_tag_map ctm ON ctm.course_id = r.course_id
            WHERE r.student_id = %s AND ctm.tag_id = %s
            ORDER BY r.best_tag_rank, r.course_code
            """,
            (student_id, tag_id),
        )
    else:
        await cur.execute(
            "SELECT * FROM v_student_recommendations WHERE student_id = %s ORDER BY best_tag_rank, course_code",
            (student_id,),
        )
    return await cur.fetchall()


async def _load_student_view(cur, sid: int, tag_id: int | None = None, cycle_id: int | None = None) -> dict:
    await cur.execute("SELECT * FROM students WHERE student_id = %s", (sid,))
    student = await cur.fetchone()
    await cur.execute("SELECT * FROM portal_tags ORDER BY tag_name")
    tags = await cur.fetchall()
    await cur.execute(
        "SELECT tag_id, preference_rank FROM portal_student_tag_preferences "
        "WHERE student_id = %s ORDER BY preference_rank",
        (sid,),
    )
    selected_tags = {row["tag_id"]: row["preference_rank"] for row in await cur.fetchall()}
    recommendations = await _fetch_recommendations(cur, sid, tag_id)
    dash = await allocator.dashboard(cur, student_id=sid, cycle_id=cycle_id)
    choices_map = {row["course_id"]: row["preference_rank"] for row in dash["choices"]}
    return {
        "student": student,
        "tags": tags,
        "selected_tags": selected_tags,
        "active_tag_id": tag_id,
        "recommendations": recommendations,
        "cycle": dash["cycle"],
        "cycles": dash["cycles"],
        "cycle_courses": dash["courses"],
        "choices_map": choices_map,
        "can_edit": dash["can_edit"],
        "eligible": dash["eligible"],
        "submitted_at": dash["submitted_at"],
        "result": dash["result"],
    }


@app.get("/student", response_class=HTMLResponse)
async def student_dashboard(
    request: Request,
    tag_id: int | None = Query(None),
    cycle_id: int | None = Query(None),
    msg: str | None = None,
    err: str | None = None,
    user: dict = Depends(auth.require_role("student")),
):
    try:
        async with db.transaction() as cur:
            ctx = await _load_student_view(cur, user["student_id"], tag_id=tag_id, cycle_id=cycle_id)
    except ValueError as exc:
        return _redirect_with_msg("/student", err=str(exc))

    return TEMPLATES.TemplateResponse(request, "student.html", {
        "user": user,
        "msg": msg,
        "err": err,
        **ctx,
    })


@app.get("/api/me")
async def api_me(
    cycle_id: int | None = Query(None),
    user: dict = Depends(auth.require_role("student", "teacher", "god")),
):
    """JSON representation of the signed-in user's dashboard."""
    if user["role"] != "student":
        return JSONResponse(jsonable_encoder({
            "role": user["role"],
            "username": user["username"],
        }))
    async with db.transaction() as cur:
        ctx = await _load_student_view(cur, user["student_id"], cycle_id=cycle_id)
    return JSONResponse(jsonable_encoder(ctx))


@app.get("/student/recommendations", response_class=HTMLResponse)
async def student_recommendations_partial(
    tag_id: int | None = Query(None),
    user: dict = Depends(auth.require_role("student")),
):
    """HTMX partial returning filtered recommendations from v_student_recommendations."""
    async with db.transaction() as cur:
        recommendations = await _fetch_recommendations(cur, user["student_id"], tag_id)
    if not recommendations:
        return HTMLResponse("<p><em>No matching eligible courses for your selected tags and CGPA.</em></p>")
    rows = "".join(
        f"<tr><td class='mono'>{r['course_code']}</td><td>{r['course_name']}</td>"
        f"<td>{r['min_cgpa_required']}</td><td>{r['capacity']}</td>"
        f"<td>{r['matched_tags']}</td></tr>"
        for r in recommendations
    )
    return HTMLResponse(
        "<table><thead><tr><th>Code</th><th>Course</th><th>Min CGPA</th>"
        "<th>Capacity</th><th>Matched Tags</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


@app.post("/student/tags")
async def student_save_tags(
    request: Request,
    user: dict = Depends(auth.require_role("student")),
):
    form = await request.form()
    auth.verify_csrf(user, str(form.get("csrf", "")))

    # Support explicit ranks via tag_rank_<tag_id> (blank = unselected), or fallback to tag_ids
    ranked_tags: list[tuple[int, int]] = []
    for key, val in form.items():
        if key.startswith("tag_rank_") and str(val).strip():
            try:
                tid = int(key.removeprefix("tag_rank_"))
                rank = int(str(val).strip())
                if rank <= 0:
                    raise ValueError
            except ValueError:
                return _redirect_with_msg("/student", err="Tag ranks must be positive integers.")
            ranked_tags.append((rank, tid))

    if ranked_tags:
        ranks = [r for r, _ in ranked_tags]
        if len(ranks) != len(set(ranks)):
            return _redirect_with_msg("/student", err="Each selected interest tag must have a unique rank.")
        ordered_tag_ids = [tid for _, tid in sorted(ranked_tags)]
    else:
        ordered_tag_ids = [int(v) for v in form.getlist("tag_ids") if str(v).isdigit()]

    sid = user["student_id"]
    async with db.transaction() as cur:
        await cur.execute("DELETE FROM portal_student_tag_preferences WHERE student_id = %s", (sid,))
        if ordered_tag_ids:
            await cur.executemany(
                "INSERT INTO portal_student_tag_preferences (student_id, tag_id, preference_rank) VALUES (%s, %s, %s)",
                [(sid, tid, rank) for rank, tid in enumerate(ordered_tag_ids, start=1)],
            )
    return _redirect_with_msg("/student", msg="Interest tags updated.")


@app.post("/student/preferences")
async def student_submit_preferences(
    request: Request,
    user: dict = Depends(auth.require_role("student")),
):
    form = await request.form()
    auth.verify_csrf(user, str(form.get("csrf", "")))
    try:
        cycle_id = int(form.get("cycle_id", "0"))
    except ValueError:
        return _redirect_with_msg("/student", err="Invalid cycle.")

    ranked_pairs: list[tuple[int, int]] = []
    for key, val in form.items():
        if key.startswith("rank_"):
            try:
                cid = int(key.removeprefix("rank_"))
                rank = int(val)
            except ValueError:
                return _redirect_with_msg("/student", err="All course ranks must be integers.")
            ranked_pairs.append((rank, cid))

    if not ranked_pairs:
        return _redirect_with_msg("/student", err="Rank every offered course.")

    ranks = [r for r, _ in ranked_pairs]
    if sorted(ranks) != list(range(1, len(ranked_pairs) + 1)):
        return _redirect_with_msg("/student", err="Ranks must be unique 1..N without gaps.")

    ordered_course_ids = [cid for _, cid in sorted(ranked_pairs)]
    try:
        async with db.transaction() as cur:
            await allocator.submit_choices(cur, cycle_id, user["student_id"], ordered_course_ids)
    except ValueError as exc:
        return _redirect_with_msg("/student", err=str(exc))
    return _redirect_with_msg("/student", msg="Course preferences submitted.")


# ---------------- TEACHER MODE (Also accessible by God) ----------------

async def _load_teacher_view(cur, search: str = "", cycle_id: int | None = None) -> dict:
    await cur.execute("SELECT COUNT(*) AS total FROM students")
    total_students = (await cur.fetchone())["total"]
    if search:
        like = f"%{search}%"
        await cur.execute(
            "SELECT * FROM v_teacher_students "
            "WHERE name LIKE %s OR usn LIKE %s OR sr LIKE %s OR department LIKE %s "
            "ORDER BY student_id DESC LIMIT 50",
            (like, like, like, like),
        )
    else:
        await cur.execute("SELECT * FROM v_teacher_students ORDER BY student_id DESC LIMIT 50")
    students = await cur.fetchall()

    await cur.execute(
        """
        SELECT c.*, COALESCE(pce.min_cgpa_required, 0.00) AS min_cgpa_required,
               GROUP_CONCAT(t.tag_name ORDER BY t.tag_name SEPARATOR ', ') AS tag_names,
               GROUP_CONCAT(t.tag_id ORDER BY t.tag_id SEPARATOR ',') AS tag_ids_csv
        FROM courses c
        LEFT JOIN portal_course_eligibility pce ON pce.course_id = c.course_id
        LEFT JOIN portal_course_tag_map ctm ON ctm.course_id = c.course_id
        LEFT JOIN portal_tags t ON t.tag_id = ctm.tag_id
        GROUP BY c.course_id, c.course_code, c.course_name, c.description, c.capacity, pce.min_cgpa_required
        ORDER BY c.course_code
        """
    )
    courses = list(await cur.fetchall())
    for c in courses:
        c["tag_id_list"] = [int(x) for x in c["tag_ids_csv"].split(",")] if c["tag_ids_csv"] else []

    await cur.execute("SELECT * FROM portal_tags ORDER BY tag_name")
    tags = await cur.fetchall()
    dash = await allocator.dashboard(cur, cycle_id=cycle_id)

    return {
        "students": students,
        "total_students": total_students,
        "q": search,
        "courses": courses,
        "tags": tags,
        "dash": dash,
        "cycles": dash["cycles"],
        "cycle": dash["cycle"],
        "stats": dash["stats"],
        "cycle_courses": dash["courses"],
        "outstanding": dash["outstanding"],
        "latest_allocations": dash["results"],
    }


@app.get("/teacher", response_class=HTMLResponse)
async def teacher_dashboard(
    request: Request,
    q: str = Query(""),
    cycle_id: int | None = Query(None),
    msg: str | None = None,
    err: str | None = None,
    user: dict = Depends(auth.require_role("teacher", "god")),
):
    try:
        async with db.transaction() as cur:
            ctx = await _load_teacher_view(cur, search=q.strip(), cycle_id=cycle_id)
    except ValueError as exc:
        return _redirect_with_msg("/teacher", err=str(exc))
    return TEMPLATES.TemplateResponse(request, "teacher.html", {
        "user": user,
        "msg": msg,
        "err": err,
        **ctx,
    })


@app.get("/api/teacher/dashboard")
async def api_teacher_dashboard(
    cycle_id: int | None = Query(None),
    user: dict = Depends(auth.require_role("teacher", "god")),
):
    """JSON cycle analytics, estimates, and allocations for teacher/god."""
    async with db.transaction() as cur:
        dash = await allocator.dashboard(cur, cycle_id=cycle_id)
    return JSONResponse(jsonable_encoder(dash))


@app.post("/teacher/students")
async def teacher_save_student(
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
    student_id: str = Form(""),
    name: str = Form(...),
    usn: str = Form(""),
    sr: str = Form(""),
    cgpa: Decimal = Form(...),
    department: str = Form(...),
    semester: str = Form(...),
    password: str = Form(""),
):
    """Add or update a verified student (supports USN/SR) and optionally set login password."""
    auth.verify_csrf(user, csrf)
    usn_val = usn.strip().upper() or None
    sr_val = sr.strip().upper() or None
    if not (usn_val or sr_val):
        return _redirect_with_msg("/teacher", err="Provide at least a USN or SR number.")
    sid = int(student_id) if student_id.strip().isdigit() else 0
    try:
        async with db.transaction() as cur:
            if sid:
                await cur.execute(
                    "UPDATE students SET name=%s, usn=%s, sr=%s, cgpa=%s, department=%s, semester=%s "
                    "WHERE student_id=%s",
                    (name.strip(), usn_val, sr_val, cgpa, department.strip(), semester.strip(), sid),
                )
            else:
                await cur.execute(
                    "INSERT INTO students (name, usn, sr, cgpa, department, semester, cgpa_verified) "
                    "VALUES (%s, %s, %s, %s, %s, %s, TRUE)",
                    (name.strip(), usn_val, sr_val, cgpa, department.strip(), semester.strip()),
                )
                sid = cur.lastrowid
            if password.strip():
                pw_hash = auth.hash_password(password.strip())
                await cur.execute(
                    "INSERT INTO accounts (role, student_id, password_hash) VALUES ('student', %s, %s) "
                    "ON DUPLICATE KEY UPDATE password_hash = VALUES(password_hash), is_active = TRUE",
                    (sid, pw_hash),
                )
    except Exception:
        return _redirect_with_msg("/teacher", err="Could not save student (duplicate USN/SR or invalid data).")
    return _redirect_with_msg("/teacher", msg="Student record saved.")


@app.post("/teacher/students/{student_id}/account")
async def teacher_provision_student_login(
    student_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
    password: str = Form(...),
):
    """Create or reset a login password for an existing student."""
    auth.verify_csrf(user, csrf)
    if not password.strip():
        return _redirect_with_msg("/teacher", err="Password cannot be empty.")
    async with db.transaction() as cur:
        await cur.execute("SELECT student_id FROM students WHERE student_id = %s", (student_id,))
        if not await cur.fetchone():
            return _redirect_with_msg("/teacher", err="Student not found.")
        await cur.execute(
            "INSERT INTO accounts (role, student_id, password_hash) VALUES ('student', %s, %s) "
            "ON DUPLICATE KEY UPDATE password_hash = VALUES(password_hash), is_active = TRUE",
            (student_id, auth.hash_password(password.strip())),
        )
    return _redirect_with_msg("/teacher", msg="Student login password saved.")


@app.post("/teacher/students/{student_id}/verify")
async def teacher_verify_student(
    student_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
):
    """Approve a self-registered student's CGPA so they are eligible for future cycles."""
    auth.verify_csrf(user, csrf)
    async with db.transaction() as cur:
        await cur.execute("UPDATE students SET cgpa_verified = TRUE WHERE student_id = %s", (student_id,))
    return _redirect_with_msg("/teacher", msg="Student CGPA verified.")


@app.post("/teacher/students/{student_id}/cgpa")
async def teacher_quick_tune_cgpa(
    student_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
    delta: Decimal = Form(...),
):
    """Inline CGPA quick-tuning (+/- 0.1) for live viva demos."""
    auth.verify_csrf(user, csrf)
    if delta not in {Decimal("0.1"), Decimal("-0.1")}:
        return _redirect_with_msg("/teacher", err="Invalid CGPA adjustment.")
    async with db.transaction() as cur:
        await cur.execute(
            "UPDATE students SET cgpa = LEAST(10.00, GREATEST(0.00, cgpa + %s)) WHERE student_id = %s",
            (delta, student_id),
        )
    return _redirect_with_msg("/teacher", msg="Student CGPA updated.")


@app.post("/teacher/students/{student_id}/delete")
async def teacher_delete_student(
    student_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
):
    """Delete a student to demonstrate ON DELETE CASCADE referential integrity."""
    auth.verify_csrf(user, csrf)
    async with db.transaction() as cur:
        await cur.execute("DELETE FROM students WHERE student_id = %s", (student_id,))
    return _redirect_with_msg("/teacher", msg="Student deleted (cascaded to linked account and tag preferences).")


@app.get("/teacher/courses/{course_id}/roster", response_class=HTMLResponse)
async def teacher_course_roster(
    course_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
):
    """HTMX partial showing course description, tags, and allotted students in latest cycle."""
    async with db.transaction() as cur:
        await cur.execute(
            """
            SELECT c.*, COALESCE(pce.min_cgpa_required, 0.00) AS min_cgpa_required,
                   GROUP_CONCAT(t.tag_name ORDER BY t.tag_name SEPARATOR ', ') AS tag_names
            FROM courses c
            LEFT JOIN portal_course_eligibility pce ON pce.course_id = c.course_id
            LEFT JOIN portal_course_tag_map ctm ON ctm.course_id = c.course_id
            LEFT JOIN portal_tags t ON t.tag_id = ctm.tag_id
            WHERE c.course_id = %s
            GROUP BY c.course_id, c.course_code, c.course_name, c.description, c.capacity, pce.min_cgpa_required
            """,
            (course_id,),
        )
        course = await cur.fetchone()
        if not course:
            return HTMLResponse("<p><em>Course not found.</em></p>")

        await cur.execute("SELECT cycle_id, status FROM cycles ORDER BY cycle_id DESC LIMIT 1")
        latest_cycle = await cur.fetchone()
        enrolled = []
        if latest_cycle:
            await cur.execute(
                """
                SELECT s.usn, s.sr, s.name, s.cgpa, r.preference_rank
                FROM cycle_results r
                JOIN cycle_students s ON s.cycle_id = r.cycle_id AND s.student_id = r.student_id
                WHERE r.cycle_id = %s AND r.course_id = %s AND r.status = 'ALLOTTED'
                ORDER BY s.cgpa DESC, s.tie_draw ASC
                """,
                (latest_cycle["cycle_id"], course_id),
            )
            enrolled = await cur.fetchall()

    tags_html = course["tag_names"] or "None"
    if enrolled:
        rows = "".join(
            f"<tr><td class='mono'>{e['usn'] or e['sr']}</td><td>{e['name']}</td>"
            f"<td>{e['cgpa']}</td><td>#{e['preference_rank']}</td></tr>"
            for e in enrolled
        )
        roster_html = (
            f"<table><thead><tr><th>USN</th><th>Name</th><th>CGPA</th><th>Pref</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
        )
    else:
        roster_html = "<p><small><em>No allotted students in the latest cycle yet.</em></small></p>"

    return HTMLResponse(
        f"<p><strong>Description:</strong> {course['description']}<br/>"
        f"<strong>Matched Tags:</strong> {tags_html}</p>{roster_html}"
    )


@app.post("/teacher/demo/dataset")
async def teacher_switch_dataset(
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
    dataset: str = Form(...),
):
    """One-click dataset switcher for 10, 100, or 8 benchmark students."""
    auth.verify_csrf(user, csrf)
    try:
        async with db.transaction() as cur:
            message = await datasets.switch_dataset(cur, dataset)
        await auth.seed_default_student_accounts()
    except ValueError as exc:
        return _redirect_with_msg("/teacher", err=str(exc))
    return _redirect_with_msg("/teacher", msg=message)


@app.post("/teacher/demo/test-trigger", response_class=HTMLResponse)
async def teacher_test_trigger(
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
):
    """Intentionally fire trg_cycle_result_capacity inside a rolled-back transaction."""
    auth.verify_csrf(user, csrf)
    try:
        async with db.transaction() as cur:
            await cur.execute(
                "INSERT INTO cycles (opened_at, deadline, status) "
                "VALUES (UTC_TIMESTAMP(6) - INTERVAL 2 HOUR, UTC_TIMESTAMP(6) - INTERVAL 1 HOUR, 'finalized')"
            )
            cid = cur.lastrowid
            await cur.executemany(
                "INSERT INTO cycle_students (cycle_id, student_id, name, usn, cgpa, department, semester, tie_draw) "
                "VALUES (%s, %s, %s, %s, %s, 'CSE', 'V', %s)",
                [(cid, 90001, "Trigger Test A", "TRIG-001", "9.50", 1),
                 (cid, 90002, "Trigger Test B", "TRIG-002", "9.00", 2)],
            )
            await cur.execute(
                "INSERT INTO cycle_courses (cycle_id, course_id, course_code, course_name, description, capacity) "
                "VALUES (%s, 90001, 'TRIG101', 'Capacity Guard Test', 'Test', 1)",
                (cid,),
            )
            await cur.execute(
                "INSERT INTO cycle_results (cycle_id, student_id, course_id, preference_rank, status, explanation) "
                "VALUES (%s, 90001, 90001, 1, 'ALLOTTED', 'First seat succeeds')",
                (cid,),
            )
            try:
                await cur.execute(
                    "INSERT INTO cycle_results (cycle_id, student_id, course_id, preference_rank, status, explanation) "
                    "VALUES (%s, 90002, 90001, 1, 'ALLOTTED', 'Second seat exceeds capacity=1')",
                    (cid,),
                )
            except Exception as exc:
                # Roll back the temporary test rows and surface the exact MySQL SQLSTATE error
                await cur.connection.rollback()
                return HTMLResponse(
                    f"<div class='flash-err'><strong>Trigger Fired!</strong> "
                    f"<code>{exc}</code><br/>"
                    "<small><code>trg_cycle_result_capacity</code> blocked the 2nd ALLOTTED insert into a capacity=1 course; "
                    "temporary test rows were rolled back.</small></div>"
                )
            await cur.connection.rollback()
    except Exception as exc:
        return HTMLResponse(f"<div class='flash-err'>Trigger test error: <code>{exc}</code></div>")
    return HTMLResponse("<div class='flash-ok'>Trigger did not fire (unexpected).</div>")


@app.post("/teacher/courses")
async def teacher_save_course(
    request: Request,
    user: dict = Depends(auth.require_role("teacher", "god")),
):
    form = await request.form()
    auth.verify_csrf(user, str(form.get("csrf", "")))
    try:
        cid_raw = str(form.get("course_id", "")).strip()
        cid = int(cid_raw) if cid_raw.isdigit() else 0
        course_code = str(form.get("course_code", "")).strip().upper()
        course_name = str(form.get("course_name", "")).strip()
        description = str(form.get("description", "")).strip()
        capacity = int(form.get("capacity", "0"))
        min_cgpa = Decimal(str(form.get("min_cgpa_required", "0.00")))
        tag_ids = [int(t) for t in form.getlist("tag_ids") if str(t).isdigit()]
        if not course_code or not course_name or not description or capacity <= 0:
            raise ValueError("Check course fields.")
        async with db.transaction() as cur:
            if cid:
                await cur.execute(
                    "UPDATE courses SET course_code=%s, course_name=%s, description=%s, capacity=%s "
                    "WHERE course_id=%s",
                    (course_code, course_name, description, capacity, cid),
                )
            else:
                await cur.execute(
                    "INSERT INTO courses (course_code, course_name, description, capacity) "
                    "VALUES (%s, %s, %s, %s)",
                    (course_code, course_name, description, capacity),
                )
                cid = cur.lastrowid
            await cur.execute(
                "INSERT INTO portal_course_eligibility (course_id, min_cgpa_required) VALUES (%s, %s) "
                "ON DUPLICATE KEY UPDATE min_cgpa_required = VALUES(min_cgpa_required)",
                (cid, min_cgpa),
            )
            await cur.execute("DELETE FROM portal_course_tag_map WHERE course_id = %s", (cid,))
            if tag_ids:
                await cur.executemany(
                    "INSERT INTO portal_course_tag_map (course_id, tag_id) VALUES (%s, %s)",
                    [(cid, tid) for tid in sorted(set(tag_ids))],
                )
    except Exception as exc:
        return _redirect_with_msg("/teacher", err=f"Could not save course: {exc}")
    return _redirect_with_msg("/teacher", msg="Course saved.")


@app.post("/teacher/cycles/open")
async def teacher_open_cycle(
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
    deadline_ist: str = Form(...),
):
    auth.verify_csrf(user, csrf)
    try:
        deadline_utc = _parse_ist_deadline(deadline_ist)
        async with db.transaction() as cur:
            await allocator.open_cycle(cur, deadline_utc)
    except ValueError as exc:
        return _redirect_with_msg("/teacher", err=str(exc))
    return _redirect_with_msg("/teacher", msg="Cycle opened.")


@app.post("/teacher/cycles/{cycle_id}/deadline")
async def teacher_update_deadline(
    cycle_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
    deadline_ist: str = Form(...),
):
    auth.verify_csrf(user, csrf)
    try:
        deadline_utc = _parse_ist_deadline(deadline_ist)
        async with db.transaction() as cur:
            await allocator.update_deadline(cur, cycle_id, deadline_utc)
    except ValueError as exc:
        return _redirect_with_msg("/teacher", err=str(exc))
    return _redirect_with_msg("/teacher", msg="Cycle deadline updated.")


@app.post("/teacher/cycles/{cycle_id}/finalize")
async def teacher_finalize_cycle(
    cycle_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
):
    auth.verify_csrf(user, csrf)
    try:
        async with db.transaction() as cur:
            await allocator.finalize_cycle(cur, cycle_id)
    except ValueError as exc:
        return _redirect_with_msg("/teacher", err=str(exc))
    return _redirect_with_msg("/teacher", msg="Cycle finalized.")


@app.post("/teacher/cycles/{cycle_id}/delete")
async def teacher_delete_cycle(
    cycle_id: int,
    user: dict = Depends(auth.require_role("teacher", "god")),
    csrf: str = Form(...),
    confirmation: str = Form(""),
):
    auth.verify_csrf(user, csrf)
    if confirmation != "yes":
        return _redirect_with_msg("/teacher", err="Confirm deletion before removing a cycle.")
    try:
        async with db.transaction() as cur:
            await allocator.delete_cycle(cur, cycle_id)
    except ValueError as exc:
        return _redirect_with_msg("/teacher", err=str(exc))
    return _redirect_with_msg("/teacher", msg="Cycle deleted.")


# ---------------- GOD MODE & SCOPED DB VIEWERS ----------------

@app.post("/god/teachers")
async def god_add_teacher(
    user: dict = Depends(auth.require_role("god")),
    csrf: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
):
    auth.verify_csrf(user, csrf)
    if not username.strip() or not password.strip():
        return _redirect_with_msg("/god", err="Username and password are required.")
    try:
        async with db.transaction() as cur:
            await cur.execute(
                "INSERT INTO accounts (role, username, password_hash) VALUES ('teacher', %s, %s)",
                (username.strip(), auth.hash_password(password)),
            )
    except Exception:
        return _redirect_with_msg("/god", err="Teacher username already exists.")
    return _redirect_with_msg("/god", msg="Teacher account created.")


async def _render_db_viewer(
    request: Request,
    user: dict,
    allowed_tables: list[str],
    table: str | None,
    page: int,
    base_path: str,
    msg: str | None = None,
    err: str | None = None,
):
    selected = table if table in allowed_tables else (allowed_tables[0] if allowed_tables else None)
    rows, columns = [], []
    if selected:
        offset = max(0, page - 1) * 50
        async with db.transaction() as cur:
            await cur.execute(f"SELECT * FROM `{selected}` LIMIT 50 OFFSET %s", (offset,))
            raw_rows = await cur.fetchall()
            if raw_rows:
                columns = list(raw_rows[0].keys())
                rows = [
                    {k: ("••••••••" if k in MASKED_COLUMNS else v) for k, v in r.items()}
                    for r in raw_rows
                ]
    return TEMPLATES.TemplateResponse(request, "db_viewer.html", {
        "user": user,
        "tables": allowed_tables,
        "selected": selected,
        "columns": columns,
        "rows": rows,
        "page": page,
        "base_path": base_path,
        "msg": msg,
        "err": err,
    })


@app.get("/god", response_class=HTMLResponse)
async def god_db_viewer(
    request: Request,
    table: str | None = Query(None),
    page: int = Query(1, ge=1),
    msg: str | None = None,
    err: str | None = None,
    user: dict = Depends(auth.require_role("god")),
):
    """God Mode: inspect every table & view in the MySQL database."""
    async with db.transaction() as cur:
        await cur.execute(
            "SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES "
            "WHERE TABLE_SCHEMA = DATABASE() ORDER BY TABLE_TYPE, TABLE_NAME"
        )
        all_tables = [r["TABLE_NAME"] for r in await cur.fetchall()]
    return await _render_db_viewer(request, user, all_tables, table, page, "/god", msg=msg, err=err)


@app.get("/teacher/db", response_class=HTMLResponse)
async def teacher_db_viewer(
    request: Request,
    table: str | None = Query(None),
    page: int = Query(1, ge=1),
    user: dict = Depends(auth.require_role("teacher", "god")),
):
    """Teacher Mode: inspect only approved academic views/tables."""
    return await _render_db_viewer(request, user, list(TEACHER_ALLOWED_VIEWS), table, page, "/teacher/db")
