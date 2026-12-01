"""Fixed minimal cut-off allocation engine and cycle lifecycle."""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from secrets import SystemRandom


def allocate(roster: list[dict], courses: list[dict], rankings: dict[int, list[int]]):
    """Merit-first allocation with eligibility floors and accurate minimal cut-offs."""
    seats = {c["course_id"]: int(c["capacity"]) for c in courses}
    min_req = {c["course_id"]: Decimal(str(c["min_cgpa_required"])) for c in courses}
    codes = {c["course_id"]: c["course_code"] for c in courses}
    last_admitted = dict.fromkeys(seats)
    awards = []

    for s in sorted(roster, key=lambda x: (-Decimal(str(x["cgpa"])), x["tie_draw"])):
        sid = s["student_id"]
        cgpa = Decimal(str(s["cgpa"]))
        ranking = rankings.get(sid, [])

        assigned = False
        skipped_full, skipped_floor = [], []
        for rank, cid in enumerate(ranking, start=1):
            if cid not in seats:
                continue
            if cgpa < min_req[cid]:
                skipped_floor.append(codes[cid])
                continue
            if seats[cid] <= 0:
                skipped_full.append(codes[cid])
                continue

            seats[cid] -= 1
            last_admitted[cid] = cgpa
            reasons = []
            if skipped_floor:
                reasons.append(f"Below CGPA floor for {', '.join(skipped_floor)}.")
            if skipped_full:
                reasons.append(f"Higher choices ({', '.join(skipped_full)}) were full.")
            reasons.append(f"Assigned {codes[cid]} (preference #{rank}).")
            awards.append({
                "student_id": sid,
                "course_id": cid,
                "preference_rank": rank,
                "status": "ALLOTTED",
                "explanation": " ".join(reasons),
            })
            assigned = True
            break

        if not assigned:
            awards.append({
                "student_id": sid,
                "course_id": None,
                "preference_rank": None,
                "status": "UNALLOTTED",
                "explanation": "No ranked course had both an eligible CGPA floor and an open seat.",
            })

    # Minimal cut-off:
    # - Full course: CGPA of the last (lowest-CGPA) admitted student
    # - Unfilled course: course's min_cgpa_required floor
    cutoffs = {
        cid: (last_admitted[cid] if seats[cid] == 0 else min_req[cid])
        for cid in seats
    }
    return awards, cutoffs


async def open_cycle(cur, deadline_utc: datetime) -> int:
    """Open a new allocation cycle, freezing verified students, courses, and tie draw."""
    await cur.execute("SELECT cycle_id FROM cycles WHERE active_slot = 1 FOR UPDATE")
    if await cur.fetchone():
        raise ValueError("Finalize the active cycle before opening a new one.")

    await cur.execute("SELECT UTC_TIMESTAMP(6) AS now")
    now = (await cur.fetchone())["now"]
    if deadline_utc <= now:
        raise ValueError("Deadline must be in the future.")

    await cur.execute(
        "SELECT student_id, name, usn, sr, cgpa, department, semester "
        "FROM students WHERE cgpa_verified = TRUE ORDER BY student_id FOR UPDATE"
    )
    roster = list(await cur.fetchall())
    await cur.execute(
        "SELECT c.course_id, c.course_code, c.course_name, c.description, c.capacity, "
        "COALESCE(pce.min_cgpa_required, 0.00) AS min_cgpa_required "
        "FROM courses c "
        "LEFT JOIN portal_course_eligibility pce ON pce.course_id = c.course_id "
        "ORDER BY c.course_id FOR UPDATE"
    )
    courses = list(await cur.fetchall())
    if not roster or not courses:
        raise ValueError("Need at least one verified student and one course.")

    await cur.execute(
        "INSERT INTO cycles (opened_at, deadline, status) VALUES (%s, %s, 'open')",
        (now, deadline_utc),
    )
    cid = cur.lastrowid

    SystemRandom().shuffle(roster)
    await cur.executemany(
        """
        INSERT INTO cycle_students
            (cycle_id, student_id, name, usn, sr, cgpa, department, semester, tie_draw)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        [
            (cid, s["student_id"], s["name"], s["usn"], s["sr"],
             s["cgpa"], s["department"], s["semester"], idx)
            for idx, s in enumerate(roster, start=1)
        ],
    )
    await cur.executemany(
        """
        INSERT INTO cycle_courses
            (cycle_id, course_id, course_code, course_name, description, capacity, min_cgpa_required)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        [
            (cid, c["course_id"], c["course_code"], c["course_name"],
             c["description"], c["capacity"], c["min_cgpa_required"])
            for c in courses
        ],
    )
    return cid


async def update_deadline(cur, cycle_id: int, deadline_utc: datetime):
    """Update the deadline of an open cycle to a future UTC timestamp."""
    await cur.execute("SELECT * FROM cycles WHERE cycle_id = %s FOR UPDATE", (cycle_id,))
    cycle = await cur.fetchone()
    if not cycle:
        raise ValueError("Unknown cycle.")
    if cycle["status"] != "open":
        raise ValueError("Only an open cycle deadline can be updated.")
    await cur.execute("SELECT UTC_TIMESTAMP(6) AS now")
    now = (await cur.fetchone())["now"]
    if deadline_utc <= now:
        raise ValueError("Deadline must be in the future.")
    await cur.execute("UPDATE cycles SET deadline = %s WHERE cycle_id = %s", (deadline_utc, cycle_id))


async def submit_choices(cur, cycle_id: int, student_id: int, course_ids: list[int]):
    """Validate and record a student's complete preference ranking for an open cycle."""
    await cur.execute("SELECT * FROM cycles WHERE cycle_id = %s FOR UPDATE", (cycle_id,))
    cycle = await cur.fetchone()
    if not cycle:
        raise ValueError("Unknown cycle.")
    await cur.execute("SELECT UTC_TIMESTAMP(6) AS now")
    now = (await cur.fetchone())["now"]
    if cycle["status"] != "open" or now >= cycle["deadline"]:
        raise ValueError("The preference submission window is closed.")

    await cur.execute(
        "SELECT student_id FROM cycle_students WHERE cycle_id = %s AND student_id = %s FOR UPDATE",
        (cycle_id, student_id),
    )
    if not await cur.fetchone():
        raise ValueError("You are not enrolled in this cycle (ensure your CGPA is verified).")

    await cur.execute("SELECT course_id FROM cycle_courses WHERE cycle_id = %s", (cycle_id,))
    offered = {row["course_id"] for row in await cur.fetchall()}
    if len(course_ids) != len(offered) or set(course_ids) != offered:
        raise ValueError("Rank every offered course exactly once.")

    await cur.execute(
        "DELETE FROM cycle_choices WHERE cycle_id = %s AND student_id = %s",
        (cycle_id, student_id),
    )
    await cur.executemany(
        "INSERT INTO cycle_choices (cycle_id, student_id, course_id, preference_rank) VALUES (%s, %s, %s, %s)",
        [(cycle_id, student_id, cid, rank) for rank, cid in enumerate(course_ids, start=1)],
    )
    await cur.execute(
        "UPDATE cycle_students SET submitted_at = %s WHERE cycle_id = %s AND student_id = %s",
        (now, cycle_id, student_id),
    )


async def finalize_cycle(cur, cycle_id: int):
    """Finalize an open cycle after its deadline, persisting results and cut-offs."""
    await cur.execute("SELECT * FROM cycles WHERE cycle_id = %s FOR UPDATE", (cycle_id,))
    cycle = await cur.fetchone()
    if not cycle:
        raise ValueError("Unknown cycle.")
    if cycle["status"] == "finalized":
        return

    await cur.execute("SELECT UTC_TIMESTAMP(6) AS now")
    now = (await cur.fetchone())["now"]
    if now < cycle["deadline"]:
        raise ValueError("Cannot finalize before the deadline.")

    await cur.execute("SELECT * FROM cycle_students WHERE cycle_id = %s FOR UPDATE", (cycle_id,))
    roster = await cur.fetchall()
    await cur.execute("SELECT * FROM cycle_courses WHERE cycle_id = %s FOR UPDATE", (cycle_id,))
    courses = await cur.fetchall()
    await cur.execute(
        "SELECT student_id, course_id FROM cycle_choices "
        "WHERE cycle_id = %s ORDER BY student_id, preference_rank FOR UPDATE",
        (cycle_id,),
    )
    rankings = defaultdict(list)
    for row in await cur.fetchall():
        rankings[row["student_id"]].append(row["course_id"])

    awards, cutoffs = allocate(roster, courses, rankings)
    await cur.executemany(
        """
        INSERT INTO cycle_results
            (cycle_id, student_id, course_id, preference_rank, status, explanation)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        [
            (cycle_id, a["student_id"], a["course_id"], a["preference_rank"],
             a["status"], a["explanation"])
            for a in awards
        ],
    )
    await cur.executemany(
        "UPDATE cycle_courses SET final_cutoff = %s WHERE cycle_id = %s AND course_id = %s",
        [(cutoff, cycle_id, cid) for cid, cutoff in cutoffs.items()],
    )
    await cur.execute(
        "UPDATE cycles SET status = 'finalized', finalized_at = %s WHERE cycle_id = %s",
        (now, cycle_id),
    )


async def delete_cycle(cur, cycle_id: int):
    """Delete a cycle and all its snapshot rows."""
    await cur.execute("SELECT cycle_id FROM cycles WHERE cycle_id = %s FOR UPDATE", (cycle_id,))
    if not await cur.fetchone():
        raise ValueError("Unknown cycle.")
    for table in ("cycle_results", "cycle_choices", "cycle_students", "cycle_courses"):
        await cur.execute(f"DELETE FROM {table} WHERE cycle_id = %s", (cycle_id,))
    await cur.execute("DELETE FROM cycles WHERE cycle_id = %s", (cycle_id,))
    return cycle_id


async def _inputs(cur, cid: int):
    await cur.execute("SELECT * FROM cycle_students WHERE cycle_id = %s ORDER BY student_id", (cid,))
    roster = list(await cur.fetchall())
    await cur.execute("SELECT * FROM cycle_courses WHERE cycle_id = %s ORDER BY course_code", (cid,))
    courses = list(await cur.fetchall())
    await cur.execute(
        "SELECT student_id, course_id FROM cycle_choices "
        "WHERE cycle_id = %s ORDER BY student_id, preference_rank",
        (cid,),
    )
    rankings = defaultdict(list)
    for row in await cur.fetchall():
        rankings[row["student_id"]].append(row["course_id"])
    return roster, courses, rankings


async def _student_dashboard(cur, data: dict, student_id: int) -> dict:
    cid = data["cycle"]["cycle_id"]
    await cur.execute(
        "SELECT * FROM cycle_courses WHERE cycle_id = %s ORDER BY course_code",
        (cid,),
    )
    data["courses"] = list(await cur.fetchall())
    await cur.execute(
        "SELECT * FROM cycle_students WHERE cycle_id = %s AND student_id = %s",
        (cid, student_id),
    )
    student = await cur.fetchone()
    if not student:
        return data
    data["student"] = student
    data["eligible"] = True
    data["submitted_at"] = student["submitted_at"]
    data["can_edit"] = data["cycle"]["status"] == "open" and not data["cycle"]["expired"]

    await cur.execute(
        "SELECT cc.course_id, cc.course_code, cc.course_name, cc.description, cc.capacity, "
        "cc.min_cgpa_required, ch.preference_rank "
        "FROM cycle_choices ch "
        "JOIN cycle_courses cc ON cc.cycle_id = ch.cycle_id AND cc.course_id = ch.course_id "
        "WHERE ch.cycle_id = %s AND ch.student_id = %s ORDER BY ch.preference_rank",
        (cid, student_id),
    )
    data["choices"] = list(await cur.fetchall())

    if data["cycle"]["status"] == "finalized":
        await cur.execute(
            "SELECT r.*, c.course_code, c.course_name, c.final_cutoff "
            "FROM cycle_results r "
            "LEFT JOIN cycle_courses c ON c.cycle_id = r.cycle_id AND c.course_id = r.course_id "
            "WHERE r.cycle_id = %s AND r.student_id = %s",
            (cid, student_id),
        )
        data["result"] = await cur.fetchone()
    return data


async def dashboard(cur, student_id: int | None = None, cycle_id: int | None = None) -> dict:
    """Build cycle analytics, live cutoff estimates, and history for teacher or student."""
    await cur.execute("SELECT UTC_TIMESTAMP(6) AS now")
    now = (await cur.fetchone())["now"]

    query = "SELECT c.cycle_id, c.status, c.deadline, c.opened_at, c.finalized_at FROM cycles c"
    params = ()
    if student_id is not None:
        query += " JOIN cycle_students s ON c.cycle_id = s.cycle_id WHERE s.student_id = %s"
        params = (student_id,)
    await cur.execute(query + " ORDER BY c.cycle_id DESC", params)
    history = list(await cur.fetchall())
    for c in history:
        c["expired"] = c["deadline"] <= now

    cycle = next((c for c in history if cycle_id is None or c["cycle_id"] == cycle_id), None)
    if cycle_id is not None and not cycle:
        raise ValueError("Cycle is unavailable.")

    stats = {"roster_count": 0, "submitted_count": 0, "missing_count": 0, "total_capacity": 0}
    data: dict = {"cycle": cycle, "cycles": history, "courses": [], "as_of": now}
    if student_id is None:
        data.update({"stats": stats, "results": [], "outstanding": []})
    else:
        data.update({
            "student": None, "eligible": False, "can_edit": False,
            "choices": [], "submitted_at": None, "result": None,
        })

    if not cycle:
        return data
    if student_id is not None:
        return await _student_dashboard(cur, data, student_id)

    cid = cycle["cycle_id"]
    roster, courses, rankings = await _inputs(cur, cid)
    data["courses"] = courses
    by_course = {c["course_id"]: c for c in courses}
    by_student = {s["student_id"]: s for s in roster}
    submitted = [s for s in roster if s["submitted_at"] is not None]
    published = cycle["status"] == "finalized"
    stats.update({
        "roster_count": len(roster),
        "submitted_count": len(submitted),
        "missing_count": len(roster) - len(submitted),
        "total_capacity": sum(int(c["capacity"]) for c in courses),
    })
    data["outstanding"] = [s for s in roster if s["submitted_at"] is None]

    estimates: dict[int, Decimal] = {}
    previous: dict[int, dict] = {}
    if not published:
        _, estimates = allocate(submitted, courses, rankings)
        await cur.execute(
            "SELECT cc.course_id, cc.cycle_id, cc.final_cutoff "
            "FROM cycle_courses cc "
            "JOIN cycles c ON c.cycle_id = cc.cycle_id "
            "WHERE c.status = 'finalized' AND cc.cycle_id < %s "
            "ORDER BY cc.cycle_id DESC",
            (cid,),
        )
        for row in await cur.fetchall():
            previous.setdefault(row["course_id"], row)

    for c in courses:
        c.update({
            "allocated": 0,
            "first_choices": 0,
            "demand_by_rank": {},
            "estimated_cutoff": estimates.get(c["course_id"]),
            "previous": previous.get(c["course_id"]),
        })

    for ranking in rankings.values():
        for pos, course_id in enumerate(ranking, start=1):
            c = by_course.get(course_id)
            if not c:
                continue
            c["demand_by_rank"][pos] = c["demand_by_rank"].get(pos, 0) + 1
            if pos == 1:
                c["first_choices"] += 1

    if published:
        await cur.execute(
            "SELECT student_id, course_id, preference_rank, status, explanation "
            "FROM cycle_results WHERE cycle_id = %s",
            (cid,),
        )
        for award in await cur.fetchall():
            course = by_course.get(award["course_id"]) if award["course_id"] else None
            if course:
                course["allocated"] += 1
            student = by_student[award["student_id"]]
            data["results"].append({
                **student,
                **award,
                "course_code": course["course_code"] if course else None,
                "course_name": course["course_name"] if course else None,
                "final_cutoff": course["final_cutoff"] if course else None,
            })
        data["results"].sort(key=lambda s: (-Decimal(str(s["cgpa"])), s["tie_draw"]))

    return data
