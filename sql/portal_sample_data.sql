-- Additive starter records for elective_portal. Existing rows are never changed.
INSERT IGNORE INTO students (name, usn, sr, cgpa, department, semester) VALUES
('Aarav Shah', 'DEMO-USN-001', 'DEMO-SR-001', 8.70, 'CSE', 'V'),
('Diya Reddy', 'DEMO-USN-002', 'DEMO-SR-002', 9.10, 'CSE', 'V'),
('Kabir Rao', 'DEMO-USN-003', 'DEMO-SR-003', 6.80, 'CSE', 'V'),
('Meera Nair', 'DEMO-USN-004', 'DEMO-SR-004', 7.95, 'CSE', 'V'),
('Rohan Iyer', 'DEMO-USN-005', 'DEMO-SR-005', 8.40, 'CSE', 'V'),
('Sana Khan', 'DEMO-USN-006', 'DEMO-SR-006', 7.10, 'CSE', 'V'),
('Vihaan Pillai', 'DEMO-USN-007', 'DEMO-SR-007', 9.40, 'CSE', 'V'),
('Anika Joshi', 'DEMO-USN-008', 'DEMO-SR-008', 6.50, 'CSE', 'V'),
('Aditya Sharma', 'DEMO-USN-009', 'DEMO-SR-009', 8.60, 'CSE', 'V'),
('Sneha Gowda', 'DEMO-USN-010', 'DEMO-SR-010', 7.40, 'ISE', 'V');

-- Portal-compatible master records translated from the 100-student lab fixture.
-- These are directory records only; no student login accounts are created.
INSERT IGNORE INTO students (name, usn, sr, cgpa, department, semester) VALUES
('Aarav Shah', 'DEMO100-USN-001', 'DEMO100-SR-001', 8.70, 'CSE', 'V'),
('Diya Reddy', 'DEMO100-USN-002', 'DEMO100-SR-002', 9.10, 'CSE', 'V'),
('Kabir Rao', 'DEMO100-USN-003', 'DEMO100-SR-003', 6.80, 'CSE', 'V'),
('Meera Nair', 'DEMO100-USN-004', 'DEMO100-SR-004', 7.95, 'CSE', 'V'),
('Rohan Iyer', 'DEMO100-USN-005', 'DEMO100-SR-005', 8.40, 'CSE', 'V'),
('Sana Khan', 'DEMO100-USN-006', 'DEMO100-SR-006', 7.10, 'CSE', 'V'),
('Vihaan Pillai', 'DEMO100-USN-007', 'DEMO100-SR-007', 9.40, 'CSE', 'V'),
('Anika Joshi', 'DEMO100-USN-008', 'DEMO100-SR-008', 6.50, 'CSE', 'V'),
('Aditya Kamath', 'DEMO100-USN-009', 'DEMO100-SR-009', 9.05, 'AIDS', 'V'),
('Ananya Naik', 'DEMO100-USN-010', 'DEMO100-SR-010', 8.86, 'CSE', 'V'),
('Arjun Prabhu', 'DEMO100-USN-011', 'DEMO100-SR-011', 8.13, 'CSE', 'V'),
('Sneha Prasad', 'DEMO100-USN-012', 'DEMO100-SR-012', 8.19, 'AIDS', 'V'),
('Varun Urs', 'DEMO100-USN-013', 'DEMO100-SR-013', 8.70, 'AIML', 'V'),
('Pooja Reddy', 'DEMO100-USN-014', 'DEMO100-SR-014', 8.37, 'CSE', 'V'),
('Karthik Gowda', 'DEMO100-USN-015', 'DEMO100-SR-015', 8.07, 'CSE', 'V'),
('Tanvi Menon', 'DEMO100-USN-016', 'DEMO100-SR-016', 8.96, 'CSE', 'V'),
('Rahul Acharya', 'DEMO100-USN-017', 'DEMO100-SR-017', 8.28, 'AIML', 'V'),
('Keerthana Shetty', 'DEMO100-USN-018', 'DEMO100-SR-018', 9.16, 'AIML', 'V'),
('Pranav Desai', 'DEMO100-USN-019', 'DEMO100-SR-019', 8.08, 'ISE', 'V'),
('Divya Iyengar', 'DEMO100-USN-020', 'DEMO100-SR-020', 9.10, 'CSE', 'V'),
('Harsh Dixit', 'DEMO100-USN-021', 'DEMO100-SR-021', 7.57, 'CSE', 'V'),
('Ritu Hegde', 'DEMO100-USN-022', 'DEMO100-SR-022', 7.03, 'CSE', 'V'),
('Nikhil Bhatt', 'DEMO100-USN-023', 'DEMO100-SR-023', 8.68, 'CSE', 'V'),
('Ishaan Kamath', 'DEMO100-USN-024', 'DEMO100-SR-024', 7.62, 'CSE', 'V'),
('Shreya Naik', 'DEMO100-USN-025', 'DEMO100-SR-025', 9.36, 'ISE', 'V'),
('Vikram Prabhu', 'DEMO100-USN-026', 'DEMO100-SR-026', 8.90, 'AIML', 'V'),
('Neha Prasad', 'DEMO100-USN-027', 'DEMO100-SR-027', 8.39, 'CSE', 'V'),
('Yash Urs', 'DEMO100-USN-028', 'DEMO100-SR-028', 6.41, 'AIML', 'V'),
('Megha Reddy', 'DEMO100-USN-029', 'DEMO100-SR-029', 8.76, 'CSE', 'V'),
('Siddharth Gowda', 'DEMO100-USN-030', 'DEMO100-SR-030', 7.69, 'AIML', 'V'),
('Bhavana Menon', 'DEMO100-USN-031', 'DEMO100-SR-031', 8.48, 'CSE', 'V'),
('Gaurav Acharya', 'DEMO100-USN-032', 'DEMO100-SR-032', 6.69, 'CSE', 'V'),
('Shruti Shetty', 'DEMO100-USN-033', 'DEMO100-SR-033', 7.98, 'AIML', 'V'),
('Rakesh Desai', 'DEMO100-USN-034', 'DEMO100-SR-034', 8.19, 'AIDS', 'V'),
('Deepa Iyengar', 'DEMO100-USN-035', 'DEMO100-SR-035', 8.25, 'CSE', 'V'),
('Chetan Dixit', 'DEMO100-USN-036', 'DEMO100-SR-036', 5.80, 'CSE', 'V'),
('Swathi Hegde', 'DEMO100-USN-037', 'DEMO100-SR-037', 7.09, 'CSE', 'V'),
('Abhishek Bhatt', 'DEMO100-USN-038', 'DEMO100-SR-038', 8.56, 'CSE', 'V'),
('Nandini Kamath', 'DEMO100-USN-039', 'DEMO100-SR-039', 7.40, 'CSE', 'V'),
('Tarun Naik', 'DEMO100-USN-040', 'DEMO100-SR-040', 8.32, 'CSE', 'V'),
('Kavya Prabhu', 'DEMO100-USN-041', 'DEMO100-SR-041', 9.12, 'AIDS', 'V'),
('Akshay Prasad', 'DEMO100-USN-042', 'DEMO100-SR-042', 7.32, 'AIML', 'V'),
('Rashmi Urs', 'DEMO100-USN-043', 'DEMO100-SR-043', 8.58, 'AIDS', 'V'),
('Sandeep Reddy', 'DEMO100-USN-044', 'DEMO100-SR-044', 9.20, 'CSE', 'V'),
('Preeti Gowda', 'DEMO100-USN-045', 'DEMO100-SR-045', 5.80, 'ISE', 'V'),
('Manoj Menon', 'DEMO100-USN-046', 'DEMO100-SR-046', 9.82, 'AIDS', 'V'),
('Lavanya Acharya', 'DEMO100-USN-047', 'DEMO100-SR-047', 6.50, 'AIDS', 'V'),
('Vinay Shetty', 'DEMO100-USN-048', 'DEMO100-SR-048', 7.34, 'CSE', 'V'),
('Anjali Desai', 'DEMO100-USN-049', 'DEMO100-SR-049', 8.60, 'CSE', 'V'),
('Harish Iyengar', 'DEMO100-USN-050', 'DEMO100-SR-050', 6.30, 'ISE', 'V'),
('Shalini Dixit', 'DEMO100-USN-051', 'DEMO100-SR-051', 9.77, 'CSE', 'V'),
('Sunil Hegde', 'DEMO100-USN-052', 'DEMO100-SR-052', 8.70, 'AIML', 'V'),
('Priyanka Bhatt', 'DEMO100-USN-053', 'DEMO100-SR-053', 7.30, 'AIDS', 'V'),
('Kiran Kamath', 'DEMO100-USN-054', 'DEMO100-SR-054', 9.12, 'ISE', 'V'),
('Sahana Naik', 'DEMO100-USN-055', 'DEMO100-SR-055', 7.13, 'AIDS', 'V'),
('Ganesh Prabhu', 'DEMO100-USN-056', 'DEMO100-SR-056', 8.04, 'CSE', 'V'),
('Rekha Prasad', 'DEMO100-USN-057', 'DEMO100-SR-057', 7.16, 'AIDS', 'V'),
('Naveen Urs', 'DEMO100-USN-058', 'DEMO100-SR-058', 7.57, 'AIML', 'V'),
('Madhuri Reddy', 'DEMO100-USN-059', 'DEMO100-SR-059', 8.62, 'ISE', 'V'),
('Praveen Gowda', 'DEMO100-USN-060', 'DEMO100-SR-060', 7.28, 'CSE', 'V'),
('Sowmya Menon', 'DEMO100-USN-061', 'DEMO100-SR-061', 7.44, 'CSE', 'V'),
('Rajesh Acharya', 'DEMO100-USN-062', 'DEMO100-SR-062', 7.83, 'CSE', 'V'),
('Chaitra Shetty', 'DEMO100-USN-063', 'DEMO100-SR-063', 8.17, 'CSE', 'V'),
('Mahesh Desai', 'DEMO100-USN-064', 'DEMO100-SR-064', 8.31, 'AIDS', 'V'),
('Vidya Iyengar', 'DEMO100-USN-065', 'DEMO100-SR-065', 7.08, 'ISE', 'V'),
('Sanjay Dixit', 'DEMO100-USN-066', 'DEMO100-SR-066', 7.32, 'AIML', 'V'),
('Archana Hegde', 'DEMO100-USN-067', 'DEMO100-SR-067', 5.80, 'ISE', 'V'),
('Dinesh Bhatt', 'DEMO100-USN-068', 'DEMO100-SR-068', 7.39, 'CSE', 'V'),
('Tejaswini Kamath', 'DEMO100-USN-069', 'DEMO100-SR-069', 7.59, 'AIDS', 'V'),
('Suresh Naik', 'DEMO100-USN-070', 'DEMO100-SR-070', 6.44, 'AIML', 'V'),
('Shilpa Prabhu', 'DEMO100-USN-071', 'DEMO100-SR-071', 7.95, 'CSE', 'V'),
('Bharath Prasad', 'DEMO100-USN-072', 'DEMO100-SR-072', 6.99, 'CSE', 'V'),
('Pavithra Urs', 'DEMO100-USN-073', 'DEMO100-SR-073', 7.89, 'ISE', 'V'),
('Raghu Reddy', 'DEMO100-USN-074', 'DEMO100-SR-074', 7.91, 'AIDS', 'V'),
('Roopa Gowda', 'DEMO100-USN-075', 'DEMO100-SR-075', 7.76, 'AIDS', 'V'),
('Ashok Menon', 'DEMO100-USN-076', 'DEMO100-SR-076', 8.97, 'CSE', 'V'),
('Suma Acharya', 'DEMO100-USN-077', 'DEMO100-SR-077', 9.49, 'AIML', 'V'),
('Mohan Shetty', 'DEMO100-USN-078', 'DEMO100-SR-078', 6.85, 'CSE', 'V'),
('Geetha Desai', 'DEMO100-USN-079', 'DEMO100-SR-079', 7.22, 'AIDS', 'V'),
('Anand Iyengar', 'DEMO100-USN-080', 'DEMO100-SR-080', 7.82, 'CSE', 'V'),
('Vani Dixit', 'DEMO100-USN-081', 'DEMO100-SR-081', 6.25, 'CSE', 'V'),
('Jagadish Hegde', 'DEMO100-USN-082', 'DEMO100-SR-082', 7.45, 'AIML', 'V'),
('Usha Bhatt', 'DEMO100-USN-083', 'DEMO100-SR-083', 6.96, 'CSE', 'V'),
('Lokesh Kamath', 'DEMO100-USN-084', 'DEMO100-SR-084', 7.21, 'CSE', 'V'),
('Pushpa Naik', 'DEMO100-USN-085', 'DEMO100-SR-085', 9.15, 'CSE', 'V'),
('Manjunath Prabhu', 'DEMO100-USN-086', 'DEMO100-SR-086', 6.61, 'CSE', 'V'),
('Deepthi Prasad', 'DEMO100-USN-087', 'DEMO100-SR-087', 9.67, 'CSE', 'V'),
('Venkatesh Urs', 'DEMO100-USN-088', 'DEMO100-SR-088', 8.54, 'CSE', 'V'),
('Pallavi Reddy', 'DEMO100-USN-089', 'DEMO100-SR-089', 7.65, 'CSE', 'V'),
('Srinivas Gowda', 'DEMO100-USN-090', 'DEMO100-SR-090', 6.11, 'AIML', 'V'),
('Radhika Menon', 'DEMO100-USN-091', 'DEMO100-SR-091', 8.60, 'CSE', 'V'),
('Krishna Acharya', 'DEMO100-USN-092', 'DEMO100-SR-092', 8.63, 'AIML', 'V'),
('Bindu Shetty', 'DEMO100-USN-093', 'DEMO100-SR-093', 7.67, 'CSE', 'V'),
('Girish Desai', 'DEMO100-USN-094', 'DEMO100-SR-094', 9.77, 'ISE', 'V'),
('Sudha Iyengar', 'DEMO100-USN-095', 'DEMO100-SR-095', 9.29, 'CSE', 'V'),
('Murali Dixit', 'DEMO100-USN-096', 'DEMO100-SR-096', 7.16, 'AIDS', 'V'),
('Asha Hegde', 'DEMO100-USN-097', 'DEMO100-SR-097', 7.63, 'CSE', 'V'),
('Vijay Bhatt', 'DEMO100-USN-098', 'DEMO100-SR-098', 6.92, 'AIDS', 'V'),
('Nethra Kamath', 'DEMO100-USN-099', 'DEMO100-SR-099', 6.42, 'AIDS', 'V'),
('Ravindra Naik', 'DEMO100-USN-100', 'DEMO100-SR-100', 9.30, 'ISE', 'V');

INSERT IGNORE INTO courses (course_code, course_name, description, capacity) VALUES
('24CS540', 'Artificial Intelligence', 'Foundations and applications of artificial intelligence.', 3),
('24CS551', 'Image Processing', 'Techniques for digital image analysis and processing.', 4),
('24CS560', 'Cloud Computing', 'Cloud platforms, services, and distributed application design.', 2),
('24CS570', 'Competitive Programming', 'Algorithmic problem solving and programming contest practice.', 3),
('24CS581', 'Deep Learning & Neural Networks', 'Neural network architectures and deep learning applications.', 3),
('24CS582', 'Cyber Security & Ethical Hacking', 'Security principles, threat analysis, and defensive testing.', 4),
('24CS583', 'Full-Stack Web Development', 'Design and implementation of modern end-to-end web applications.', 5);

INSERT IGNORE INTO portal_tags (tag_name) VALUES
('Programming'),
('Scoring'),
('Project-Based'),
('Theory-Heavy'),
('AI-ML'),
('Web-Dev'),
('Research-Oriented');

INSERT IGNORE INTO portal_course_eligibility (course_id, min_cgpa_required)
SELECT course_id, CASE course_code
    WHEN '24CS540' THEN 7.00
    WHEN '24CS551' THEN 6.50
    WHEN '24CS560' THEN 7.20
    WHEN '24CS570' THEN 8.00
    WHEN '24CS581' THEN 7.80
    WHEN '24CS582' THEN 6.80
    WHEN '24CS583' THEN 6.00
END
FROM courses
WHERE course_code IN ('24CS540','24CS551','24CS560','24CS570','24CS581','24CS582','24CS583');

INSERT IGNORE INTO portal_course_tag_map (course_id, tag_id)
SELECT c.course_id, t.tag_id
FROM (
    SELECT '24CS540' AS course_code, 'Project-Based' AS tag_name UNION ALL
    SELECT '24CS540', 'Theory-Heavy' UNION ALL
    SELECT '24CS540', 'AI-ML' UNION ALL
    SELECT '24CS551', 'Project-Based' UNION ALL
    SELECT '24CS551', 'Scoring' UNION ALL
    SELECT '24CS551', 'AI-ML' UNION ALL
    SELECT '24CS560', 'Programming' UNION ALL
    SELECT '24CS560', 'Project-Based' UNION ALL
    SELECT '24CS570', 'Programming' UNION ALL
    SELECT '24CS570', 'Scoring' UNION ALL
    SELECT '24CS581', 'Programming' UNION ALL
    SELECT '24CS581', 'AI-ML' UNION ALL
    SELECT '24CS581', 'Research-Oriented' UNION ALL
    SELECT '24CS582', 'Programming' UNION ALL
    SELECT '24CS582', 'Project-Based' UNION ALL
    SELECT '24CS583', 'Programming' UNION ALL
    SELECT '24CS583', 'Web-Dev' UNION ALL
    SELECT '24CS583', 'Project-Based'
) AS course_tag
JOIN courses c ON c.course_code = course_tag.course_code
JOIN portal_tags t ON t.tag_name = course_tag.tag_name;

INSERT IGNORE INTO portal_student_tag_preferences (student_id, tag_id, preference_rank)
SELECT preferences.student_id, preferences.tag_id,
       ROW_NUMBER() OVER (PARTITION BY preferences.student_id ORDER BY preferences.tag_order)
FROM (
    SELECT s.student_id, t.tag_id, MOD(s.student_id + t.tag_id, 7) AS tag_order
    FROM students s
    CROSS JOIN portal_tags t
    WHERE s.usn LIKE 'DEMO-USN-%'
      AND MOD(s.student_id + t.tag_id, 7) < 3
) AS preferences;

-- A small expired cycle demonstrates ranked preferences without resetting history.
INSERT INTO cycles (opened_at, deadline, status)
SELECT UTC_TIMESTAMP(6) - INTERVAL 48 HOUR,
       UTC_TIMESTAMP(6) - INTERVAL 24 HOUR,
       'open'
WHERE NOT EXISTS (SELECT 1 FROM cycles)
  AND (SELECT COUNT(*) FROM students WHERE usn LIKE 'DEMO-USN-%') > 0
  AND (SELECT COUNT(*) FROM courses) > 0
  AND (SELECT COALESCE(SUM(capacity), 0) FROM courses) >=
      (SELECT COUNT(*) FROM students WHERE usn LIKE 'DEMO-USN-%');
SET @demo_cycle_id = IF(ROW_COUNT() = 1, LAST_INSERT_ID(), NULL);

INSERT INTO cycle_students
    (cycle_id, student_id, name, usn, sr, cgpa, department, semester, tie_draw, submitted_at)
SELECT @demo_cycle_id, roster.student_id, roster.name, roster.usn, roster.sr,
       roster.cgpa, roster.department, roster.semester, roster.tie_draw,
       UTC_TIMESTAMP(6) - INTERVAL 25 HOUR
FROM (
    SELECT s.student_id, s.name, s.usn, s.sr, s.cgpa, s.department, s.semester,
           ROW_NUMBER() OVER (ORDER BY s.cgpa DESC, s.student_id) AS tie_draw
    FROM students s
    WHERE s.usn LIKE 'DEMO-USN-%'
) AS roster
WHERE @demo_cycle_id IS NOT NULL;

INSERT INTO cycle_courses (cycle_id, course_id, course_code, course_name, description, capacity)
SELECT @demo_cycle_id, c.course_id, c.course_code, c.course_name, c.description, c.capacity
FROM courses c
WHERE @demo_cycle_id IS NOT NULL;

INSERT INTO cycle_choices (cycle_id, student_id, course_id, preference_rank)
SELECT @demo_cycle_id, roster.student_id, offering.course_id,
       MOD(
           offering.course_rank + offering_count.course_count - MOD(roster.student_rank, offering_count.course_count),
           offering_count.course_count
       ) + 1
FROM (
    SELECT s.student_id, ROW_NUMBER() OVER (ORDER BY s.student_id) AS student_rank
    FROM students s
    WHERE s.usn LIKE 'DEMO-USN-%'
) AS roster
CROSS JOIN (
    SELECT c.course_id, ROW_NUMBER() OVER (ORDER BY c.course_code) AS course_rank
    FROM courses c
) AS offering
CROSS JOIN (
    SELECT COUNT(*) AS course_count FROM courses
) AS offering_count
WHERE @demo_cycle_id IS NOT NULL;
