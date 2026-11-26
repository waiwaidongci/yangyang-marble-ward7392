import unittest

from src.domain.fixtures import demo_rows
from src.domain.procurement import (
    assert_downloadable,
    begin_trial,
    change_quote_prices,
    complete_trial,
    new_procurement_state,
    plan_procurement,
)
from src.domain.project import analyze


def tight_piece(prefix, long_mm, short_mm, tone, count=3):
    return [{'id': f'{prefix}-{i}', 'long_mm': long_mm + i * 0.01,
             'short_mm': short_mm, 'tone_lstar': tone} for i in range(count)]


class ProcurementDomainTests(unittest.TestCase):
    def setUp(self):
        self.result = analyze(demo_rows(), {})
        self.boxes = [
            {'box_id': 'B1', 'price': 10, 'pieces': tight_piece('B1', 118, 75, 96)},
            {'box_id': 'B2', 'price': 20, 'pieces': tight_piece('B2', 204, 129, 83)},
        ]

    def test_cheapest_box_creates_fourth_class_kit(self):
        plan = plan_procurement(self.result, self.boxes, 4)
        self.assertTrue(plan['feasible'])
        self.assertEqual(plan['box_ids'], ['B1'])
        self.assertEqual(plan['total_price'], 10)
        self.assertEqual(plan['class_ready_kits'], 4)
        self.assertTrue(plan['preserved'])

    def test_fifth_kit_needs_both_boxes(self):
        plan = plan_procurement(self.result, self.boxes, 5)
        self.assertTrue(plan['feasible'])
        self.assertEqual(plan['box_ids'], ['B1', 'B2'])
        self.assertEqual(plan['total_price'], 30)
        self.assertEqual(plan['class_ready_kits'], 5)

    def test_no_solution(self):
        plan = plan_procurement(self.result, self.boxes, 6)
        self.assertFalse(plan['feasible'])
        self.assertEqual(plan['status'], 'no_solution')
        self.assertEqual(plan['box_ids'], [])

    def test_at_most_eight_quotes(self):
        with self.assertRaises(ValueError):
            plan_procurement(self.result, [
                {'box_id': i, 'price': i, 'pieces': tight_piece(f'B{i}', 118, 75, 96)}
                for i in range(9)
            ], 4)

    def test_losing_box_price_change_invalidates_and_old_trial_cannot_download(self):
        plan = plan_procurement(self.result, self.boxes, 4, quote_version=1)
        state = new_procurement_state(quote_version=1)
        state = begin_trial(state, trial_id='t1')
        completed = complete_trial(state, 't1', plan)
        assert_downloadable(completed, 't1')

        changed = change_quote_prices(completed, {'B2': 999})
        self.assertEqual(changed['quote_version'], 2)
        self.assertFalse(changed['download_allowed'])

        # Delayed completion carrying the old revision must not re-enable download.
        stale = complete_trial(changed, 't1', plan, quote_version=1)
        self.assertFalse(stale['download_allowed'])
        with self.assertRaises(ValueError):
            assert_downloadable(stale, 't1')

        stale = begin_trial(stale, trial_id='t2')
        renewed = complete_trial(stale, 't2', plan, quote_version=2)
        self.assertTrue(renewed['download_allowed'])
        assert_downloadable(renewed, 't2')


if __name__ == '__main__':
    unittest.main()
