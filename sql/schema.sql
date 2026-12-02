-- Persistent Database Schema Definition
-- Uses idempotent DDL (IF NOT EXISTS / DROP ROUTINE IF EXISTS) to guarantee data is preserved.
CREATE DATABASE IF NOT EXISTS course_recommendation_system;
USE course_recommendation_system;

-- Students table
CREATE TABLE IF NOT EXISTS students (
    student_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    semester VARCHAR(10) NOT NULL,
    department VARCHAR(50) NOT NULL,
    cgpa DECIMAL(4,2) NOT NULL CHECK (cgpa >= 0.00 AND cgpa <= 10.00)
);

-- Courses table
CREATE TABLE IF NOT EXISTS courses (
    course_id INT AUTO_INCREMENT PRIMARY KEY,
    course_code VARCHAR(20) NOT NULL UNIQUE,
    course_name VARCHAR(100) NOT NULL,
    credits INT NOT NULL CHECK (credits > 0),
    max_allocations INT NOT NULL CHECK (max_allocations > 0),
    current_allocations INT NOT NULL DEFAULT 0 CHECK (current_allocations >= 0),
    department VARCHAR(50) NOT NULL
);

-- Idempotent migration: drop legacy min_cgpa_required column if present
SET @drop_min_cgpa = (
    SELECT IF(
        EXISTS(
            SELECT 1 FROM information_schema.columns
            WHERE table_schema = DATABASE() AND table_name = 'courses' AND column_name = 'min_cgpa_required'
        ),
        'ALTER TABLE courses DROP COLUMN min_cgpa_required',
        'SELECT 1'
    )
);
PREPARE stmt_drop_min_cgpa FROM @drop_min_cgpa;
EXECUTE stmt_drop_min_cgpa;
DEALLOCATE PREPARE stmt_drop_min_cgpa;

-- Course tags table
CREATE TABLE IF NOT EXISTS course_tags (
    tag_id INT AUTO_INCREMENT PRIMARY KEY,
    tag_name VARCHAR(50) NOT NULL UNIQUE
);

-- Course tag mapping table
CREATE TABLE IF NOT EXISTS course_tag_map (
    course_id INT NOT NULL,
    tag_id INT NOT NULL,
    PRIMARY KEY (course_id, tag_id),
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES course_tags(tag_id) ON DELETE CASCADE
);

-- Student tag preferences table
CREATE TABLE IF NOT EXISTS student_tag_preferences (
    student_id INT NOT NULL,
    tag_id INT NOT NULL,
    preference_rank INT NOT NULL CHECK (preference_rank > 0),
    PRIMARY KEY (student_id, tag_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES course_tags(tag_id) ON DELETE CASCADE
);

-- Student course preferences table
CREATE TABLE IF NOT EXISTS student_course_preferences (
    student_id INT NOT NULL,
    course_id INT NOT NULL,
    preference_rank INT NOT NULL CHECK (preference_rank > 0),
    submitted_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (student_id, course_id),
    KEY idx_scp_course_id (course_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
);

-- Course seat allocations table
CREATE TABLE IF NOT EXISTS allocations (
    allocation_id INT AUTO_INCREMENT PRIMARY KEY,
    student_id INT NOT NULL,
    course_id INT NOT NULL,
    status ENUM('ALLOTTED', 'WAITLISTED') NOT NULL,
    allocated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_student_course (student_id, course_id),
    KEY idx_allocations_student_id (student_id),
    KEY idx_allocations_course_id (course_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
);

-- Ensure legacy REJECTED rows/enum values are cleaned up on existing databases
DELETE FROM allocations WHERE status NOT IN ('ALLOTTED', 'WAITLISTED');
ALTER TABLE allocations MODIFY COLUMN status ENUM('ALLOTTED', 'WAITLISTED') NOT NULL;

-- Course cutoffs table (populated at the end of each allocation cycle)
CREATE TABLE IF NOT EXISTS course_cutoffs (
    course_id INT PRIMARY KEY,
    course_code VARCHAR(20) NOT NULL UNIQUE,
    seats INT NOT NULL,
    allotted_count INT NOT NULL DEFAULT 0,
    cutoff_cgpa DECIMAL(4,2) NULL,
    cutoff_status ENUM('OPEN', 'CLOSED') NOT NULL DEFAULT 'OPEN',
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
);

-- View for student course shortlist based on tag preferences
CREATE OR REPLACE VIEW v_student_shortlist AS
SELECT 
    s.student_id,
    s.name AS student_name,
    c.course_id,
    c.course_code,
    c.course_name,
    MIN(stp.preference_rank) AS tag_preference_rank
FROM students s
JOIN student_tag_preferences stp ON s.student_id = stp.student_id
JOIN course_tag_map ctm ON stp.tag_id = ctm.tag_id
JOIN courses c ON ctm.course_id = c.course_id
GROUP BY s.student_id, s.name, c.course_id, c.course_code, c.course_name
ORDER BY s.student_id ASC, tag_preference_rank ASC;

-- Trigger to validate seat capacity before inserting an allotted allocation
DROP TRIGGER IF EXISTS trg_before_allocation_insert;
DELIMITER //
CREATE TRIGGER trg_before_allocation_insert
BEFORE INSERT ON allocations
FOR EACH ROW
BEGIN
    DECLARE v_current INT;
    DECLARE v_max INT;

    IF NEW.status = 'ALLOTTED' THEN
        SELECT current_allocations, max_allocations
        INTO v_current, v_max
        FROM courses
        WHERE course_id = NEW.course_id;

        IF v_current >= v_max THEN
            SIGNAL SQLSTATE '45000'
            SET MESSAGE_TEXT = 'Course full: cannot allot';
        END IF;
    END IF;
END //
DELIMITER ;

-- Trigger to increment current allocations after inserting an allotted allocation
DROP TRIGGER IF EXISTS trg_after_allocation_insert;
DELIMITER //
CREATE TRIGGER trg_after_allocation_insert
AFTER INSERT ON allocations
FOR EACH ROW
BEGIN
    IF NEW.status = 'ALLOTTED' THEN
        UPDATE courses
        SET current_allocations = current_allocations + 1
        WHERE course_id = NEW.course_id;
    END IF;
END //
DELIMITER ;

-- Procedure to allocate seats for a single course (idempotent, merit & preference tie-broken)
DROP PROCEDURE IF EXISTS allocate_courses;
DELIMITER //
CREATE PROCEDURE allocate_courses(IN p_course_id INT)
BEGIN
    DECLARE v_max INT;
    DECLARE v_available INT;

    -- Safe to re-run: clear previous allocations for this course first
    DELETE FROM allocations WHERE course_id = p_course_id;
    UPDATE courses SET current_allocations = 0 WHERE course_id = p_course_id;

    SELECT max_allocations
    INTO v_max
    FROM courses
    WHERE course_id = p_course_id;

    SET v_available = COALESCE(v_max, 0);

    INSERT INTO allocations (student_id, course_id, status)
    SELECT 
        ranked.student_id,
        p_course_id,
        CASE 
            WHEN ranked.rn <= v_available THEN 'ALLOTTED'
            ELSE 'WAITLISTED'
        END AS status
    FROM (
        SELECT 
            s.student_id,
            ROW_NUMBER() OVER (
                ORDER BY s.cgpa DESC, scp.preference_rank ASC, scp.submitted_at ASC, s.student_id ASC
            ) AS rn
        FROM student_course_preferences scp
        JOIN students s ON scp.student_id = s.student_id
        WHERE scp.course_id = p_course_id
          AND s.student_id NOT IN (
              SELECT a.student_id 
              FROM allocations a 
              WHERE a.status = 'ALLOTTED'
          )
    ) ranked
    ORDER BY ranked.rn ASC;
END //
DELIMITER ;

-- Procedure to allocate unallotted students to the best available course based on CGPA
DROP PROCEDURE IF EXISTS allocate_unallotted_fallback;
DELIMITER //
CREATE PROCEDURE allocate_unallotted_fallback()
BEGIN
    DECLARE done INT DEFAULT FALSE;
    DECLARE v_sid INT;
    DECLARE v_cgpa DECIMAL(4,2);
    DECLARE v_best_cid INT;
    
    DECLARE cur_unallotted CURSOR FOR
        SELECT s.student_id, s.cgpa
        FROM students s
        WHERE s.student_id NOT IN (
            SELECT a.student_id FROM allocations a WHERE a.status = 'ALLOTTED'
        )
        ORDER BY s.cgpa DESC, s.student_id ASC;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = TRUE;

    OPEN cur_unallotted;
    unallotted_loop: LOOP
        FETCH cur_unallotted INTO v_sid, v_cgpa;
        IF done THEN
            LEAVE unallotted_loop;
        END IF;

        SET v_best_cid = NULL;

        SELECT c.course_id INTO v_best_cid
        FROM courses c
        WHERE c.current_allocations < c.max_allocations
          AND c.course_id NOT IN (
              SELECT a.course_id FROM allocations a WHERE a.student_id = v_sid
          )
        ORDER BY c.credits DESC, c.course_id ASC
        LIMIT 1;

        IF v_best_cid IS NOT NULL THEN
            INSERT INTO allocations (student_id, course_id, status)
            VALUES (v_sid, v_best_cid, 'ALLOTTED');
        END IF;
    END LOOP;
    CLOSE cur_unallotted;
END //
DELIMITER ;

-- Procedure to execute an idempotent full allocation cycle:
-- Processes highest-CGPA students first across their ranked preferences,
-- runs fallback for remaining open seats, and computes course cutoffs.
DROP PROCEDURE IF EXISTS run_full_allocation_cycle;
DELIMITER //
CREATE PROCEDURE run_full_allocation_cycle()
BEGIN
    DECLARE done INT DEFAULT FALSE;
    DECLARE v_sid INT;
    DECLARE v_cid INT;
    DECLARE v_current INT;
    DECLARE v_max INT;
    DECLARE v_allotted BOOLEAN DEFAULT FALSE;

    DECLARE cur_students CURSOR FOR
        SELECT s.student_id
        FROM students s
        LEFT JOIN (
            SELECT student_id, MIN(submitted_at) AS first_submitted_at
            FROM student_course_preferences
            GROUP BY student_id
        ) p ON p.student_id = s.student_id
        ORDER BY s.cgpa DESC, COALESCE(p.first_submitted_at, '9999-12-31 23:59:59') ASC, s.student_id ASC;

    DECLARE cur_prefs CURSOR FOR
        SELECT scp.course_id
        FROM student_course_preferences scp
        WHERE scp.student_id = v_sid
        ORDER BY scp.preference_rank ASC, scp.submitted_at ASC, scp.course_id ASC;

    DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = TRUE;

    -- Safe to re-run: clear previous allocations, cutoffs, and counters
    DELETE FROM course_cutoffs;
    DELETE FROM allocations;
    UPDATE courses SET current_allocations = 0;

    OPEN cur_students;
    student_loop: LOOP
        FETCH cur_students INTO v_sid;
        IF done THEN
            LEAVE student_loop;
        END IF;

        SET v_allotted = FALSE;
        OPEN cur_prefs;
        pref_loop: LOOP
            FETCH cur_prefs INTO v_cid;
            IF done THEN
                LEAVE pref_loop;
            END IF;

            SELECT current_allocations, max_allocations
            INTO v_current, v_max
            FROM courses
            WHERE course_id = v_cid;

            IF v_current < v_max THEN
                INSERT INTO allocations (student_id, course_id, status)
                VALUES (v_sid, v_cid, 'ALLOTTED');
                SET v_allotted = TRUE;
                LEAVE pref_loop;
            ELSE
                INSERT INTO allocations (student_id, course_id, status)
                VALUES (v_sid, v_cid, 'WAITLISTED');
            END IF;
        END LOOP pref_loop;
        CLOSE cur_prefs;
        SET done = FALSE;
    END LOOP student_loop;
    CLOSE cur_students;

    -- Allocate remaining unallotted students to best available open course by CGPA
    CALL allocate_unallotted_fallback();

    -- Compute and store cutoff CGPA for each course
    INSERT INTO course_cutoffs (course_id, course_code, seats, allotted_count, cutoff_cgpa, cutoff_status)
    SELECT
        c.course_id,
        c.course_code,
        c.max_allocations AS seats,
        c.current_allocations AS allotted_count,
        MIN(CASE WHEN a.status = 'ALLOTTED' THEN s.cgpa END) AS cutoff_cgpa,
        CASE
            WHEN c.current_allocations < c.max_allocations THEN 'OPEN'
            ELSE 'CLOSED'
        END AS cutoff_status
    FROM courses c
    LEFT JOIN allocations a ON c.course_id = a.course_id AND a.status = 'ALLOTTED'
    LEFT JOIN students s ON a.student_id = s.student_id
    GROUP BY c.course_id, c.course_code, c.max_allocations, c.current_allocations
    ORDER BY c.course_id ASC;
END //
DELIMITER ;
