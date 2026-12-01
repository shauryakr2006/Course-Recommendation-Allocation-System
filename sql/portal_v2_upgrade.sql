-- Upgrade script to run after sql/portal.sql and sql/portal_sample_data.sql
USE elective_portal;

-- 1. Student verification flag (existing seeded students default to verified)
ALTER TABLE students
    ADD COLUMN cgpa_verified BOOLEAN NOT NULL DEFAULT TRUE;

-- 2. Upgrade accounts for God Mode + active status
ALTER TABLE accounts
    DROP CHECK accounts_chk_1;

ALTER TABLE accounts
    MODIFY COLUMN role ENUM('god', 'teacher', 'student') NOT NULL,
    ADD COLUMN is_active BOOLEAN NOT NULL DEFAULT TRUE,
    ADD COLUMN created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    ADD CONSTRAINT chk_accounts_role CHECK (
        (role = 'student' AND student_id IS NOT NULL) OR
        (role IN ('teacher', 'god') AND student_id IS NULL AND username IS NOT NULL)
    );

-- 3. Add CSRF token to DB-backed sessions
ALTER TABLE web_sessions
    ADD COLUMN csrf_token CHAR(64) NOT NULL DEFAULT '';

-- 4. Snapshot min_cgpa_required into cycle_courses and backfill from portal_course_eligibility
ALTER TABLE cycle_courses
    ADD COLUMN min_cgpa_required DECIMAL(4,2) NOT NULL DEFAULT 0.00;

UPDATE cycle_courses cc
JOIN portal_course_eligibility pce ON pce.course_id = cc.course_id
SET cc.min_cgpa_required = pce.min_cgpa_required;

-- 5. Support UNALLOTTED outcomes in cycle_results
ALTER TABLE cycle_results
    DROP FOREIGN KEY cycle_results_ibfk_1;

ALTER TABLE cycle_results
    MODIFY COLUMN course_id INT NULL,
    MODIFY COLUMN preference_rank INT NULL,
    ADD COLUMN status ENUM('ALLOTTED', 'UNALLOTTED') NOT NULL DEFAULT 'ALLOTTED',
    ADD CONSTRAINT fk_cycle_results_student FOREIGN KEY (cycle_id, student_id)
        REFERENCES cycle_students(cycle_id, student_id) ON DELETE CASCADE,
    ADD CONSTRAINT fk_cycle_results_course FOREIGN KEY (cycle_id, course_id)
        REFERENCES cycle_courses(cycle_id, course_id) ON DELETE CASCADE;

-- 6. DBMS Views (Recommendations + Teacher Scoped DB Viewer)
CREATE OR REPLACE VIEW v_student_recommendations AS
SELECT
    s.student_id,
    c.course_id,
    c.course_code,
    c.course_name,
    c.description,
    c.capacity,
    COALESCE(pce.min_cgpa_required, 0.00) AS min_cgpa_required,
    MIN(stp.preference_rank) AS best_tag_rank,
    GROUP_CONCAT(DISTINCT t.tag_name ORDER BY t.tag_name SEPARATOR ', ') AS matched_tags
FROM students s
JOIN portal_student_tag_preferences stp ON stp.student_id = s.student_id
JOIN portal_tags t ON t.tag_id = stp.tag_id
JOIN portal_course_tag_map ctm ON ctm.tag_id = t.tag_id
JOIN courses c ON c.course_id = ctm.course_id
LEFT JOIN portal_course_eligibility pce ON pce.course_id = c.course_id
WHERE s.cgpa >= COALESCE(pce.min_cgpa_required, 0.00)
GROUP BY s.student_id, c.course_id, c.course_code, c.course_name,
         c.description, c.capacity, pce.min_cgpa_required;

CREATE OR REPLACE VIEW v_teacher_students AS
SELECT
    s.student_id, s.name, s.usn, s.sr, s.cgpa, s.department, s.semester, s.cgpa_verified,
    IF(a.account_id IS NOT NULL, 'Active', 'No Login') AS account_status
FROM students s
LEFT JOIN accounts a ON a.student_id = s.student_id AND a.role = 'student';

CREATE OR REPLACE VIEW v_teacher_allocations AS
SELECT
    r.cycle_id, s.usn, s.name AS student_name, s.cgpa,
    c.course_code, c.course_name, r.preference_rank, r.status, c.final_cutoff
FROM cycle_results r
JOIN cycle_students s ON s.cycle_id = r.cycle_id AND s.student_id = r.student_id
LEFT JOIN cycle_courses c ON c.cycle_id = r.cycle_id AND c.course_id = r.course_id;

-- 7. DBMS Trigger: Enforce capacity invariant at database tier
DROP TRIGGER IF EXISTS trg_cycle_result_capacity;
DELIMITER //
CREATE TRIGGER trg_cycle_result_capacity
BEFORE INSERT ON cycle_results
FOR EACH ROW
BEGIN
    DECLARE v_cap INT;
    DECLARE v_used INT;
    IF NEW.status = 'ALLOTTED' AND NEW.course_id IS NOT NULL THEN
        SELECT capacity INTO v_cap
        FROM cycle_courses
        WHERE cycle_id = NEW.cycle_id AND course_id = NEW.course_id;

        SELECT COUNT(*) INTO v_used
        FROM cycle_results
        WHERE cycle_id = NEW.cycle_id AND course_id = NEW.course_id AND status = 'ALLOTTED';

        IF v_used >= v_cap THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Course capacity exceeded';
        END IF;
    END IF;
END //
DELIMITER ;
