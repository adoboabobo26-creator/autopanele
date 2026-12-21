"""Run with python test_kartojami_dovanos.py. Repeatable events (untested types first) and gift purchase check. No browser."""
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A


class EventTypesTest(unittest.TestCase):
    def setUp(self):
        patch.object(A, "state", {}).start()
        patch.object(A, "save_state").start()
        patch.object(A, "stats", {"total": {"map_opened": 5, "dice_games": 3}}).start()
        self.log = patch.object(A.log, "info").start()
        patch.object(A.log, "warning").start()

    def tearDown(self):
        patch.stopall()

    def test_untested_means_no_play_counters(self):
        self.assertFalse(A.event_type_untested("map"))
        self.assertTrue(A.event_type_untested("solitaire"))
        self.assertTrue(A.event_type_untested("gifts"))
        self.assertFalse(A.event_type_untested("calendar"))  # not a repeatable game type

    def test_every_handler_has_play_counters(self):
        self.assertEqual(set(A.EVENT_PLAYED_KEYS), set(A.FLASHBACK_PLAYABLE))

    def test_all_events_filter_is_not_reported_missing(self):
        A.note_event_types({"all-events": "Visi žaidimai", "map": "Žemėlapiai", "solitaire": "Soliteris"})
        text = " ".join(str(c.args) for c in self.log.call_args_list)
        self.assertIn("Moka visus", text)
        self.assertIn("solitaire", text)
        self.assertNotIn("all-events", A.state["event_types_all"])

    def test_old_saved_list_is_cleaned_once(self):
        A.state["event_types_all"] = {"all-events": "Visi žaidimai", "map": "Žemėlapiai"}
        A.note_event_types({"all-events": "Visi žaidimai", "map": "Žemėlapiai"})
        self.assertEqual(self.log.call_count, 1)
        A.note_event_types({"map": "Žemėlapiai"})
        self.assertEqual(self.log.call_count, 1)  # nothing new – no repeat


class GiftBoughtTest(unittest.TestCase):
    def setUp(self):
        patch.object(A, "nap").start()
        self.shown = set()
        patch.object(A, "visible", side_effect=lambda page, sel: sel in self.shown).start()
        self.cups = []
        self.page = MagicMock()
        self.page.evaluate.side_effect = lambda js, *a: {"cupcakes": self.cups.pop(0) if self.cups else 150}

    def tearDown(self):
        patch.stopall()

    def test_cupcakes_dropping_counts_as_bought(self):
        self.cups = [150, 150, 6]
        self.assertEqual(A.gifts_wait_bought(self.page, 150), "cupcakes")

    def test_rewards_screen(self):
        self.shown.add(A.GIFT_REWARDS_SEL)
        self.assertEqual(A.gifts_wait_bought(self.page, 150), "opened")

    def test_purchase_popup(self):
        self.shown.add(".gifts-purchase-popup-wrapper")
        self.assertEqual(A.gifts_wait_bought(self.page, 150), "popup")

    def test_nothing_happened(self):
        self.assertIsNone(A.gifts_wait_bought(self.page, 150, timeout=2))


if __name__ == "__main__":
    unittest.main()
