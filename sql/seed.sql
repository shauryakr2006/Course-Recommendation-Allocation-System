USE elective_portal;

INSERT IGNORE INTO tags (tag_name) VALUES
    ('Programming'),
    ('AI / ML'),
    ('Cloud & Systems'),
    ('Theory-Heavy'),
    ('Project-Based'),
    ('Scoring');

INSERT IGNORE INTO courses (course_code, course_name, description, credits, capacity, min_cgpa_required) VALUES
    ('24CS551', 'Applied Machine Learning', 'Supervised and unsupervised learning pipelines with Python.', 3, 30, 7.50),
    ('24CS552', 'Cloud & Distributed Systems', 'Containers, replication, consensus, and fault tolerance.', 3, 30, 7.00),
    ('24CS553', 'Full-Stack Web Engineering', 'Modern APIs, relational persistence, and reactive frontends.', 3, 40, 6.00),
    ('24CS554', 'Algorithmic Problem Solving', 'Advanced graph, DP, and competitive programming techniques.', 3, 25, 7.00),
    ('24CS555', 'Information Security & Cryptography', 'Applied cryptography, web security, and threat modeling.', 3, 35, 6.50);

INSERT IGNORE INTO course_tag_map (course_id, tag_id)
SELECT c.course_id, t.tag_id
FROM courses c
JOIN tags t ON (
    (c.course_code = '24CS551' AND t.tag_name IN ('AI / ML', 'Programming', 'Project-Based')) OR
    (c.course_code = '24CS552' AND t.tag_name IN ('Cloud & Systems', 'Project-Based')) OR
    (c.course_code = '24CS553' AND t.tag_name IN ('Programming', 'Project-Based', 'Scoring')) OR
    (c.course_code = '24CS554' AND t.tag_name IN ('Programming', 'Theory-Heavy')) OR
    (c.course_code = '24CS555' AND t.tag_name IN ('Theory-Heavy', 'Scoring'))
);
