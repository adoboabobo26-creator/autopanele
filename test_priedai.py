"""Run with python test_priedai.py. Popularity boosters used when arena energy is saved up: no browser or network."""
import time
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A

NOW = 1_800_000_000.0


def booster(stat="style", owned=5, bonus=30, hours=8, bid=1):
    return {"id": bid, "stat": stat, "bonus": bonus, "hours": hours, "owned": owned, "avail": True,
            "price": 0, "buyCur": "", "confirm": False}


class HoldTest(unittest.TestCase):
    def setUp(self):
        self.page = MagicMock()
        self.active, self.boosters = {}, [booster()]
        self.page.evaluate.side_effect = lambda js, *a: self.active if js is A.BOOST_ACTIVE_JS else self.boosters
        self.used = MagicMock(return_value=8 * 3600)
        for p in (patch.object(A.time, "time", return_value=NOW),
                  patch.object(A.ctl, "enabled", ["priedai", "dvikovos", "masina"]),
                  patch.object(A, "header", {"arena": {"now": 1, "max": 10, "next": 300}, "t": time.monotonic()}),
                  patch.object(A, "state", {"regen": {"arena": [900]}}),
                  patch.object(A, "schedule", {"dvikovos": NOW + 3600, "priedai": NOW}),
                  patch.object(A, "stats", {"total": {}}), patch.object(A, "session_stats", {}),
                  patch.object(A, "open_page"), patch.object(A, "wait_for", return_value=True),
                  patch.object(A, "click"), patch.object(A, "press"), patch.object(A, "nap"),
                  patch.object(A, "random_delay"), patch.object(A, "save_state"),
                  patch.object(A, "boost_use", self.used)):
            p.start()
            self.addCleanup(p.stop)

    def test_saves_energy_first_then_uses(self):
        wait = A.boosters_task(self.page)
        self.used.assert_not_called()
        self.assertEqual(wait, 300 + 7 * 900)                 # 1 -> 9 of 10
        self.assertEqual(A.arena_targets(), [(NOW + wait, "populiarumo priedams")])
        A.header["arena"]["now"] = 9
        A.state["boost_plan_at"] = NOW                        # the planned moment has come
        self.assertEqual(A.arena_keep(), 9)                   # arena still waits for the boosters
        A.boosters_task(self.page)
        self.used.assert_called_once()
        self.assertEqual(A.arena_keep(), 0)
        self.assertEqual(A.schedule["dvikovos"], NOW)         # saved energy is fought right away

    def test_early_visit_keeps_plan(self):
        A.state["boost_plan_at"] = NOW + 1000
        self.assertEqual(A.boosters_task(self.page), 1000)
        self.used.assert_not_called()

    def test_quest_does_not_wait(self):
        A.state["boost_plan_at"] = NOW + 1000
        A.boosters_task(self.page, force=True)
        self.used.assert_called_once()
        self.assertNotIn("boost_plan_at", A.state)

    def test_no_boosters_above_reserve_means_no_saving(self):
        self.boosters = [booster(owned=2)]
        A.boosters_task(self.page)
        self.assertNotIn("boost_plan_at", A.state)
        self.assertEqual(A.arena_keep(), 0)

    def test_running_booster_is_not_a_reason_to_save(self):
        self.active = {"beauty": 30}
        A.boosters_task(self.page)
        self.used.assert_called_once()

    def test_boosters_ending_soon_are_waited_for_so_all_start_together(self):
        self.active = {"beauty": 62}
        A.state["boost_until"] = {"beauty": NOW + 2 * 3600}
        self.assertEqual(A.boosters_task(self.page), 2 * 3600 + 60)
        self.used.assert_not_called()
        A.state["boost_until"] = {"beauty": NOW + 6 * 3600}   # too long to leave the rest unboosted
        A.boosters_task(self.page)
        self.used.assert_called_once()

    def test_unknown_end_time_is_not_waited_for(self):
        self.active = {"beauty": 62}
        A.boosters_task(self.page)
        self.assertEqual(A.state["boost_until_unknown"], ["beauty"])
        self.used.reset_mock()
        A.boosters_task(self.page)
        self.used.assert_called_once()

    def test_bonuses_go_before_arena(self):
        due = [n for n in A.TASKS if n in ("dvikovos", "priedai", "masina", "butas")]
        due.sort(key=lambda n: n not in A.BONUS_FIRST)
        self.assertEqual(due, ["masina", "priedai", "dvikovos", "butas"])

    def test_waits_for_car_bonus_when_it_is_close(self):
        A.state["car"] = {"ready_at": NOW + 3 * 3600}
        self.assertEqual(A.boost_hold_sec(), 3 * 3600)
        A.state["car"] = {"ready_at": NOW + 9 * 3600}
        self.assertEqual(A.boost_hold_sec(), 300 + 7 * 900)

    def test_never_holds_too_long(self):
        A.header["arena"].update(max=40)
        self.assertEqual(A.boost_hold_sec(), A.BOOST_HOLD_MAX_SEC)

    def test_failed_plan_releases_energy(self):
        A.state["boost_plan_at"] = NOW - A.BOOST_PLAN_STALE_SEC - 1
        self.assertEqual(A.arena_keep(), 0)

    def test_module_off_releases_energy(self):
        A.state["boost_plan_at"] = NOW + 1000
        A.ctl.enabled = ["dvikovos"]
        self.assertEqual(A.arena_keep(), 0)

    def test_arena_visit_while_saving(self):
        A.state["boost_plan_at"] = NOW + 600
        with patch.object(A, "number", return_value=5), patch.object(A, "spend") as spend:
            A.duels_visit(self.page)
        spend.assert_not_called()


if __name__ == "__main__":
    unittest.main()
