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

    def outage(self, minutes_per_try, tries, reachable=False):
        """Žaidimas nepasiekiamas; grąžina, kiek kartų laukta tarp bandymų ir kokie pranešimai parodyti."""
        clock, naps, calls = [1_800_000_000.0], [], []

        def fail(page):
            calls.append(1)
            clock[0] += minutes_per_try * 60
            if len(calls) > tries:
                raise A.QuitRequested
            raise TIMEOUT

        with patch.object(A, "is_logged_in", side_effect=fail), patch.object(A, "site_reachable", return_value=reachable), \
             patch.object(A, "nap", side_effect=naps.append), patch.object(A.time, "time", side_effect=lambda: clock[0]), \
             patch.object(A, "offline", {"since": 0.0, "alerted": False}), patch.object(A, "notify_problem") as alert:
            with self.assertRaises(A.QuitRequested):
                A.ensure_session(stuck_page(), creds=None, headless=True)
        return naps, alert

    def test_try_now_command_retries_once_not_forever(self):
        # 2026-12-16: „n“ gedimo metu – 2120 bandymų per 10 s, nes komanda niekada nebuvo „suvartojama“.
        with patch.object(A.ctl, "run_all", True), patch.object(A.ctl, "run_all_later", False):
            naps, _ = self.outage(0, 3)
            self.assertFalse(A.ctl.run_all)
            self.assertTrue(A.ctl.run_all_later)
        self.assertGreater(len(naps), 10 * 60)   # pirmas bandymas iš karto, kiti – po 10 ir 15 min.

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
