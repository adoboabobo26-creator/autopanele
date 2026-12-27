"""
Run with python test_doleriai.py. Pets stop at the dollar limit, and the achievements badge is read as the game shows it
(the bot's own browser on made-up pages, no network).
"""
import tempfile
import time
import unittest
from unittest.mock import patch
import autopanele as A
import autopanele_moduliai as M

# The top of every game page, as on the saved pages of 17-25 December: the badge element is always there, also with 0 in it.
HEADER = """<html><body><script>function trainLoyalty(i) {
 localStorage.played = (+localStorage.played || 0) + 1; const b = document.querySelectorAll('.trainPet')[i];
 b.setAttribute('onclick', 'removeTrainingCooldown()');
 b.closest('.button-bubble-box').querySelector('.timer-pet').textContent = '01:50:00'; }</script><b id="lady-name-container">Bandymas</b><i id="current-level">41</i><i data-remaining-exp-to-level="500"></i>
<span id="player-dollars" class="currency-amount">%s</span>
<div class="achievements-icon-wrapper %s"><span class="claim-rewards-indicator"> %s </span>
<button data-perm="achievements_reward" class="icon-achievements">x</button></div>%s</body></html>"""
PET = """<div class="button-bubble-box"><div class="btn-container">
<button class="trainPet" data-price="%d" onclick="trainLoyalty(%d)"><span class="price-tag-dollars">Žaisti</span></button>
</div><span class="timer-pet"></span></div>"""


def pets_page(dollars, *prices):
    return HEADER % (dollars, "no-completed-achievements", 0, "".join(PET % (p, i) for i, p in enumerate(prices)))


class ShortNumberTest(unittest.TestCase):
    def test_numbers_as_the_game_writes_them(self):
        for text, value in (("8.74m", 8_740_000), ("10.39m", 10_390_000), ("5.00m", 5_000_000), ("850.2k", 850_200),
                            ("99,999", 99_999), ("1 234", 1234), ("0", 0), (" 7.5m ", 7_500_000)):
            self.assertEqual(A.short_number(text), value, text)

    def test_anything_else_is_unknown(self):
        for text in (None, "", "-", "abc", "m"):
            self.assertIsNone(A.short_number(text), repr(text))


class BrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.pw = A.sync_playwright().start()
        cls.browser, cls.page = A.launch_browser(cls.pw, cls.tmp.name + "/profile", True)
        cls.html = ""
        cls.page.route("**/*", lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=cls.html))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def setUp(self):
        self.state = {}
        self.counted = []
        for p in (patch.object(A, "state", self.state), patch.object(A, "save_state"), patch.object(A, "header", {}),
                  patch.object(A, "random_delay"), patch.object(A, "notify"),
                  patch.object(A, "count", side_effect=lambda key, *a, **k: self.counted.append(key)),
                  patch.object(A, "nap", side_effect=lambda sec: time.sleep(min(sec, 0.05)))):
            p.start()
            self.addCleanup(p.stop)

    def show(self, html):
        type(self).html = html
        self.page.goto(A.BASE_URL + "/welcome.php")
        self.page.evaluate("() => localStorage.clear()")
        A.read_header(self.page)


class PetsLimitTest(BrowserTest):
    def visit(self, dollars, *prices):
        """One pets visit. Returns (did it play, seconds until the next visit)."""
        self.show(pets_page(dollars, *(prices or (57_960,))))
        wait = A.pets_task(self.page)
        return bool(self.page.evaluate("() => localStorage.played")), wait

    def test_plays_while_there_is_more_than_the_limit(self):
        self.state["pets_dollar_reserve"] = 5_000_000
        self.assertTrue(self.visit("7.50m")[0])
        self.assertIn("pets_spent", self.counted)

    def test_stops_when_the_next_play_would_go_below_the_limit(self):
        self.state["pets_dollar_reserve"] = 5_000_000
        with self.assertLogs(A.log, "INFO") as seen:
            played, wait = self.visit("5.05m")
        self.assertFalse(played)
        self.assertNotIn("pets_spent", self.counted)
        self.assertIn("5 000 000", "\n".join(seen.output))
        self.assertTrue(1800 <= wait <= 4 * 3600, wait)

    def test_a_cheaper_pet_may_still_fit(self):
        self.state["pets_dollar_reserve"] = 5_000_000
        self.assertTrue(self.visit("5.05m", 57_960, 12_300)[0])

    def test_the_reason_is_not_repeated_every_visit_but_is_after_playing_again(self):
        self.state["pets_dollar_reserve"] = 5_000_000
        lines = lambda seen: sum("5 000 000" in x for x in seen.output)
        with self.assertLogs(A.log, "INFO") as seen:
            A.log.info("-")
            self.visit("5.05m")
            self.visit("5.04m")
        self.assertEqual(lines(seen), 1)
        self.visit("5.90m")
        with self.assertLogs(A.log, "INFO") as seen:
            self.visit("5.05m")
        self.assertEqual(lines(seen), 1)

    def test_no_limit_means_as_before(self):
        self.state["pets_dollar_reserve"] = 0
        self.assertTrue(self.visit("60,000")[0])

    def test_unknown_balance_is_not_spent_when_there_is_a_limit(self):
        self.state["pets_dollar_reserve"] = 5_000_000
        self.assertFalse(self.visit("?")[0])

    def test_first_start_with_a_lot_of_dollars_sets_the_limit(self):
        with self.assertLogs(A.log, "INFO") as seen:
            self.assertTrue(self.visit("7.50m")[0])
        self.assertEqual(self.state["pets_dollar_reserve"], 5_000_000)
        self.assertIn("5 000 000", "\n".join(seen.output))

    def test_first_start_with_fewer_dollars_changes_nothing(self):
        """A friend with 800 thousand: a 5 million limit would silently stop their pets for good."""
        self.assertTrue(self.visit("800.5k")[0])
        self.assertEqual(self.state["pets_dollar_reserve"], 0)

    def test_the_players_own_choice_is_kept(self):
        self.state["pets_dollar_reserve"] = 0
        self.visit("7.50m")
        self.assertEqual(self.state["pets_dollar_reserve"], 0)


class BadgeTest(BrowserTest):
    def badge(self, wrapper, number):
        self.show(HEADER % ("7.50m", wrapper, number, ""))
        return A.header["ach"]

    def test_zero_is_zero(self):
        """Read as 1 until 5.7.3, so the achievements were opened about 22 times a day for nothing."""
        self.assertEqual(self.badge("", "0"), 0)
        self.assertEqual(self.badge("no-completed-achievements", "0"), 0)

    def test_waiting_prizes_are_seen(self):
        self.assertEqual(self.badge("", "2"), 2)
        self.assertEqual(self.badge("", ""), 1)            # a lit badge without a number

    def test_achievements_are_not_opened_without_a_prize(self):
        self.state["ach_next"] = time.time() + 3600
        with patch.object(A, "season_rewards"), patch.object(A, "extra_wheel_spins"), \
                patch.object(A, "achievements_claim", return_value=[]) as claim:
            self.badge("no-completed-achievements", "0")
            with patch.dict(A.header, {"t": time.monotonic()}):
                A.season_task(self.page)
            claim.assert_not_called()
            self.badge("", "1")
            with patch.dict(A.header, {"t": time.monotonic()}):
                A.season_task(self.page)
            claim.assert_called_once()


class SettingTest(unittest.TestCase):
    def setUp(self):
        self.state = {}
        for p in (patch.object(A, "state", self.state), patch.object(A, "save_state"),
                  patch.object(A, "schedule", {}), patch.object(A.ctl, "enabled", list(M.ALL))):
            p.start()
            self.addCleanup(p.stop)

    def test_changed_in_the_window(self):
        self.assertIn("pets_dollar_reserve", [f[1] for f in M.FIELDS["augintiniai"]])
        cfg = M.read_current(A)
        cfg["pets_dollar_reserve"] = 3_000_000
        notes = M.apply(A, cfg)
        self.assertEqual(self.state["pets_dollar_reserve"], 3_000_000)
        self.assertEqual(M.read_current(A)["pets_dollar_reserve"], 3_000_000)
        self.assertEqual(A.schedule.get("augintiniai"), 0)              # checked soon, not at the next turn
        self.assertIn("3 000 000", "\n".join(notes))

    def test_another_setting_does_not_switch_the_automatic_limit_off(self):
        """The window may be used before the bot has seen the balance for the first time."""
        cfg = M.read_current(A)
        cfg["dice_daily_emeralds"] = 10
        M.apply(A, cfg)
        self.assertNotIn("pets_dollar_reserve", self.state)


if __name__ == "__main__":
    unittest.main()
