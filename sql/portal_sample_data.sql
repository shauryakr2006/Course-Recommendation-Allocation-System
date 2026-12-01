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

INSERT IGNORE INTO courses (course_code, course_name, description, capacity) VALUES
('24CS540', 'Artificial Intelligence', 'Foundations and applications of artificial intelligence.', 3),
('24CS551', 'Image Processing', 'Techniques for digital image analysis and processing.', 4),
('24CS560', 'Cloud Computing', 'Cloud platforms, services, and distributed application design.', 2),
('24CS570', 'Competitive Programming', 'Algorithmic problem solving and programming contest practice.', 3),
('24CS581', 'Deep Learning & Neural Networks', 'Neural network architectures and deep learning applications.', 3),
('24CS582', 'Cyber Security & Ethical Hacking', 'Security principles, threat analysis, and defensive testing.', 4),
('24CS583', 'Full-Stack Web Development', 'Design and implementation of modern end-to-end web applications.', 5);
