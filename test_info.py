"""Run with python test_info.py. What the hover cards say; plain data, no window."""
import time
import types
import unittest
import autopanele_info as I
import autopanele_istorija as H
from test_istorija import make


def bot(stats, **extra):
    return types.SimpleNamespace(**{**dict(stats=stats, state={}, header={}, schedule={}, EARN_SOURCES={"quests": "Dienos užduotys"},
        game_day=lambda: "2026-12-22", regen_sec=lambda kind: 900, exp_rate_per_hour=lambda: 20, STARTED_AT=time.time() - 7200), **extra})


class InfoTest(unittest.TestCase):
    def rows(self, info):
        for text, value in info["rows"]:
            self.assertTrue(text and value, (text, value))
        return dict(info["rows"])

    def test_day(self):
        s = H.frozen(make(earn_exp=100, arena_wins=30, arena_losses=10))
        s["duels"] = {"2026-12-22": "0900+0901+0902-"}
        r = self.rows(I.day(s, "2026-12-22", "2026-12-23"))
        self.assertEqual((r["Patirtis"], r["Arenos pergalės"], r["Ilgiausia serija"]), ("100  (−50 %)", "30 iš 40 (75 %)", "2"))
        self.assertEqual(self.rows(I.day(s, "2026-12-22", "2026-12-22"))["Patirtis"], "100")     # not over: no verdict yet
        self.assertIn("nėra", I.day(s, "2026-01-01", "2026-12-22")["sub"])

    def test_duel(self):
        rows = [("09:00", True), ("09:01", True), ("09:02", False), ("09:03", True)]
        r = self.rows(I.duel(rows, 1))
        self.assertEqual((r["Dvikova"], r["Pergalių serijoje"], r["Iki tol laimėta"]), ("2 iš 4", "2 iš 2", "2 iš 2 (100 %)"))
        self.assertIn("pralaimėjimas", I.duel(rows, 2)["title"])

    def test_badges(self):
        for stats in ({}, {"badges": {b.id: "2026-12-01" for b in H.BADGES}}, {"badges": {b.id: "" for b in H.BADGES}}):
            for b in H.badges(stats):
                info = I.badge(b)
                self.assertTrue(info["title"] and info["sub"])
                self.assertIn("žaidime jo nėra", info["foot"])
                self.rows({"rows": info.get("rows", [])})
        secret = next(b for b in H.badges({}) if b["id"] == "xmas")
        self.assertNotIn("Kalėdų", str(I.badge(secret)))                    # a secret stays secret
        near = next(b for b in H.badges({"total": {"kisses": 75}}) if b["id"] == "kisses")
        self.assertEqual(self.rows(I.badge(near)), {"Jau turi": "75 iš 100", "Liko": "25"})

    def test_top_cards(self):
        s = make(earn_dollars=250000)
        s["total"] = {"earn_dollars": 1000, "arena_wins": 30, "arena_losses": 10, "bp_compete": 4, "bp_wins": 1}
        s["by_source"] = {"quests": {"earn_dollars": 600}}
        ap = bot(s, header={"level": 41, "exp_left": 2954, "arena": {"now": 4, "max": 10}}, state={"arena_streak": {"cur": -3}})
        level = self.rows(I.stat(ap, "level"))
        self.assertEqual((level["Iki 42 lygio trūksta"], level["Tokiu tempu"]), ("2 954 taškų", "apie 6 d. 3 val."))
        money = self.rows(I.stat(ap, "dollars"))
        self.assertEqual((money["Šiandien"], money["Geriausia diena"], money["Daugiausia iš"]),
                         ("250 000", "250 000 (12-22)", "Dienos užduotys (60 %)"))
        arena = self.rows(I.stat(ap, "arena"))
        self.assertEqual((arena["Energija"], arena["Dabar"]), ("4 iš 10", "3 pralaimėjimai iš eilės"))
        self.assertIn("Pilna bus apie", arena)

    def test_nothing_known_yet(self):
        ap = bot({"total": {}})
        for key in ("level", "dollars", "emeralds", "diamonds", "arena", "bp"):
            self.rows(I.stat(ap, key))
        for key in I.M.MODULES:
            self.rows(I.module(ap, key, "Netrukus", "", "primary"))
            self.rows(I.upcoming(ap, key, "", "primary"))
        self.rows(I.robot(ap, "Veikia", "x"))

    def test_point(self):
        data = [("a", 10, ""), ("b", 20, "iš 30"), ("c", None, ""), ("d", 30, "")]
        r = self.rows(I.point("Pergalės", data, 3))
        self.assertEqual((r["Pergalės"], r["Skirtumas"], r["Vieta"]), ("30", "+50 %", "1 iš 3 dienų"))
        self.assertIn("nėra", I.point("x", data, 2)["sub"])
        self.assertEqual(len(I.point("x", [("a", 0, "")] * 5, 0)["rows"]), 1)


if __name__ == "__main__":
    unittest.main()
