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
    KEY idx_allocations_student_id (student_id),
    KEY idx_allocations_course_id (course_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
);

-- View for student course shortlist based on tag preferences and CGPA cutoff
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
WHERE s.cgpa >= c.min_cgpa_required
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

-- Procedure to allocate seats for a single course
DROP PROCEDURE IF EXISTS allocate_courses;
DELIMITER //
CREATE PROCEDURE allocate_courses(IN p_course_id INT)
BEGIN
    DECLARE v_max INT;
    DECLARE v_current INT;
    DECLARE v_available INT;
    DECLARE v_min_cgpa DECIMAL(4,2);

    SELECT max_allocations, current_allocations, min_cgpa_required
    INTO v_max, v_current, v_min_cgpa
    FROM courses
    WHERE course_id = p_course_id;

    SET v_available = v_max - v_current;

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
          AND s.cgpa >= v_min_cgpa
          AND s.student_id NOT IN (
              SELECT a.student_id 
              FROM allocations a 
              WHERE a.status = 'ALLOTTED'
          )
    ) ranked
    ORDER BY ranked.rn ASC;

    INSERT INTO allocations (student_id, course_id, status)
    SELECT 
        s.student_id,
        p_course_id,
        'REJECTED'
    FROM student_course_preferences scp
    JOIN students s ON scp.student_id = s.student_id
    WHERE scp.course_id = p_course_id
      AND s.cgpa < v_min_cgpa
    ORDER BY s.student_id ASC;
END //
DELIMITER ;

-- Procedure to allocate unallotted students to the best available eligible course based on CGPA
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
          AND v_cgpa >= c.min_cgpa_required
          AND c.course_id NOT IN (
              SELECT a.course_id FROM allocations a WHERE a.student_id = v_sid
          )
        ORDER BY c.min_cgpa_required DESC, c.credits DESC, c.course_id ASC
        LIMIT 1;

        IF v_best_cid IS NOT NULL THEN
            INSERT INTO allocations (student_id, course_id, status)
            VALUES (v_sid, v_best_cid, 'ALLOTTED');
        END IF;
    END LOOP;
    CLOSE cur_unallotted;
END //
DELIMITER ;

-- Procedure to execute an idempotent full allocation cycle across all courses
DROP PROCEDURE IF EXISTS run_full_allocation_cycle;
DELIMITER //
CREATE PROCEDURE run_full_allocation_cycle()
BEGIN
    DECLARE done INT DEFAULT FALSE;
    DECLARE v_cid INT;
    DECLARE cur_courses CURSOR FOR 
        SELECT course_id FROM courses ORDER BY course_id ASC;
    DECLARE CONTINUE HANDLER FOR NOT FOUND SET done = TRUE;

    DELETE FROM allocations;
    UPDATE courses SET current_allocations = 0;

    OPEN cur_courses;
    read_loop: LOOP
        FETCH cur_courses INTO v_cid;
        IF done THEN
            LEAVE read_loop;
        END IF;
        CALL allocate_courses(v_cid);
    END LOOP;
    CLOSE cur_courses;

    -- Allocate remaining unallotted students to best available course by CGPA
    CALL allocate_unallotted_fallback();
END //
DELIMITER ;
