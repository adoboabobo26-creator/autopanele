"""Run with python test_istorija_robotas.py. The bot itself records each duel and never loses statistics over it."""
import unittest
from unittest.mock import patch
import autopanele as A


class BotTest(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(A, "stats", {"total": {}, "days": {}, "records": {}}), patch.object(A, "state", {}),
                  patch.object(A, "session_stats", {}), patch.object(A, "save_state", lambda: None)):
            p.start()
            self.addCleanup(p.stop)

    def test_results_are_kept(self):
        for won in (True, True, False, True):
            A.note_arena_result(won)
        today = A.game_day()
        self.assertEqual([w for _, w in A.istorija.duels(A.stats, today)], [True, True, False, True])
        self.assertEqual(A.stats["records"]["win_streak"], {"v": 2, "day": today})

    def test_badge_trouble_never_stops_saving(self):
        with patch.object(A, "write_file_safely") as write, \
             patch.object(A.istorija, "update_badges", side_effect=ValueError):
            A.save_stats()
        write.assert_called_once()

    def test_log_line_is_still_what_the_history_reader_expects(self):
        """duels_from_logs reads this exact wording; changing it in read_arena_rewards must fail here."""
        import inspect
        self.assertIn('"Arenos " + ("pergalė" if won else "pralaimėjimas")', inspect.getsource(A.read_arena_rewards))


if __name__ == "__main__":
    unittest.main()
