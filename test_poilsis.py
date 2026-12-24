"""Run with python test_poilsis.py. Between jobs the hidden browser leaves the game page. No browser or network."""
import time
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A

GAME = A.BASE_URL + "/events/solitaire.php?event_id=1"


def page_at(url):
    page = MagicMock()
    page.url = url
    page.is_closed.return_value = False

    def goto(address, **_):
        page.url = address
    page.goto.side_effect = goto
    return page


class ParkTest(unittest.TestCase):
    def wait(self, page, due_in, headless=True):
        """The bot waits for a job due in so many seconds; the wait itself ends after three looks at the clock."""
        naps = []

        def nap(_):
            naps.append(1)
            if len(naps) == 3:
                raise A.QuitRequested
        with patch.object(A, "nap", side_effect=nap), patch.object(A, "check_new_day"), \
             patch.object(A, "schedule", {"dvikovos": time.time() + due_in}), \
             patch.object(A.ctl, "enabled", ["dvikovos"]), patch.object(A.ctl, "headless", headless), \
             patch.object(A.ctl, "run_all", False), patch.object(A.ctl, "closing", False), patch.object(A.ctl, "status", ""):
            self.assertRaises(A.QuitRequested, A.wait_until_next, page)

    def test_hidden_browser_leaves_the_game_once(self):
        page = page_at(GAME)
        self.wait(page, 600)
        page.goto.assert_called_once()
        self.assertEqual(page.url, "about:blank")

    def test_job_due_in_a_moment_keeps_the_page(self):
        page = page_at(GAME)
        self.wait(page, A.PARK_MIN_SEC - 5)
        page.goto.assert_not_called()

    def test_visible_browser_is_never_blanked(self):
        page = page_at(GAME)
        self.wait(page, 600, headless=False)
        page.goto.assert_not_called()

    def test_failing_to_leave_is_not_an_error(self):
        page = page_at(GAME)
        page.goto.side_effect = A.PlaywrightError("net::ERR_ABORTED")
        self.wait(page, 600)
        page.goto.assert_called_once()

    def test_nothing_switched_on_still_leaves_the_page(self):
        page = page_at(GAME)
        with patch.object(A.ctl, "enabled", []), patch.object(A.ctl, "headless", True):
            A.park_page(page)
        self.assertEqual(page.url, "about:blank")

    def test_energy_is_read_again_after_the_player_returns_control(self):
        page = page_at("about:blank")
        with patch.object(A, "nap"), patch.object(A, "read_header") as read:
            A.refresh_header(page)
        self.assertEqual(page.url, A.BASE_URL + "/welcome.php")
        read.assert_called_once_with(page)

    def test_refresh_reloads_a_game_page_as_before(self):
        page = page_at(GAME)
        with patch.object(A, "nap"), patch.object(A, "read_header") as read:
            A.refresh_header(page)
        page.reload.assert_called_once()
        page.goto.assert_not_called()
        read.assert_called_once_with(page)


if __name__ == "__main__":
    unittest.main()
