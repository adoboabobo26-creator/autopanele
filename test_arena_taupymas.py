"""Run with python test_arena_taupymas.py. Arena energy saved for the car boost: no browser or network."""
import time
import unittest
from unittest.mock import patch
import autopanele as A

NOW = 1_800_000_000.0


class BoostSavingTest(unittest.TestCase):
    def setUp(self):
        self.patches = [
            patch.object(A.time, "time", return_value=NOW),
            patch.object(A.ctl, "enabled", ["masina", "dvikovos"]),
            patch.object(A, "header", {}),
            patch.object(A, "state", {}),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def setup(self, max_energy, regen_sec, boost_in_sec=None, ready=False, active_in_sec=0):
        A.header["arena"] = {"now": 0, "max": max_energy}
        A.state["regen"] = {"arena": [regen_sec]}
        A.state["car"] = {"ready": ready, "ready_at": None if boost_in_sec is None else NOW + boost_in_sec,
                          "active_until": NOW + active_in_sec}

    def test_users_example_hour_ahead_keeps_3_of_10(self):
        # 10 min per point, max 10, boost in 1 h: keep 3, so it builds to 9 by the boost.
        self.setup(10, 600, boost_in_sec=3600)
        self.assertEqual(A.arena_keep(), 3)

    def test_builds_up_to_max_minus_one_at_boost(self):
        # max 20, 15 min per point, boost in 2 h: 8 points will come back, so keep 11 -> 19 at the boost.
        self.setup(20, 900, boost_in_sec=2 * 3600)
        self.assertEqual(A.arena_keep(), 11)

    def test_uses_game_timer_to_land_exactly_on_max_minus_one(self):
        # 2 h 5 min to boost, next point in 3 min: points at +3, +18, ... +123 min = 9 points -> keep 10 -> 19.
        self.setup(20, 900, boost_in_sec=2 * 3600 + 300)
        A.header["arena"] = {"now": 10, "max": 20, "next": 180}
        A.header["t"] = time.monotonic()
        self.assertEqual(A.arena_keep(), 10)
        # next point in 10 min instead: points at +10, +25, ... +115 min = 8 points -> keep 11 -> 19.
        A.header["arena"]["next"] = 600
        self.assertEqual(A.arena_keep(), 11)

    def test_without_timer_counts_whole_points_only(self):
        self.setup(20, 900, boost_in_sec=2 * 3600 + 300)
        self.assertEqual(A.arena_keep(), 11)

    def test_far_from_boost_spends_everything(self):
        self.setup(20, 900, boost_in_sec=6 * 3600)
        self.assertEqual(A.arena_keep(), 0)

    def test_boost_ready_keeps_max_minus_one(self):
        self.setup(20, 900, ready=True)
        self.assertEqual(A.arena_keep(), 19)

    def test_boost_active_spends_everything(self):
        self.setup(20, 900, boost_in_sec=3600, active_in_sec=1800)
        self.assertEqual(A.arena_keep(), 0)

    def test_saving_wait_comes_back_at_boost_not_every_few_minutes(self):
        self.setup(20, 900, boost_in_sec=40 * 60)
        self.assertEqual(A.arena_keep_wait(), 40 * 60)
        self.setup(20, 900, boost_in_sec=3 * 3600)
        self.assertEqual(A.arena_keep_wait(), A.ENERGY_MAX_WAIT_MIN * 60)

    def test_energy_above_keep_still_triggers_arena(self):
        # Got 15 energy from prizes while keep is 11: the extra 4 should be fought, not left waiting.
        self.setup(20, 900, boost_in_sec=2 * 3600)
        with patch.object(A, "schedule", {"dvikovos": NOW + 3600, "konkursas": NOW + 3600}), \
             patch.object(A, "energy_watch_fired", {}):
            A.energy_watch({"arena": {"now": 15, "max": 20}})
            self.assertEqual(A.schedule["dvikovos"], NOW)


if __name__ == "__main__":
    unittest.main()
