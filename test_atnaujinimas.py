"""Run with python test_atnaujinimas.py. A broken new version must never replace a working one. No network, no real update."""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import autopanele_atnaujinimas as upd
import autopanele_gui as G
import isleisti

HERE = Path(__file__).resolve().parent


class SelfTestTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def program(self, body):
        """A stand-in for the downloaded program."""
        path = self.dir / "nauja.cmd"
        path.write_text(f"@echo off\n{body}\n", encoding="ascii")
        return path

    def test_program_that_starts_is_accepted(self):
        upd.self_test(self.program(f'if "%1"=="{upd.CHECK_FLAG}" exit /b 0\nexit /b 9'))

    def test_program_that_fails_is_refused(self):
        with self.assertRaisesRegex(RuntimeError, "nepasileidžia"):
            upd.self_test(self.program("exit /b 3"))

    def test_program_that_hangs_is_stopped_with_its_children(self):
        mark = self.dir / "gyva.txt"
        child = self.dir / "child.py"
        child.write_text(f"import time\ntime.sleep(6)\nopen(r'{mark}', 'w').close()\n", encoding="utf-8")
        start = time.monotonic()
        with self.assertRaisesRegex(RuntimeError, "per ilgai"):
            upd.self_test(self.program(f'"{sys.executable}" "{child}"'), timeout=2)
        self.assertLess(time.monotonic() - start, 6)
        time.sleep(max(0, 8 - (time.monotonic() - start)))
        self.assertFalse(mark.exists())

    def update(self, broken):
        """Presses “Atnaujinti” in the window; returns what the player reads, and whether the program was replaced."""
        new = self.dir / "AutoPanele.exe"
        new.write_bytes(b"MZ")
        app = G.App.__new__(G.App)
        app.update_info, app.updating, texts, done = {"version": "9.9"}, False, [], []
        app.update_progress = lambda button, text=None: texts.append((button, text))
        app.finish_update = done.append
        with patch.object(G, "FROZEN", True), patch.object(upd, "download", return_value=new), \
             patch.object(upd, "self_test", side_effect=RuntimeError("nauja versija nepasileidžia") if broken else None) as test:
            app.start_update()
            end = time.monotonic() + 10
            while (app.updating and not done) and time.monotonic() < end:
                kind, call = G.ui.get(timeout=10)
                if kind == "call":
                    call()
        test.assert_called_once_with(new)
        return texts, done, new

    def test_broken_update_keeps_the_working_program(self):
        texts, done, new = self.update(broken=True)
        self.assertEqual(done, [])
        self.assertEqual(texts[-1][0], "Bandyti dar kartą")
        self.assertIn("nepasileidžia", texts[-1][1])
        self.assertFalse(new.exists())          # 100 MB of a broken download are not left behind

    def test_good_update_goes_on(self):
        texts, done, new = self.update(broken=False)
        self.assertEqual(done, [new])
        self.assertIn("Tikrinama…", [button for button, _ in texts])


class CheckModeTest(unittest.TestCase):
    def test_check_starts_everything_and_leaves_nothing_behind(self):
        def left():
            return sorted(p.name for p in Path(tempfile.gettempdir()).glob("autopanele-patikra-*"))
        data = HERE.parent / "duomenys"
        before, files = left(), sorted((p.name, p.stat().st_mtime_ns) for p in data.glob("*")) if data.exists() else None
        r = subprocess.run([sys.executable, str(HERE / "paleisti.py"), upd.CHECK_FLAG], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr[-1500:])
        self.assertEqual(left(), before)
        self.assertEqual(sorted((p.name, p.stat().st_mtime_ns) for p in data.glob("*")) if data.exists() else None, files)

    def test_check_reports_a_program_that_cannot_start(self):
        r = subprocess.run([sys.executable, "-c", "import sys, runpy; sys.modules['pystray'] = None; "
                            f"sys.argv = ['x', '{upd.CHECK_FLAG}']; runpy.run_path(r'{HERE / 'paleisti.py'}', run_name='__main__')"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, cwd=HERE)
        self.assertEqual(r.returncode, 1)
        self.assertIn("pystray", r.stderr)

    def test_other_data_folder_never_pulls_files_from_the_program_folder(self):
        # old versions kept data beside the program and it is moved on start: a check must not move the player's data
        with tempfile.TemporaryDirectory() as tmp:
            code = Path(tmp) / "autopanele_keliai.py"
            code.write_text((HERE / "autopanele_keliai.py").read_text(encoding="utf-8"), encoding="utf-8")
            (Path(tmp) / "autopanele-busena.json").write_text("{}", encoding="utf-8")
            other = Path(tmp) / "kitur"
            subprocess.run([sys.executable, str(code)], env={**os.environ, "AUTOPANELE_DUOMENYS": str(other)}, check=True, timeout=30)
            self.assertTrue((Path(tmp) / "autopanele-busena.json").exists())
            self.assertEqual(list(other.iterdir()), [])


class SmallThingsTest(unittest.TestCase):
    def test_start_with_windows_opens_the_current_window(self):
        with patch.object(G, "FROZEN", False):
            script = Path(G.autostart_command().split('" "')[1].split('"')[0])
        self.assertEqual(script.name, "paleisti.py")
        self.assertTrue(script.exists())

    def test_news_are_cut_at_a_word(self):
        text = G.notes_text("- Pirma naujiena.\n\n* " + "žodis " * 100)
        self.assertTrue(text.startswith("Pirma naujiena. · žodis"))
        self.assertTrue(text.endswith("žodis…"))
        self.assertLessEqual(len(text), 261)
        self.assertIn("nustatymai ir statistika lieka", G.notes_text(""))


class ReleaseTest(unittest.TestCase):
    def test_ready(self):
        self.assertEqual(isleisti.problems("5.6", "v5.5", "", []), [])
        self.assertEqual(isleisti.problems("5.10", "v5.9", "", []), [])

    def test_same_version_would_never_reach_friends(self):
        self.assertIn("5.5", isleisti.problems("5.5", "v5.5", "", [])[0])

    def test_unknown_published_version(self):
        self.assertEqual(len(isleisti.problems("5.6", None, "", [])), 1)

    def test_unsaved_work_and_failed_tests(self):
        found = isleisti.problems("5.6", "v5.5", " M autopanele.py\n?? naujas.py\n", ["test_qt.py"])
        self.assertEqual(len(found), 2)
        self.assertIn("naujas.py", found[0])
        self.assertIn("test_qt.py", found[1])


if __name__ == "__main__":
    unittest.main()
