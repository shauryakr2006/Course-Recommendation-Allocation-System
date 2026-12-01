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
    -- Retained for compatibility with older demo rows; never gates allocation.
    min_cgpa_required DECIMAL(4,2) NOT NULL CHECK (min_cgpa_required >= 0.00 AND min_cgpa_required <= 10.00),
    max_allocations INT NOT NULL CHECK (max_allocations > 0),
    current_allocations INT NOT NULL DEFAULT 0 CHECK (current_allocations >= 0),
    department VARCHAR(50) NOT NULL
);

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
    status ENUM('ALLOTTED', 'WAITLISTED', 'REJECTED') NOT NULL,
    allocated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_student_course (student_id, course_id),
    UNIQUE KEY uq_allocation_student (student_id),
    KEY idx_allocations_student_id (student_id),
    KEY idx_allocations_course_id (course_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
);

-- The demo window controls submissions and teacher-initiated final allocation.
CREATE TABLE IF NOT EXISTS allocation_control (
    control_id TINYINT PRIMARY KEY CHECK (control_id = 1),
    deadline DATETIME NOT NULL,
    status ENUM('open', 'finalized') NOT NULL DEFAULT 'open',
    algorithm_version SMALLINT NOT NULL DEFAULT 1
);
INSERT IGNORE INTO allocation_control (control_id, deadline, status)
VALUES (1, UTC_TIMESTAMP() + INTERVAL 1 DAY, 'open');
DELETE FROM allocations
WHERE EXISTS (SELECT 1 FROM allocation_control WHERE control_id=1 AND algorithm_version < 2);
UPDATE courses SET current_allocations=0
WHERE EXISTS (SELECT 1 FROM allocation_control WHERE control_id=1 AND algorithm_version < 2);
UPDATE allocation_control SET algorithm_version=2
WHERE control_id=1 AND algorithm_version < 2;
SET @allocation_student_index_exists = (
    SELECT COUNT(*) FROM information_schema.statistics
    WHERE table_schema=DATABASE() AND table_name='allocations' AND index_name='uq_allocation_student'
);
SET @allocation_index_ddl = IF(
    @allocation_student_index_exists=0,
    'ALTER TABLE allocations ADD UNIQUE KEY uq_allocation_student (student_id)',
    'SELECT 1'
);
PREPARE allocation_index_stmt FROM @allocation_index_ddl;
EXECUTE allocation_index_stmt;
DEALLOCATE PREPARE allocation_index_stmt;

-- View for interest-tag course discovery; tags do not affect allocation eligibility.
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

-- Final allocation is CGPA-first, then submitted ranking, with a stable student ID
-- tie-break. An ID tie-break is deterministic and explicitly not a CGPA difference.
DROP PROCEDURE IF EXISTS allocate_courses;
DROP PROCEDURE IF EXISTS allocate_unallotted_fallback;
DROP PROCEDURE IF EXISTS run_full_allocation_cycle;
DELIMITER //
CREATE PROCEDURE run_full_allocation_cycle()
main: BEGIN
    DECLARE v_done BOOLEAN DEFAULT FALSE;
    DECLARE v_pref_done BOOLEAN DEFAULT FALSE;
    DECLARE v_sid INT;
    DECLARE v_cid INT;
    DECLARE v_current INT;
    DECLARE v_capacity INT;
    DECLARE v_students INT;
    DECLARE v_courses INT;
    DECLARE v_seats INT;
    DECLARE v_deadline DATETIME;
    DECLARE v_window_status VARCHAR(16);
    DECLARE cur_students CURSOR FOR
        SELECT student_id FROM students ORDER BY cgpa DESC, student_id ASC;
    DECLARE cur_preferences CURSOR FOR
        SELECT course_id FROM student_course_preferences
        WHERE student_id = v_sid ORDER BY preference_rank ASC;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET v_done = TRUE;
    DECLARE EXIT HANDLER FOR SQLEXCEPTION
    BEGIN
        ROLLBACK;
        RESIGNAL;
    END;

    START TRANSACTION;
    SELECT deadline,status INTO v_deadline,v_window_status
    FROM allocation_control WHERE control_id = 1 FOR UPDATE;
    IF v_window_status = 'finalized' THEN
        COMMIT;
        LEAVE main;
    END IF;
    IF v_window_status <> 'open' OR UTC_TIMESTAMP() < v_deadline THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Preference deadline is not closed';
    END IF;

    SELECT COUNT(*) INTO v_students FROM students;
    SELECT COUNT(*), COALESCE(SUM(max_allocations),0) INTO v_courses,v_seats FROM courses;
    IF v_courses = 0 OR v_students = 0 THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Students and courses are required';
    END IF;
    IF v_seats < v_students THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Insufficient total seat capacity';
    END IF;
    IF EXISTS (
        SELECT 1 FROM students s
        WHERE (SELECT COUNT(*) FROM student_course_preferences p WHERE p.student_id=s.student_id) <> v_courses
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Every student must rank every course exactly once';
    END IF;
    IF EXISTS (
        SELECT student_id FROM student_course_preferences
        GROUP BY student_id
        HAVING MIN(preference_rank) <> 1
            OR MAX(preference_rank) <> v_courses
            OR COUNT(DISTINCT preference_rank) <> v_courses
    ) THEN
        SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Preference ranks must be consecutive from 1 through the full course list';
    END IF;

    DELETE FROM allocations;
    UPDATE courses SET current_allocations = 0;
    OPEN cur_students;
    student_loop: LOOP
        FETCH cur_students INTO v_sid;
        IF v_done THEN LEAVE student_loop; END IF;
        SET v_pref_done = FALSE;
        SET v_done = FALSE;
        OPEN cur_preferences;
        preference_loop: LOOP
            FETCH cur_preferences INTO v_cid;
            IF v_done THEN LEAVE preference_loop; END IF;
            SELECT current_allocations,max_allocations INTO v_current,v_capacity
            FROM courses WHERE course_id=v_cid;
            IF v_current < v_capacity THEN
                INSERT INTO allocations(student_id,course_id,status) VALUES(v_sid,v_cid,'ALLOTTED');
                SET v_pref_done = TRUE;
                LEAVE preference_loop;
            END IF;
            SET v_done = FALSE;
        END LOOP;
        CLOSE cur_preferences;
        SET v_done = FALSE;
        IF NOT v_pref_done THEN
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Student could not be assigned a course';
        END IF;
    END LOOP;
    CLOSE cur_students;
    UPDATE allocation_control SET status='finalized' WHERE control_id=1;
    COMMIT;
END //
DELIMITER ;
