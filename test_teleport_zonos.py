"""Run with python test_teleport_zonos.py. Teleport zone choice: one zone at a time, locked zones skipped. No browser."""
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A


def Z(i, name, have, total=37, locked=False, button=True, paid=False):
    return dict(i=i, name=name, have=have, total=total, locked=locked, button=button, paid=paid, active=True)


class PickZoneTest(unittest.TestCase):
    def test_default_is_one_zone_at_a_time(self):
        self.assertEqual(A.TELEPORT_ZONE, "viena")

    def test_fresh_event_starts_with_first_zone(self):
        zs = [Z(0, "A", 0), Z(1, "B", 0), Z(2, "C", 0)]
        self.assertEqual(A.tp_pick_zone(zs)["name"], "A")

    def test_keeps_going_back_to_started_zone(self):
        zs = [Z(0, "A", 0), Z(1, "B", 12), Z(2, "C", 0)]
        self.assertEqual(A.tp_pick_zone(zs)["name"], "B")
        self.assertEqual(A.tp_pick_zone(zs, "lygiai")["name"], "A")  # old even-spread mode

    def test_finished_zone_moves_on(self):
        zs = [Z(0, "A", 37), Z(1, "B", 0), Z(2, "C", 0)]
        self.assertEqual(A.tp_pick_zone(zs)["name"], "B")

    def test_locked_zones_skipped_in_every_mode(self):
        zs = [Z(0, "A", 37), Z(1, "B", 0, locked=True), Z(2, "C", 4)]
        for mode in ("viena", "lygiai", "pirma"):
            self.assertEqual(A.tp_pick_zone(zs, mode)["name"], "C")

    def test_nothing_left(self):
        self.assertIsNone(A.tp_pick_zone([Z(0, "A", 37), Z(1, "B", 0, locked=True)]))
        self.assertIsNone(A.tp_pick_zone([Z(0, "?", None, total=None)]))


class TravelTest(unittest.TestCase):
    def run_travel(self, zones, timer=None):
        page = MagicMock()
        page.evaluate.side_effect = lambda js, *a: zones if js == A.TP_ZONES_JS else timer if js == A.TP_TIMER_JS else None
        with patch.object(A, "nap"), patch.object(A, "count") as cnt:
            res = A.teleport_travel(page)
        return res, cnt

    def test_travels_to_started_zone(self):
        (ok, _), cnt = self.run_travel([Z(0, "A", 0), Z(1, "B", 9)])
        self.assertTrue(ok)
        cnt.assert_any_call("teleport_trips", note="B")

    def test_paid_trip_not_taken(self):
        (ok, wait), cnt = self.run_travel([Z(0, "A", 3, paid=True)])
        self.assertFalse(ok)
        self.assertEqual(wait, 3600)
        self.assertNotIn("teleport_trips", [c.args[0] for c in cnt.call_args_list])

    def test_only_locked_left_waits(self):
        (ok, wait), _ = self.run_travel([Z(0, "A", 37), Z(1, "B", 0, locked=True)])
        self.assertFalse(ok)
        self.assertEqual(wait, 6 * 3600)


if __name__ == "__main__":
    unittest.main()
