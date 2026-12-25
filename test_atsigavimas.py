"""Run with python test_atsigavimas.py. No browser or network: a stuck browser is simulated."""
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A


def stuck_page():
    page = MagicMock()
    page.is_closed.return_value = False
    return page


TIMEOUT = A.PlaywrightError("Timeout 30000ms exceeded.")


class StuckBrowserTest(unittest.TestCase):
    def test_site_up_but_browser_stuck_restarts_browser(self):
        # Svetainė atsako, bet naršyklė vis tiek nieko neatidaro – ji turi būti paleista iš naujo.
        with patch.object(A, "is_logged_in", side_effect=TIMEOUT), \
             patch.object(A, "site_reachable", return_value=True), \
             patch.object(A, "offline", {"since": 0.0, "alerted": False, "restarted": 0.0}), \
             patch.object(A, "nap"):
            with self.assertRaises(A.RelaunchRequested):
                A.ensure_session(stuck_page(), creds={"el_pastas": "x", "slaptazodis": "y"}, headless=True)

    def test_site_really_down_keeps_waiting(self):
        # Svetainė tikrai neveikia – naršyklė nepaleidžiama iš naujo, tiesiog laukiama toliau.
        calls = []

        def fail(page):
            calls.append(1)
            if len(calls) >= 4:
                raise A.QuitRequested
            raise TIMEOUT

        with patch.object(A, "is_logged_in", side_effect=fail), \
             patch.object(A, "site_reachable", return_value=False), \
             patch.object(A, "nap"):
            with self.assertRaises(A.QuitRequested):
                A.ensure_session(stuck_page(), creds={"el_pastas": "x", "slaptazodis": "y"}, headless=True)
        self.assertEqual(len(calls), 4)

    def test_single_blip_does_not_restart(self):
        # Vienas nepavykęs bandymas – dar ne priežastis paleisti naršyklę iš naujo.
        results = [TIMEOUT, True]

        def once(page):
            r = results.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

        reachable = MagicMock(return_value=True)
        with patch.object(A, "is_logged_in", side_effect=once), \
             patch.object(A, "site_reachable", reachable), \
             patch.object(A, "nap"):
            A.ensure_session(stuck_page(), creds={"el_pastas": "x", "slaptazodis": "y"}, headless=True)
        reachable.assert_not_called()

    def outage(self, minutes_per_try, tries, reachable=False, first=False, refused=False, restarted=0.0):
        """Žaidimas nepasiekiamas (refused – pasiekiamas, bet neįleidžia); grąžina, kiek sekundžių laukta po
        kiekvieno bandymo ir kokie pranešimai parodyti."""
        clock, gaps = [1_800_000_000.0], []

        def fail(page):
            clock[0] += minutes_per_try * 60
            if len(gaps) >= tries:
                raise A.QuitRequested
            gaps.append(0)
            if refused:
                return False
            raise TIMEOUT

        def nap(seconds):
            gaps[-1] += seconds
            clock[0] += seconds

        with patch.object(A, "is_logged_in", side_effect=fail), patch.object(A, "site_reachable", return_value=reachable), \
             patch.object(A, "login", side_effect=A.LoginFailed("žaidimo puslapis neatsidarė")), \
             patch.object(A, "nap", side_effect=nap), patch.object(A.time, "time", side_effect=lambda: clock[0]), \
             patch.object(A, "offline", {"since": 0.0, "alerted": False, "restarted": restarted and clock[0] - restarted}), \
             patch.object(A, "notify_problem") as alert:
            with self.assertRaises(A.QuitRequested):
                A.ensure_session(stuck_page(), creds=None, headless=True, first=first)
        return gaps, alert

    def test_short_dropout_is_over_in_seconds(self):
        # 2026-12-25: ryšys dingo pusei minutės, o robotas dar 5 min. nieko nedarė.
        gaps, _ = self.outage(0, 3)
        self.assertLessEqual(gaps[0], 15)
        self.assertLessEqual(sum(gaps), 90)

    def test_long_outage_is_neither_hammered_nor_forgotten(self):
        gaps, _ = self.outage(0, 12)
        self.assertEqual(gaps, sorted(gaps))
        self.assertEqual(gaps[-1], 5 * 60)

    def test_program_started_without_internet_keeps_trying(self):
        gaps, alert = self.outage(0, 6, first=True)      # anksčiau po 3 bandymų programa išsijungdavo
        self.assertEqual(len(gaps), 6)
        alert.assert_not_called()

    def test_refused_login_at_startup_keeps_trying_but_slowly(self):
        gaps, _ = self.outage(0, 6, first=True, refused=True)
        self.assertGreaterEqual(gaps[0], 60)
        self.assertGreaterEqual(gaps[2], 5 * 60)
        self.assertEqual(gaps[-1], 30 * 60)

    def test_stuck_browser_is_restarted_at_startup_too(self):
        with self.assertRaises(A.RelaunchRequested):
            self.outage(0, 6, reachable=True, first=True)

    def test_browser_is_not_restarted_again_and_again(self):
        # Atsako žaidimas, bet ne prisijungimo puslapis – nauja naršyklė nepadės, todėl ne dažniau nei kas 5 min.
        gaps, _ = self.outage(0, 4, reachable=True, restarted=60)
        self.assertEqual(len(gaps), 4)

    def said(self, first):
        with self.assertLogs(A.log, "INFO") as logs:
            self.outage(0, 1, first=first)
        return " ".join(logs.output)

    def test_says_how_soon_it_tries_again(self):
        self.assertIn("Bandoma dar kartą po 10 sek. (n – bandyti dabar)", self.said(first=False))

    def test_does_not_offer_a_command_nobody_reads_yet(self):
        text = self.said(first=True)                     # komandos skaitomos tik prisijungus
        self.assertIn("Bandoma dar kartą po 10 sek.", text)
        self.assertNotIn("bandyti dabar", text)

    def test_try_now_command_retries_once_not_forever(self):
        # 2026-12-16: „n“ gedimo metu – 2120 bandymų per 10 s, nes komanda niekada nebuvo „suvartojama“.
        with patch.object(A.ctl, "run_all", True), patch.object(A.ctl, "run_all_later", False):
            gaps, _ = self.outage(0, 3)
            self.assertFalse(A.ctl.run_all)
            self.assertTrue(A.ctl.run_all_later)
        self.assertEqual(gaps[0], 0)             # vienas bandymas iš karto, kiti – įprastai palaukus
        self.assertTrue(all(gaps[1:]))

    def test_try_now_still_checks_everything_after_reconnect(self):
        with patch.object(A.ctl, "run_all", False), patch.object(A.ctl, "run_all_later", True), \
             patch.object(A, "is_logged_in", return_value=True):
            A.ensure_session(stuck_page(), creds=None, headless=True)
            self.assertTrue(A.ctl.run_all)
            self.assertFalse(A.ctl.run_all_later)

    def test_long_outage_alerts_once(self):
        _, alert = self.outage(25, 8)
        alert.assert_called_once()
        self.assertIs(alert.call_args.args[0], A.MSG_OFFLINE)

    def test_short_outage_is_silent(self):
        _, alert = self.outage(5, 3)
        alert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
