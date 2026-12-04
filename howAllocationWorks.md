Here is the list of discrepancies and recommended updates:

---

### 1. Items to Modify

1. **Table Count in ER Diagram Subtitle (7 → 8)**
   - **Location:** [index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L772)
   - **Current:** `"7 BCNF / 3NF Relational Tables with 1..N Cardinality..."`
   - **Actual:** There are **8** tables in [schema.sql](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/sql/schema.sql) (matching Section 6 right below it, which lists 8 tables including `course_cutoffs`). Also note `courses` → `course_cutoffs` is `1 : 0..1` (not `1..N`).

2. **Embedded ER Diagram Image Is Outdated**
   - **Location:** [index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L781) (`/static/img/er_diagram.png`)
   - **Current:** Displays `courses.min_cgpa_required`, `allocations.status` as `'ALLOTTED'/'WAIT'/'REJ'`, and omits `course_cutoffs`.
   - **Actual:** `min_cgpa_required` and `REJECTED` were removed in [schema.sql](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/sql/schema.sql#L27-L40), `allocations.status` is `ENUM('ALLOTTED', 'WAITLISTED')`, and `course_cutoffs` is an 8th table.

3. **Primary Allocation Engine Description (`allocate_courses` vs `run_full_allocation_cycle`)**
   - **Location:** [index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L658-L676)
   - **Current:** Step 2 cites `allocate_courses(course_id)` and Section 2 states the engine uses `ROW_NUMBER() OVER (...)` across `(s.cgpa DESC, scp.preference_rank ASC, scp.submitted_at ASC, s.student_id ASC)`.
   - **Actual:** Both [web/app.py](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/app.py#L395) and [demo_queries.sql](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/sql/demo_queries.sql#L4) invoke **`run_full_allocation_cycle()`** (not `allocate_courses()`). In [schema.sql](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/sql/schema.sql#L261-L326), `run_full_allocation_cycle()` uses nested cursors: an outer student cursor ordered by `(s.cgpa DESC, COALESCE(p.first_submitted_at, '9999-12-31 23:59:59') ASC, s.student_id ASC)` and an inner preference cursor ordered by `(scp.preference_rank ASC, scp.submitted_at ASC, scp.course_id ASC)`. `ROW_NUMBER()` is only inside `allocate_courses(p_course_id)` (used for single-course tie-break testing in `tests.sql` Test H).

4. **Status Label (`WAITLIST` → `WAITLISTED`)**
   - **Location:** [index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L660)
   - **Current:** `"Overflows are placed in WAITLIST."`
   - **Actual:** The ENUM value in [schema.sql](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/sql/schema.sql#L84) is **`WAITLISTED`**.

5. **Step 3 Fallback Course Selection Criteria**
   - **Location:** [index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L667)
   - **Current:** `"...assigned to the best available elective based on CGPA."`
   - **Actual:** In `allocate_unallotted_fallback()` ([schema.sql](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/sql/schema.sql#L220-L245)), unallotted students are iterated by `(s.cgpa DESC, s.student_id ASC)` and assigned to the open course ordered by **`credits DESC, course_id ASC`** (excluding courses they already have in `allocations`).

6. **Step 1 Preference Count Claim**
   - **Location:** [index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L653)
   - **Current:** `"submit 2 to 5 ranked elective choices."`
   - **Actual:** The database schema does not enforce a 2–5 choice limit (for example, `sample_data.sql` has students with 1 or 2 choices). Clarify if this is a UI/dataset convention rather than a DB constraint.

---

### 2. Items to Add

1. **Phase 1 (Tag-Based Shortlisting) in the Pipeline Diagram & Specs**
   - The executive summary mentions SQL view shortlisting, but the 3-step pipeline ([index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L648-L669)) starts directly at `student_course_preferences`. Add **Phase 1: Tag-Based Shortlisting** (`student_tag_preferences` + `course_tag_map` → `v_student_shortlist`) before course preference submission.
   - Add a specification card for **`v_student_shortlist`** in Section 4 (or Section 6) explaining how `MIN(stp.preference_rank)` deduplicates recommended courses per student.

2. **Cutoff Computation Step in the Pipeline Diagram**
   - Add the final step of `run_full_allocation_cycle()`—populating `course_cutoffs` (`cutoff_cgpa` and `OPEN`/`CLOSED` status)—to the pipeline diagram.

3. **Missing Table/Index Constraints in Section 6 Summary**
   - In `courses` ([index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L796)), add `DEFAULT 0` and `CHECK (>= 0)` on `current_allocations`.
   - Mention the 3 performance indexes (`idx_scp_course_id`, `idx_allocations_student_id`, `idx_allocations_course_id`).

---

### 3. Items to Remove

1. **"or ineligible" in Step 3**
   - **Location:** [index.html](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/templates/index.html#L667)
   - **Reason:** Because `min_cgpa_required` was dropped from `courses` and `v_student_shortlist`, there is no CGPA eligibility gate—students are only unallotted if their preferred courses are full (or they submitted no preferences).

2. **Legacy `min_cgpa_required` and `'REJ'` in `er_diagram.png`**
   - **Location:** [web/static/img/er_diagram.png](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/web/static/img/er_diagram.png)
   - **Reason:** Both were removed from [schema.sql](file:///home/enosh/Projects/Course-Recommendation-Allocation-System/sql/schema.sql) and should be removed from the displayed ER diagram.