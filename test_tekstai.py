"""Run with python test_tekstai.py. Lithuanian endings and readable names in messages. No window, browser or network."""
import unittest
from unittest.mock import MagicMock, patch
import autopanele as A
import autopanele_moduliai as M


class WordsTest(unittest.TestCase):
    def test_endings_follow_the_number(self):
        for n, word in ((1, "pergalė"), (2, "pergalės"), (10, "pergalių"), (11, "pergalių"), (21, "pergalė"), (59, "pergalės")):
            self.assertEqual(M.today_unit("dvikovos", n), word, n)
        self.assertEqual(M.today_unit("butas", 1), "kartą")
        self.assertEqual(M.today_unit("dienos_uzduotys", 6), "užduotys")

    def test_shortened_thousands_take_the_plural(self):
        self.assertEqual(M.today_unit("mados_taskai", 12_301), "taškų išleista")     # „12,3 tūkst. taškų“

    def test_every_module_has_three_forms_and_a_title(self):
        for name in A.TASKS:
            keys, forms = M.TODAY[name]
            self.assertTrue(keys)
            self.assertEqual(len(forms), 3, name)
            self.assertNotIn("_", A.task_title(name))

    def test_unknown_name_is_shown_as_is(self):
        self.assertEqual(A.task_title("naujas"), "naujas")

    def test_next_job_is_logged_by_its_title(self):
        with patch.object(A, "schedule", {"dienos_uzduotys": 0}), patch.object(A.ctl, "enabled", ["dienos_uzduotys"]), \
             patch.object(A, "log") as log:
            A.log_next()
        text = log.info.call_args.args[0] % log.info.call_args.args[1:]
        self.assertTrue(text.startswith("Kitas veiksmas: Dienos užduotys – "), text)

    def test_problem_alert_names_the_module(self):
        with patch.object(A, "notify_problem") as alert, patch.object(A, "task_fails", {}), patch.object(A, "log"):
            for _ in range(A.TASK_FAIL_ALERT):
                A.note_task_result("klubo_sou", True)
        self.assertEqual(alert.call_args.kwargs["task"], "Klubo šou")

    def test_window_still_reads_the_running_module_from_status(self):
        # the window finds the running module by its internal name in ctl.status
        seen = []
        with patch.dict(A.TASKS, {"klubo_sou": lambda page: seen.append(A.ctl.status)}), patch.object(A, "ensure_session"), \
             patch.object(A, "save_state"), patch.object(A, "save_stats"), patch.object(A, "emit_task_report") as report, \
             patch.object(A, "nap"), patch.object(A, "on_game_site", return_value=False), \
             patch.object(A, "state", {"version": A.VERSION}), patch.object(A, "schedule", {}), \
             patch.object(A.ctl, "enabled", ["klubo_sou"]), patch.object(A.ctl, "status", ""), \
             patch.object(A.ctl, "can_takeover", False):
            A.run_scheduler(MagicMock(), None, True)
        self.assertEqual(seen, ["vykdoma užduotis „klubo_sou“"])
        self.assertEqual(report.call_args.args[0], "klubo_sou")     # Discord feed keeps the internal name too

    def test_level_line(self):
        with patch.object(A, "header", {"level": 41, "exp_left": 21}), patch.object(A, "state", {}), \
             patch.object(A, "stats", {"total": {"arena_wins": 10}, "by_source": {"arena_win": {"earn_exp": 100}}}):
            self.assertIn("trūksta 21 taško ≈ 3 dvikovos", A.level_summary())


if __name__ == "__main__":
    unittest.main()
