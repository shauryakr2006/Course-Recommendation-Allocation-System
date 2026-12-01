-- Live portal only. Execute in an explicitly selected, separate database.
CREATE TABLE IF NOT EXISTS students (
    student_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    usn VARCHAR(64) UNIQUE,
    sr VARCHAR(64) UNIQUE,
    CHECK (usn IS NOT NULL OR sr IS NOT NULL),
    cgpa DECIMAL(4,2) NOT NULL CHECK (cgpa BETWEEN 0 AND 10),
    department VARCHAR(100) NOT NULL,
    semester VARCHAR(20) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS courses (
    course_id INT AUTO_INCREMENT PRIMARY KEY,
    course_code VARCHAR(32) NOT NULL UNIQUE,
    course_name VARCHAR(160) NOT NULL,
    description TEXT NOT NULL,
    capacity INT NOT NULL CHECK (capacity > 0)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portal_tags (
    tag_id INT AUTO_INCREMENT PRIMARY KEY,
    tag_name VARCHAR(50) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portal_course_tag_map (
    course_id INT NOT NULL,
    tag_id INT NOT NULL,
    PRIMARY KEY (course_id, tag_id),
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES portal_tags(tag_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portal_course_eligibility (
    course_id INT PRIMARY KEY,
    min_cgpa_required DECIMAL(4,2) NOT NULL DEFAULT 0 CHECK (min_cgpa_required BETWEEN 0 AND 10),
    FOREIGN KEY (course_id) REFERENCES courses(course_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS portal_student_tag_preferences (
    student_id INT NOT NULL,
    tag_id INT NOT NULL,
    preference_rank INT NOT NULL CHECK (preference_rank > 0),
    PRIMARY KEY (student_id, tag_id),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (tag_id) REFERENCES portal_tags(tag_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS accounts (
    account_id INT AUTO_INCREMENT PRIMARY KEY,
    role ENUM('student','teacher') NOT NULL,
    student_id INT UNIQUE,
    username VARCHAR(100) UNIQUE,
    password_hash VARCHAR(512) NOT NULL,
    FOREIGN KEY (student_id) REFERENCES students(student_id),
    CHECK ((role='student' AND student_id IS NOT NULL) OR
           (role='teacher' AND student_id IS NULL AND username IS NOT NULL))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS web_sessions (
    token_hash CHAR(64) PRIMARY KEY,
    account_id INT NOT NULL,
    expires_at DATETIME NOT NULL,
    INDEX (expires_at),
    FOREIGN KEY (account_id) REFERENCES accounts(account_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cycle_guard (
    guard_id INT PRIMARY KEY CHECK (guard_id=1)
) ENGINE=InnoDB;
INSERT IGNORE INTO cycle_guard (guard_id) VALUES (1);

CREATE TABLE IF NOT EXISTS cycles (
    cycle_id INT AUTO_INCREMENT PRIMARY KEY,
    opened_at DATETIME(6) NOT NULL,
    deadline DATETIME(6) NOT NULL,
    status ENUM('open','finalized') NOT NULL,
    finalized_at DATETIME(6),
    active_slot INT GENERATED ALWAYS AS (CASE WHEN status='open' THEN 1 ELSE NULL END) STORED UNIQUE,
    CHECK (deadline > opened_at)
) ENGINE=InnoDB;

-- Snapshot rows belong to a cycle, not to mutable directory rows.
CREATE TABLE IF NOT EXISTS cycle_students (
    cycle_id INT NOT NULL,
    student_id INT NOT NULL,
    name VARCHAR(120) NOT NULL,
    usn VARCHAR(64),
    sr VARCHAR(64),
    CHECK (usn IS NOT NULL OR sr IS NOT NULL),
    cgpa DECIMAL(4,2) NOT NULL,
    department VARCHAR(100) NOT NULL,
    semester VARCHAR(20) NOT NULL,
    tie_draw INT NOT NULL,
    submitted_at DATETIME(6),
    PRIMARY KEY (cycle_id,student_id),
    UNIQUE (cycle_id,tie_draw),
    FOREIGN KEY (cycle_id) REFERENCES cycles(cycle_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cycle_courses (
    cycle_id INT NOT NULL,
    course_id INT NOT NULL,
    course_code VARCHAR(32) NOT NULL,
    course_name VARCHAR(160) NOT NULL,
    description TEXT NOT NULL,
    capacity INT NOT NULL CHECK (capacity > 0),
    final_cutoff DECIMAL(4,2),
    PRIMARY KEY (cycle_id,course_id),
    FOREIGN KEY (cycle_id) REFERENCES cycles(cycle_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cycle_choices (
    cycle_id INT NOT NULL,
    student_id INT NOT NULL,
    course_id INT NOT NULL,
    preference_rank INT NOT NULL CHECK (preference_rank > 0),
    PRIMARY KEY (cycle_id,student_id,preference_rank),
    UNIQUE (cycle_id,student_id,course_id),
    FOREIGN KEY (cycle_id,student_id) REFERENCES cycle_students(cycle_id,student_id),
    FOREIGN KEY (cycle_id,course_id) REFERENCES cycle_courses(cycle_id,course_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS cycle_results (
    cycle_id INT NOT NULL,
    student_id INT NOT NULL,
    course_id INT NOT NULL,
    preference_rank INT NOT NULL,
    explanation TEXT NOT NULL,
    PRIMARY KEY (cycle_id,student_id),
    FOREIGN KEY (cycle_id,student_id,course_id) REFERENCES cycle_choices(cycle_id,student_id,course_id)
) ENGINE=InnoDB;
