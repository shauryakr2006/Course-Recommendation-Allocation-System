USE course_recommendation_system;

-- 1. Execute the full course allocation cycle
CALL run_full_allocation_cycle();

-- 2. Allocation result join query ordered by course_code and status
SELECT 
    c.course_code,
    c.course_name,
    s.student_id,
    s.name AS student_name,
    s.cgpa,
    a.status,
    a.allocated_at
FROM allocations a
JOIN courses c ON a.course_id = c.course_id
JOIN students s ON a.student_id = s.student_id
ORDER BY c.course_code ASC, a.status ASC, s.cgpa DESC;

-- 3. Course cutoffs and seat usage report
SELECT 
    cc.course_code,
    c.course_name,
    cc.seats,
    cc.allotted_count,
    (cc.seats - cc.allotted_count) AS seats_remaining,
    cc.cutoff_cgpa,
    cc.cutoff_status
FROM course_cutoffs cc
JOIN courses c ON cc.course_id = c.course_id
ORDER BY cc.course_id ASC;

-- 4. Student-level allocation outcome (clearly labeling UNALLOTTED students)
SELECT
    s.student_id,
    s.name AS student_name,
    s.cgpa,
    COALESCE(MAX(CASE WHEN a.status = 'ALLOTTED' THEN c.course_code END), 'NONE') AS allotted_course,
    CASE
        WHEN MAX(CASE WHEN a.status = 'ALLOTTED' THEN 1 ELSE 0 END) = 1 THEN 'ALLOTTED'
        ELSE 'UNALLOTTED'
    END AS final_outcome
FROM students s
LEFT JOIN allocations a ON s.student_id = a.student_id
LEFT JOIN courses c ON a.course_id = c.course_id
GROUP BY s.student_id, s.name, s.cgpa
ORDER BY s.cgpa DESC, s.student_id ASC;

-- 5. View shortlisted courses for student 1 (Aarav Shah)
SELECT 
    student_id,
    student_name,
    course_id,
    course_code,
    course_name,
    tag_preference_rank
FROM v_student_shortlist
WHERE student_id = 1
ORDER BY tag_preference_rank ASC;
