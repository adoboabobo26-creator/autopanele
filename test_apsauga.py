"""Run with python test_apsauga.py. Saved password encryption, Windows alerts and event profit: no browser or network."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
import autopanele as A

CREDS = {"el_pastas": "test@example.com", "slaptazodis": "bandymas-ąč-1"}


class PasswordTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.file = Path(d.name) / "p.json"
        p = patch.object(A, "CREDENTIALS_FILE", self.file)
        p.start()
        self.addCleanup(p.stop)

    def test_old_plain_file_is_encrypted_on_first_load(self):
        self.file.write_text(json.dumps(CREDS), encoding="utf-8")
        self.assertEqual(A.load_credentials(), CREDS)
        self.assertNotIn("bandymas", self.file.read_text(encoding="utf-8"))
        self.assertNotIn("slaptazodis", json.loads(self.file.read_text(encoding="utf-8")))
        self.assertEqual(A.load_credentials(), CREDS)

    def test_unreadable_password_asks_again(self):
        A.save_credentials(CREDS)
        data = json.loads(self.file.read_text(encoding="utf-8"))
        for bad in ("AAAA", "ne base64!", data["slaptazodis_uzsifruotas"][:-8] + "AAAAAAAA"):
            self.file.write_text(json.dumps(dict(data, slaptazodis_uzsifruotas=bad)), encoding="utf-8")
            self.assertIsNone(A.load_credentials())

    def test_encryption_failure_keeps_login_working(self):
        with patch.object(A.apsauga, "protect", side_effect=OSError("x")):
            self.assertFalse(A.save_credentials(CREDS))
        self.assertEqual(A.load_credentials(), CREDS)

    def test_missing_file(self):
        self.assertIsNone(A.load_credentials())


class AlertTest(unittest.TestCase):
    def test_every_problem_has_windows_text_without_discord(self):
        alert = MagicMock()
        kw = {"hours": 2, "minutes": 60, "task": "arena", "n": 3, "err": "x"}
        with patch.object(A.ctl, "alert", alert), patch.object(A, "webhook_url", return_value=""):
            for pool in (A.MSG_STUCK, A.MSG_OFFLINE, A.MSG_WRONG_PASSWORD, A.MSG_LOGIN_3X, A.MSG_SESSION_LOOP,
                         A.MSG_NO_CREDS, A.MSG_MANUAL_LOGIN, A.MSG_CRASH, A.MSG_TASK_FAILING):
                A.notify_problem(pool, **kw)
        texts = [c.args[0] for c in alert.call_args_list]
        self.assertEqual(len(texts), 9)
        self.assertFalse([t for t in texts if "žiūrėk žurnalą" in t and "užstrigo" not in t])


class ProfitTest(unittest.TestCase):
    def test_profit_per_event(self):
        book = {"total": {"dice_emeralds": 432, "dice_combos": 27, "map_emeralds": 100, "map_found": 50, "sol_emeralds": 7},
                "days": {"2026-12-01": {"dice_emeralds": 30}}, "by_source": {"map": {"earn_dollars": 1000}}}
        with patch.object(A, "stats", book):
            rows = {e["name"]: e for e in A.event_profit()}
        self.assertEqual(rows["Kauliukai"]["each"], 16)
        self.assertEqual(rows["Kauliukai"]["spent30"], 30)
        self.assertEqual(rows["Žemėlapis"]["extra"], {"earn_dollars": 1000})
        self.assertIsNone(rows["Soliteris"]["each"])
        self.assertNotIn("Dovanos", rows)


if __name__ == "__main__":
    unittest.main()
