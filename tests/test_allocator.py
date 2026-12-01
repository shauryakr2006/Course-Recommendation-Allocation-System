import unittest
from decimal import Decimal

from app.allocator import allocate


class TestAllocator(unittest.TestCase):
    def test_merit_floor_tiebreak_and_cutoffs(self):
        courses = [
            {"course_id": 1, "course_code": "CS101", "capacity": 1, "min_cgpa_required": Decimal("8.00")},
            {"course_id": 2, "course_code": "CS102", "capacity": 2, "min_cgpa_required": Decimal("6.50")},
        ]
        roster = [
            {"student_id": 10, "cgpa": Decimal("9.00"), "tie_draw": 2},
            {"student_id": 11, "cgpa": Decimal("9.00"), "tie_draw": 1},
            {"student_id": 12, "cgpa": Decimal("7.50"), "tie_draw": 3},
        ]
        rankings = {
            10: [1, 2],
            11: [1, 2],
            12: [1, 2],
        }

        awards, cutoffs = allocate(roster, courses, rankings)
        by_student = {a["student_id"]: a for a in awards}

        # Student 11 has better tie_draw=1 at 9.00 CGPA, gets CS101 (capacity 1)
        self.assertEqual(by_student[11]["course_id"], 1)
        self.assertEqual(by_student[11]["status"], "ALLOTTED")

        # Student 10 loses tie_draw to 11, falls back to CS102
        self.assertEqual(by_student[10]["course_id"], 2)
        self.assertIn("were full", by_student[10]["explanation"])

        # Student 12 is below 8.00 floor for CS101, gets CS102
        self.assertEqual(by_student[12]["course_id"], 2)
        self.assertIn("Below CGPA floor", by_student[12]["explanation"])

        # Both courses are full -> cutoffs equal lowest admitted CGPA
        self.assertEqual(cutoffs[1], Decimal("9.00"))
        self.assertEqual(cutoffs[2], Decimal("7.50"))

    def test_unfilled_course_cutoff_and_unallotted_student(self):
        courses = [
            {"course_id": 1, "course_code": "CS101", "capacity": 3, "min_cgpa_required": Decimal("7.00")},
        ]
        roster = [
            {"student_id": 1, "cgpa": Decimal("8.50"), "tie_draw": 1},
            {"student_id": 2, "cgpa": Decimal("6.40"), "tie_draw": 2},
        ]
        rankings = {1: [1], 2: [1]}

        awards, cutoffs = allocate(roster, courses, rankings)
        by_student = {a["student_id"]: a for a in awards}

        self.assertEqual(by_student[1]["status"], "ALLOTTED")
        self.assertEqual(by_student[2]["status"], "UNALLOTTED")
        self.assertIsNone(by_student[2]["course_id"])
        # Unfilled course cutoff equals its min_cgpa_required floor
        self.assertEqual(cutoffs[1], Decimal("7.00"))


if __name__ == "__main__":
    unittest.main()
