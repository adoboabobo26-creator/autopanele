"""Run with python test_uzstrigimas.py. A page that never answers must not freeze the bot.

RealBrowserTest starts the bot's own browser against a local server that never answers (no game, no network).
Each case runs in a child process with a time limit, so a freeze fails the test instead of hanging it.
"""
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import autopanele as A


# ---------------------------------------------------------------- child process: a real browser
def silent_server():
    """/ok answers; any other address accepts the connection and never answers (as the game did 2026-12-22)."""
    import http.server

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path != "/ok":
                time.sleep(120)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><body>ok</body></html>")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def child(case):
    base = silent_server()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, A.sync_playwright() as pw:
        A.DEBUG_DIR = Path(tmp) / "klaidos"
        browser, page = A.launch_browser(pw, tmp + "/profile", True)
        page.goto(base + "/ok")
        if case in ("goto", "reload"):
            page.set_default_timeout(2000)
            try:
                if case == "goto":
                    page.goto(base + "/slow", wait_until="domcontentloaded")
                else:
                    page.evaluate("() => history.replaceState(null, '', '/slow')")
                    page.reload(wait_until="domcontentloaded")
                print("NO TIMEOUT")
            except A.PlaywrightError as e:
                print("error:", str(e).splitlines()[0])
            A.save_debug_html(page, "konkursas")        # it froze here
            print("fm_credits:", A.fm_credits(page))
            print("next page:", page.goto(base + "/ok").status)
        else:                                           # frozen somewhere else: only the safety net can help
            A.HANG_CHECK_SEC, A.HANG_RESCUE_SEC = 0.5, 3
            threading.Thread(target=A.hang_watchdog, daemon=True).start()
            try:
                type(page).goto(page, base + "/slow", timeout=2000)
            except A.PlaywrightError:
                pass
            try:
                page.evaluate("() => 1")
                print("NOT FROZEN")
            except A.PlaywrightError as e:
                print("freed:", str(e).splitlines()[0])
            try:
                A.nap(1)
                print("NO RELAUNCH")
            except A.RelaunchRequested:
                print("relaunch")
            A.HANG_RESCUE_SEC = 240     # as in the real bot: a slow PC may need more than 3 s to start the new browser
            browser.close()
            browser, page = A.launch_browser(pw, tmp + "/profile", True)
            print("new browser:", page.goto(base + "/ok").status)
        A.ctl.quit = True
        browser.close()
    print("done")


def lost_child(case):
    """The bot's own main() with one fake task whose first run loses the browser (2026-12-23: the PC ran out of memory)."""
    import logging
    import os

    def end_driver():
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Get-CimInstance Win32_Process -Filter \"ParentProcessId={os.getpid()} and Name='node.exe'\" | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"], timeout=30)

    runs, launches, real_launch = [0], [0], A.launch_browser

    def launch(*args):
        launches[0] += 1
        if case == "relaunch_fails" and launches[0] == 2:
            raise A.PlaywrightError("BrowserType.launch_persistent_context: Failed to launch")
        if case == "relaunch_fails" and launches[0] == 3:
            raise Exception("Connection closed while reading from the driver")
        return real_launch(*args)

    def task(page):
        runs[0] += 1
        if runs[0] == 1:
            if case == "page_crash":
                try:
                    page.goto("chrome://crash", timeout=5000)
                except A.PlaywrightError:
                    pass
            else:
                (end_driver if case == "driver" else A.kill_browser)()
            time.sleep(1)
        page.evaluate("() => 1")
        print("recovered")
        raise A.QuitRequested

    def console():
        A.log.addHandler(logging.StreamHandler(sys.stdout))
        A.log.setLevel(logging.INFO)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        nothing = {n: MagicMock() for n in ("save_state", "save_stats", "remember_old_duels", "command_listener",
                                            "keep_awake_loop", "notify_problem", "emit_task_report", "record_daily")
                   if hasattr(A, n)}
        with patch.multiple(A, setup_logging=console, load_credentials=lambda: {"el_pastas": "x", "slaptazodis": "x"},
                            is_logged_in=lambda page: page.evaluate("() => true"), launch_browser=launch,
                            plan_next=lambda *a: 0, DEBUG_DIR=Path(tmp) / "klaidos", LOST_RETRY_SEC=1,
                            RELAUNCH_WAIT_SEC=1, state={"version": A.VERSION}, **nothing), \
             patch.dict(A.TASKS, {"dvikovos": task}, clear=True), \
             patch.object(sys, "argv", ["x", "--headless", "--tasks", "dvikovos", "--profile", tmp + "/profile"]):
            A.main()
    print("done")


class RealBrowserTest(unittest.TestCase):
    def run_child(self, case):
        try:
            r = subprocess.run([sys.executable, __file__, "--child", case], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=90, cwd=Path(__file__).parent)
        except subprocess.TimeoutExpired as e:
            self.fail(f"FROZEN after: {(e.stdout or b'').decode('utf-8', 'replace')!r}")
        self.assertIn("done", r.stdout, r.stderr[-800:])
        return r.stdout

    def test_page_that_never_answers_is_dropped(self):
        out = self.run_child("goto")
        self.assertIn("error: Page.goto: Timeout 2000ms exceeded", out)   # the task still learns why it failed
        self.assertIn("next page: 200", out)

    def test_reload_that_never_answers_is_dropped(self):
        out = self.run_child("reload")
        self.assertIn("Timeout 2000ms exceeded", out)
        self.assertIn("next page: 200", out)

    def test_frozen_browser_is_restarted(self):
        out = self.run_child("rescue")
        self.assertIn("freed:", out)
        self.assertIn("relaunch", out)
        self.assertIn("new browser: 200", out)

    def test_lost_hidden_browser_is_started_again(self):
        self.assertIn("recovered", self.run_child("lost"))

    def test_lost_playwright_driver_is_started_again(self):
        self.assertIn("recovered", self.run_child("driver"))

    def test_crashed_page_is_started_again(self):
        self.assertIn("recovered", self.run_child("page_crash"))

    def test_failed_restart_is_tried_again(self):
        self.assertIn("recovered", self.run_child("relaunch_fails"))


# ---------------------------------------------------------------- logic only
class SafetyNetTest(unittest.TestCase):
    def watch(self, ticks, during=lambda n: None, **ctl):
        """Runs the watchdog for so many checks; returns how many times it restarted the browser."""
        n = [0]

        def sleep(_):
            n[0] += 1
            during(n[0])
            if n[0] > ticks:
                A.ctl.quit = True
        restart = MagicMock(return_value=1)
        with patch.object(A.time, "sleep", side_effect=sleep), patch.object(A, "kill_browser", restart), \
             patch.object(A.ctl, "quit", False), patch.object(A.ctl, "relaunch", False), \
             patch.object(A, "heartbeat", {"n": 0, "quiet": 0}):
            for k, v in ctl.items():
                p = patch.object(A.ctl, k, v)
                p.start()
                self.addCleanup(p.stop)
            A.hang_watchdog()
            self.quiet = A.heartbeat["quiet"]
        return restart.call_count

    def test_restarts_once_per_period(self):
        per = round(A.HANG_RESCUE_SEC / A.HANG_CHECK_SEC)
        self.assertEqual(self.watch(per - 1), 0)
        self.assertEqual(self.watch(per + 1), 1)
        self.assertEqual(self.watch(2 * per + 1), 2)

    def test_working_bot_is_left_alone(self):
        self.assertEqual(self.watch(500, lambda n: A.beat() if n % 5 == 0 else None), 0)

    def test_player_in_control_is_left_alone(self):
        self.assertEqual(self.watch(500, takeover="active"), 0)

    def test_longer_than_any_normal_wait(self):
        # starting a browser may take Playwright's 180 s, opening a page ELEMENT_TIMEOUT
        self.assertGreater(A.HANG_RESCUE_SEC, 180 + A.ELEMENT_TIMEOUT)

    def test_nap_is_a_heartbeat(self):
        with patch.object(A, "heartbeat", {"n": 0, "quiet": 0}), patch.object(A.time, "sleep"):
            A.nap(1)
            self.assertGreater(A.heartbeat["n"], 0)

    def closed(self):
        page = MagicMock()
        page.is_closed.return_value = True
        return page

    def test_watchdog_ends_with_the_bot(self):
        self.assertEqual(self.watch(500, done=True), 0)

    def session(self, relaunch, headless=False):
        with patch.object(A, "is_logged_in", side_effect=A.PlaywrightError("Target closed")), \
             patch.object(A.ctl, "relaunch", relaunch), patch.object(A.ctl, "headless", headless), patch.object(A, "nap"):
            A.ensure_session(self.closed(), creds=None, headless=True)

    def test_restart_on_purpose_does_not_quit_while_connecting(self):
        self.assertRaises(A.RelaunchRequested, self.session, True)

    def test_window_closed_by_player_still_quits_while_connecting(self):
        self.assertRaises(A.QuitRequested, self.session, False)

    def test_hidden_browser_cannot_be_closed_by_player(self):
        self.assertRaises(A.RelaunchRequested, self.session, False, headless=True)

    def task(self, relaunch):
        with patch.dict(A.TASKS, {"konkursas": MagicMock(side_effect=A.PlaywrightError("Target closed"))}), \
             patch.object(A, "ensure_session"), patch.object(A, "save_state"), patch.object(A, "save_stats"), \
             patch.object(A, "emit_task_report"), patch.object(A, "nap"), patch.object(A, "on_game_site", return_value=False), \
             patch.object(A, "state", {"version": A.VERSION}), patch.object(A, "schedule", {}), \
             patch.object(A.ctl, "enabled", ["konkursas"]), patch.object(A.ctl, "relaunch", relaunch), \
             patch.object(A.ctl, "rescued", relaunch), \
             patch.object(A.ctl, "can_takeover", False), patch.object(A.ctl, "status", ""):
            try:
                A.run_scheduler(self.closed(), None, False)
            finally:
                self.next_try = A.schedule["konkursas"]

    def test_restart_on_purpose_does_not_quit_during_task(self):
        self.assertRaises(A.RelaunchRequested, self.task, True)
        self.assertGreater(self.next_try, time.time() + 60)     # other tasks get their turn first

    def test_window_closed_by_player_still_quits_during_task(self):
        self.assertRaises(A.QuitRequested, self.task, False)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--child"]:
        (lost_child if sys.argv[2] in ("lost", "driver", "page_crash", "relaunch_fails") else child)(sys.argv[2])
    else:
        unittest.main()
