"""Run with python test_sargas.py. What resets the "stuck" alert timer: no browser or network."""
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A

NOW = 1_800_000_000.0
OLD = NOW - 3 * 3600


class StuckAlertTimerTest(unittest.TestCase):
    def setUp(self):
        self.patches = [
            patch.object(A.time, "time", return_value=NOW),
            patch.object(A, "progress", {"t": OLD}),
            patch.object(A, "header", {"arena": {"now": 4, "max": 10}}),
            patch.object(A, "state", {}),
            patch.object(A, "wait_for", return_value=True),
            patch.object(A, "read_header"),
            patch.object(A, "spend"),
            patch.object(A, "nap"),
            patch.object(A, "random_delay"),
            patch.object(A, "click"),
            patch.object(A, "count"),
            patch.object(A, "visible", return_value=True),
            patch.object(A, "pair_ids", return_value=("1", "2")),
            patch.object(A, "pending_duel", return_value=True),
            patch.object(A, "vote_now", return_value=True),
        ]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    def arena(self, boost_at):
        with patch.object(A, "number", return_value=4), patch.object(A, "arena_keep", return_value=4), \
             patch.object(A, "arena_targets", return_value=[(boost_at, "populiarumo priedams")]):
            A.duels_visit(MagicMock())
        A.spend.assert_not_called()

    def judge(self, energies):
        """energies: BP energy at each reading; the last value repeats."""
        left = list(energies)

        def number(page, sel):
            if sel == A.SEL_BP_ENERGY:
                return left.pop(0) if len(left) > 1 else left[0]
            return 10
        with patch.object(A, "number", side_effect=number):
            A.bp_judge_all(MagicMock())

    def test_saving_for_a_coming_boost_is_not_stuck(self):
        self.arena(NOW + 3600)
        self.assertEqual(A.progress["t"], NOW)

    def test_saving_for_an_overdue_boost_can_still_alert(self):
        self.arena(NOW - 60)
        self.assertEqual(A.progress["t"], OLD)

    def test_bp_energy_spent_is_progress(self):
        self.judge([5, 3, 3, 1])
        self.assertEqual(A.progress["t"], NOW)

    def test_bp_energy_not_dropping_can_still_alert(self):
        self.judge([5])
        self.assertEqual(A.progress["t"], OLD)


if __name__ == "__main__":
    unittest.main()
