"""Vietinė patikra: uždarytas arba atšauktas atskiras langas dar jungiantis.

Tikras prisijungimo ciklas ir tvarkaraštis, imituojama naršyklė. Nėra ryšio
su žaidimu, tikrų prisijungimo duomenų ar foninių gijų.
"""
import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch


class TakeoverRestartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(data.cleanup)
        env = patch.dict(os.environ, AUTOPANELE_DUOMENYS=data.name)
        env.start()
        cls.addClassCleanup(env.stop)
        import autopanele
        cls.ap = autopanele

    def setUp(self):
        a = self.ap
        self.ctl = a.Control()
        self.ctl.embedded = True
        self.ctl.has_credentials = True
        self.creds = object()  # tik požymis, kad galima prisijungti ir be lango
        local = patch.multiple(a, ctl=self.ctl, bridge=a.BrowserBridge(),
                               offline=dict(since=0.0, alerted=False, restarted=0.0),
                               heartbeat=dict(n=0, quiet=0), state={"version": a.VERSION},
                               schedule={}, session_stats={}, _drama_task_feed=None)
        local.start()
        self.addCleanup(local.stop)

    def assert_restored(self):
        ctl = self.ctl
        self.assertTrue(ctl.headless)
        self.assertIsNone(ctl.takeover)
        self.assertFalse(ctl.takeover_restore_headless)
        self.assertFalse(ctl.external)
        self.assertFalse(ctl.takeover_end)
        self.assertEqual(ctl.takeover_left, 0)
        self.assertFalse(ctl.quit)

    def close_during_login(self):
        a, ctl = self.ap, self.ctl
        ctl.headless = False
        ctl.takeover_restore_headless = ctl.external = True
        ctl.takeover = "request"
        page = MagicMock()
        page.is_closed.return_value = True
        with patch.object(a, "is_logged_in", side_effect=a.PlaywrightError("Target closed")):
            a.ensure_session(page, self.creds, headless=False)

    def test_closed_while_connecting_restores_hidden_browser(self):
        with self.assertRaises(self.ap.RelaunchRequested) as raised:
            self.close_during_login()
        self.assertIs(type(raised.exception), self.ap.RelaunchRequested)  # ne BrowserLost su laukimu
        self.assert_restored()

    def test_quit_has_priority_over_restore(self):
        self.ctl.quit = True
        self.assertRaises(self.ap.QuitRequested, self.close_during_login)

    def run_interrupted(self, action):
        a, ctl = self.ap, self.ctl
        launches, browsers, runs = [], [], []

        def launch(pw, profile, headless):
            self.assertLess(len(launches), 3, "nesibaigiantis naršyklės paleidimas")
            launches.append(headless)
            if len(launches) == 2 and action == "fail":
                raise a.PlaywrightError("BrowserType.launch_persistent_context: Failed to launch")
            browser, page = MagicMock(), MagicMock()
            page.is_closed.return_value = False
            page.url = "about:blank"
            browsers.append(browser)
            return browser, page

        def logged_in(page):
            if len(launches) == 1:
                # Žaidėja paprašė valdyti atskirame lange.
                ctl.takeover, ctl.external = "request", True
            elif len(launches) == 2:
                self.assertFalse(ctl.can_takeover)
                self.assertTrue(ctl.takeover_restore_headless)
                self.assertEqual(ctl.takeover, "request")
                if action == "cancel":
                    page.wait_for_timeout.side_effect = lambda _: setattr(ctl, "takeover", None)
                    a.nap(1)
                    self.fail("atšaukus perėmimą prisijungimas nesustojo")
                if action == "quit":
                    ctl.quit = True
                page.is_closed.return_value = True
                raise a.PlaywrightError("Target page, context or browser has been closed")
            return True

        def task(page):
            runs.append((len(launches), ctl.headless, ctl.takeover, ctl.external, ctl.takeover_restore_headless))
            raise a.QuitRequested

        no_io = {key: MagicMock() for key in ("setup_logging", "show_logo", "remember_old_duels",
                  "save_stats", "save_state", "emit_task_report", "notify_problem", "check_new_day")}
        with patch.multiple(a, **no_io, sync_playwright=MagicMock(), launch_browser=launch,
                            load_credentials=lambda: self.creds, webhook_url=lambda: "",
                            is_logged_in=logged_in,
                            wait_to_relaunch=MagicMock(side_effect=AssertionError("nereikia laukti")),
                            wait_until_next=MagicMock(side_effect=AssertionError("užduotis praleista"))), \
                patch.object(a.threading, "Thread"), patch.object(a.time, "sleep"), \
                patch.dict(a.TASKS, {"dvikovos": task}, clear=True), \
                patch.object(sys, "argv", ["test", "--headless", "--tasks", "dvikovos"]):
            a.main()
        for browser in browsers:
            browser.close.assert_called_once()
        self.assertTrue(ctl.done)
        self.assertIsNone(ctl.page)
        self.assertFalse(ctl.can_takeover)
        if action == "quit":
            self.assertEqual(launches, [True, False])
            self.assertEqual(runs, [])
        else:
            self.assertEqual(launches, [True, False, True])
            self.assertEqual(runs, [(3, True, None, False, False)])
            self.assert_restored()

    def test_closed_external_browser_resumes_schedule(self):
        self.run_interrupted("close")

    def test_cancel_during_login_resumes_schedule(self):
        self.run_interrupted("cancel")

    def test_failed_external_launch_resumes_schedule(self):
        self.run_interrupted("fail")

    def test_explicit_quit_still_stops_the_bot(self):
        self.run_interrupted("quit")

    def test_returning_to_the_app_keeps_an_existing_pause(self):
        self.ctl.paused = True
        with self.assertRaises(self.ap.RelaunchRequested):
            self.close_during_login()
        self.assert_restored()
        self.assertTrue(self.ctl.paused)

    def test_closed_player_tab_while_creating_it_restores_browser(self):
        a, ctl = self.ap, self.ctl
        ctl.headless = False
        ctl.takeover_restore_headless = ctl.external = True
        ctl.takeover = "request"
        page = MagicMock()
        page.context.new_page.side_effect = a.PlaywrightError("Context was closed")
        with self.assertRaises(a.RelaunchRequested):
            a.take_control(page)
        self.assert_restored()

    def test_second_takeover_request_during_handback_stays_in_scheduler(self):
        a, ctl = self.ap, self.ctl
        ctl.takeover = "request"
        def take(_):
            if take_mock.call_count == 1:
                # Dar grąžinant valdymą, žaidėja dar kartą paspaudė „Perimti“.
                a.nap(0)
            raise a.QuitRequested
        with patch.object(a,"take_control",side_effect=take) as take_mock, \
                patch.object(a,"TASKS",{}), patch.object(a,"wait_until_next",side_effect=AssertionError):
            with self.assertRaises(a.QuitRequested):
                a.run_scheduler(MagicMock(), self.creds, False)
        self.assertEqual(take_mock.call_count,2)


if __name__ == "__main__":
    unittest.main()
