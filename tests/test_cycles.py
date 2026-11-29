import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock

from web import cycles


class AllocationTests(unittest.TestCase):
    def setUp(self):
        self.courses = [dict(course_id=i, course_code=f'C{i}', capacity=n)
                        for i, n in [(20, 1), (10, 2), (30, 4)]]
        self.roster = [dict(student_id=sid, tie_draw=draw, cgpa=Decimal(cgpa))
                       for sid, draw, cgpa in [(1, 3, '8.90'), (2, 2, '8.90'), (3, 1, '8.80')]]
        self.orders = {1: [20, 10, 30], 2: [20, 10, 30], 3: [10, 30, 20]}

    def test_merit_then_frozen_draw_then_highest_available_choice(self):
        awards, cutoffs = cycles.allocate(self.roster, self.courses, self.orders)
        self.assertEqual([(a['student_id'], a['course_id'], a['preference_rank']) for a in awards],
                         [(2, 20, 1), (1, 10, 2), (3, 10, 1)])
        self.assertIn('C20', awards[1]['explanation'])
        self.assertEqual(cutoffs, {10: Decimal('8.80'), 20: Decimal('8.90'), 30: None})
        self.assertEqual((awards, cutoffs), cycles.allocate(self.roster[::-1], self.courses[::-1], self.orders))

    def test_partial_estimate_cannot_consume_seats_or_influence_final_run(self):
        partial, estimate = cycles.allocate(self.roster[:1], self.courses, self.orders)
        self.assertEqual(partial[0]['course_id'], 20)
        self.assertIsNone(estimate[10])
        awards, _ = cycles.allocate(self.roster, self.courses, self.orders)
        self.assertEqual(next(a['course_id'] for a in awards if a['student_id'] == 1), 10)

    def test_rankings_must_be_permutations(self):
        for invalid in (None, [], [20, 10], [20, 10, 10], [20, 10, 99], ['20', 10, 30]):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'exactly once'):
                cycles.allocate(self.roster, self.courses, {**self.orders, 1: invalid})

    def test_insufficient_seats_block_instead_of_returning_partial_result(self):
        with self.assertRaisesRegex(ValueError, '2 additional seat'):
            cycles.allocate(self.roster, self.courses[:1], self.orders)


class DeadlineTests(unittest.TestCase):
    def test_submission_rejected_at_exact_deadline_and_no_deletion(self):
        now = datetime(2026, 4, 1, 10)
        cur = Mock()
        cur.fetchone.side_effect = [{'status': 'open', 'deadline': now}, {'db_now': now}]
        with self.assertRaisesRegex(ValueError, 'closed'):
            cycles.submit(cur, 2, 1, [10])
        self.assertFalse(any('DELETE' in call.args[0] for call in cur.execute.call_args_list))

    def test_finalization_permits_exact_deadline_but_blocks_incomplete_roster(self):
        now = datetime(2026, 4, 1, 10)
        cur = Mock()
        cur.fetchone.side_effect = [{'status': 'open', 'deadline': now}, {'db_now': now}]
        cur.fetchall.side_effect = [[{'submitted_at': None}], [{'capacity': 1}], []]
        with self.assertRaisesRegex(ValueError, '1 student'):
            cycles.finalize(cur, 2)
        cur.executemany.assert_not_called()

    def test_publication_is_idempotent_and_cannot_start_early(self):
        cur = Mock()
        cur.fetchone.return_value = {'status': 'finalized'}
        self.assertEqual(cycles.finalize(cur, 7), 7)
        self.assertEqual(cur.execute.call_count, 1)
        now = datetime(2026, 4, 1, 10)
        cur.fetchone.side_effect = [{'status': 'open', 'deadline': now + timedelta(microseconds=1)}, {'db_now': now}]
        with self.assertRaisesRegex(ValueError, 'before the deadline'):
            cycles.finalize(cur, 7)
        cur.executemany.assert_not_called()


if __name__ == '__main__':
    unittest.main()
