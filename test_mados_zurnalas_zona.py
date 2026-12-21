"""Run with python test_mados_zurnalas_zona.py. Fashion magazine: zone time is bought so one zone is finished. No browser."""
import time
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A

NOW = 1_800_000_000.0


def zone(left_min=20, emeralds=20, credits=0, can=True, zid=7):
    return {"id": zid, "name": "Z", "zone_active_until_time": int(NOW + left_min * 60),
            "additional_time_info": {"can_buy_time": can, "duration": 4 * 3600,
                                     "price": {"emeralds": emeralds, "credits": credits}}}


class Spy:
    def __init__(self, bodies):
        self.items, self.bodies = [], list(bodies)

    def wait(self, op, start, timeout=10):
        return self.bodies.pop(0) if self.bodies else None


def ok_body(until=NOW + 4 * 3600 + 1200):
    return {"data": {"fashionmagazine": {"ExtendTimeInZoneMutation": {
        "status": 1, "zone_active_until_time": int(until),
        "additional_time_info": {"can_buy_time": True, "duration": 4 * 3600, "price": {"emeralds": 25}}}}}}


class ExtendTest(unittest.TestCase):
    def setUp(self):
        self.btn = MagicMock()
        self.btn.text_content.return_value = "Pratęsti laiką"
        self.btn.query_selector.return_value = None
        self.page = MagicMock()
        self.page.evaluate.return_value = None
        self.patches = [
            patch.object(A.time, "time", return_value=NOW),
            patch.object(A, "state", {"fm_daily_emeralds": 250}),
            patch.object(A, "game_day", return_value="d"),
            patch.object(A, "save_state"),
            patch.object(A, "press"), patch.object(A, "click"), patch.object(A, "want_html"),
            patch.object(A, "reserve_allows", return_value=True),
            patch.object(A, "fm_credits", return_value=100),
            patch.object(A, "visible_elements", side_effect=lambda page, sel: [self.btn]),
        ]
        for p in self.patches:
            p.start()
        self.count = patch.object(A, "count").start()
        self.log = patch.object(A.log, "info").start()

    def tearDown(self):
        patch.stopall()

    def logged(self):
        return " ".join(str(c.args) for c in self.log.call_args_list)

    def test_extends_for_emeralds(self):
        res = A.fm_extend(self.page, Spy([ok_body()]), zone(), 100)
        self.assertTrue(res)
        self.assertGreater(A.fm_time_left(res), 4 * 3600)
        self.assertEqual(A.fm_spent_today(), 20)
        self.count.assert_called_once()

    def test_confirm_popup_is_pressed(self):
        self.page.evaluate.return_value = "Taip"
        res = A.fm_extend(self.page, Spy([None, ok_body()]), zone(), 100)
        self.assertTrue(res)
        A.click.assert_called_once_with(self.page, "[data-ap-fm-confirm]")

    def test_never_pays_diamonds(self):
        self.assertIsNone(A.fm_extend(self.page, Spy([ok_body()]), zone(credits=5, emeralds=0), 100))
        A.press.assert_not_called()
        self.assertIn("deimant", self.logged())

    def test_diamond_button_not_pressed(self):
        self.btn.query_selector.return_value = object()
        self.assertIsNone(A.fm_extend(self.page, Spy([ok_body()]), zone(), 100))
        A.press.assert_not_called()

    def test_reasons_are_logged_once(self):
        z = zone(can=False)
        A.fm_extend(self.page, Spy([]), z, 100)
        A.fm_extend(self.page, Spy([]), z, 100)
        self.assertEqual(sum("nepratęstas" in str(c.args) for c in self.log.call_args_list), 1)

    def test_daily_limit_blocks_and_says_so(self):
        A.state["fm_spent"] = {"day": "d", "em": 240}
        self.assertIsNone(A.fm_extend(self.page, Spy([ok_body()]), zone(), 100))
        self.assertIn("dienos rib", self.logged())

    def test_diamonds_dropped_stops_task(self):
        A.fm_credits.return_value = 90
        self.assertIs(A.fm_extend(self.page, Spy([ok_body()]), zone(), 100), False)
        self.assertEqual(A.state["fm_daily_emeralds"], 0)

    def test_moves_leave_room_for_extension(self):
        self.assertEqual(A.fm_extend_reserve(zone(emeralds=20)), 20)
        self.assertEqual(A.fm_extend_reserve(zone(credits=5)), 0)
        self.assertEqual(A.fm_extend_reserve(zone(can=False)), 0)


if __name__ == "__main__":
    unittest.main()
