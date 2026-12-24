"""Run with python test_istorija.py. Stories, records, badges and duel history: plain data, no bot, no window."""
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
import autopanele_istorija as H


def make(n=10, **last):
    """n days ending 2026-12-22, each 200 exp and 50 wins; `last` changes the final day."""
    end = date(2026, 12, 22)
    days = {(end - timedelta(days=i)).isoformat(): dict(earn_exp=200, arena=60, arena_wins=50, earn_dollars=100000, clicks=300, pages=20)
            for i in reversed(range(n))}
    days["2026-12-22"].update(last)
    return {"days": days, "total": {}, "records": {}}


class DuelTest(unittest.TestCase):
    def test_store_and_read_back(self):
        s = {}
        for minute, won in ((33, True), (35, True), (36, False)):
            H.add_duel(s, "2026-12-22", datetime(2026, 12, 22, 1, minute), won)
        self.assertEqual(s["duels"], {"2026-12-22": "0133+0135+0136-"})
        self.assertEqual(H.duels(s, "2026-12-22"), [("01:33", True), ("01:35", True), ("01:36", False)])
        self.assertEqual(H.duels(s, "2026-12-01"), [])
        self.assertEqual(H.duels({"duels": {"d": "01x3+0135+9"}}, "d"), [("01:35", True)])      # damaged text

    def test_best_run(self):
        run = lambda t: H.best_run([("", c == "1") for c in t])
        self.assertEqual(run("1101110"), (3, 3))
        self.assertEqual(run("000"), (0, 0))
        self.assertEqual(run(""), (0, 0))
        self.assertEqual(run("11011"), (2, 0))          # first of equals

    def test_after_midnight_belongs_to_the_same_game_day(self):
        s = {"duels": {"2026-12-21": "2350+0030+"}}
        self.assertEqual([t for t, _ in H.duels_since(s, datetime(2026, 12, 21, 23, 55))], [datetime(2026, 12, 22, 0, 30)])

    def test_trim(self):
        s = {"duels": {f"2026-01-{i:02}": "0101+" for i in range(1, 31)}}
        H.trim_duels(s, 5)
        self.assertEqual(list(s["duels"]), [f"2026-01-{i}" for i in range(26, 31)])

    def test_streak_record_crosses_days(self):
        s = {}
        self.assertFalse(H.note_streak(s, "a", 0))
        H.note_streak(s, "a", 12)
        H.note_streak(s, "b", 5)
        self.assertEqual(s["records"]["win_streak"], {"v": 12, "day": "a"})


class LogTest(unittest.TestCase):
    def test_history_from_logs(self):
        with tempfile.TemporaryDirectory() as d:
            old, new = Path(d, "x.log.1"), Path(d, "x.log")
            old.write_text("[2026-12-20 10:00:00] Arenos pergalė: taškai +5\n", "utf-8")
            new.write_text("[2026-12-21 23:59:00] Arenos pergalė: taškai +5 [1 | 2]\n[2026-12-22 00:31:00] Arenos pergalė: x\n"
                           "[2026-12-22 01:33:00] Arenos pergalė: x\n[2026-12-22 01:35:00] Arenos pralaimėjimas: x\n"
                           "[2026-12-22 01:36:00] Arenos energija: 4\nlūžusi eilutė\n", "utf-8")
            s = {"days": {"2026-12-20": {"arena_wins": 40}, "2026-12-21": {"arena_wins": 2}, "2026-12-22": {"arena_wins": 1}}}
            H.duels_from_logs(s, [Path(d, "missing.log"), old, new], (1, 1))
        # 12-20 is cut off in the log (1 of 40 wins), so it must not be shown as a whole day
        self.assertEqual(s["duels"], {"2026-12-21": "2359+0031+", "2026-12-22": "0133+0135-"})
        self.assertEqual(s["records"]["win_streak"]["v"], 4)

    def test_only_once(self):
        s = {"duels": {}}
        H.duels_from_logs(s, None, (1, 1))
        self.assertEqual(s, {"duels": {}})


class StoryTest(unittest.TestCase):
    def head(self, s, day="2026-12-22", today="2026-12-23"):
        return H.story(s, day, today)[0]

    def test_headlines(self):
        s = make(earn_exp=580)
        s["records"]["earn_exp"] = {"v": 580, "day": "2026-12-22"}
        self.assertEqual(self.head(s), "Vakar – geriausia diena iki šiol")
        self.assertIn("Šiandien", self.head(s, today="2026-12-22"))
        self.assertIn("Gruodžio 22 d.", self.head(s, today="2026-12-25"))
        s = make(earn_dollars=250000)
        s["records"]["earn_dollars"] = {"v": 250000, "day": "2026-12-22"}
        self.assertEqual(self.head(s), "Vakar – naujas dolerių rekordas")
        s = make()
        s["duels"] = {"2026-12-22": "0133+" * 31}
        self.assertEqual(self.head(s), "Vakar – 31 pergalė iš eilės")
        self.assertIn("40 % daugiau", self.head(make(earn_exp=280)))
        self.assertIn("ramesnė", self.head(make(earn_exp=80)))
        self.assertIn("įprasta", self.head(make()))

    def test_first_days_are_not_records(self):
        s = make(2)
        s["records"]["earn_exp"] = {"v": 200, "day": "2026-12-22"}
        self.assertNotIn("geriausia", self.head(s))

    def test_unfinished_day_is_not_called_quiet(self):
        self.assertNotIn("ramesnė", self.head(make(earn_exp=20), today="2026-12-22"))

    def test_empty(self):
        self.assertTrue(H.story({}, "2026-12-22", "2026-12-23")[0])

    def test_detail(self):
        self.assertEqual(H.story(make(earn_exp=580, arena_wins=118, clicks=1000, pages=87), "2026-12-22", "2026-12-23")[1],
                         "580 taškų, 118 arenos pergalių ir 1 087 sutaupyti paspaudimai")


class ChaseTest(unittest.TestCase):
    def setUp(self):
        self.s = make(arena_wins=104, earn_exp=10, earn_dollars=5)
        self.s["records"] = {"arena_wins": {"v": 118, "day": "2026-12-02"}, "earn_exp": {"v": 580, "day": "2026-12-02"}}

    def chase(self, cur=0):
        return H.chase(self.s, "2026-12-22", cur)

    def test_close(self):
        c = self.chase()
        self.assertEqual((c["text"], c["done"]), ("Iki arenos pergalių rekordo trūksta 14", False))
        self.assertAlmostEqual(c["frac"], 104 / 118)

    def test_far_or_new_is_silent(self):
        self.s["days"]["2026-12-22"]["arena_wins"] = 60
        self.assertIsNone(self.chase())
        self.assertIsNone(H.chase(make(3), "2026-12-22", 0))
        self.assertIsNone(H.chase({}, "2026-12-22", 0))

    def test_equal_is_not_broken(self):
        self.s["days"]["2026-12-22"]["arena_wins"] = 118
        self.assertEqual(self.chase()["text"], "Arenos pergalių rekordas pakartotas, trūksta vos 1")

    def test_broken(self):
        self.s["days"]["2026-12-22"]["arena_wins"] = 119
        c = self.chase()
        self.assertEqual((c["text"], c["done"], c["key"]), ("Naujas arenos pergalių rekordas: 119", True, "arena_wins"))

    def test_streak(self):
        self.s["days"]["2026-12-22"]["arena_wins"] = 0
        self.s["records"]["win_streak"] = {"v": 31, "day": "2026-12-02"}
        self.assertEqual(self.chase(27)["text"], "27 pergalės iš eilės, rekordas – 31")
        self.assertIsNone(self.chase(10))


class AwayTest(unittest.TestCase):
    def test_difference(self):
        s = {"total": {"earn_dollars": 500, "arena_wins": 12, "quests": 3}, "duels": {"2026-12-22": "0133+0135+0136-0900+"}}
        seen = {"t": datetime(2026, 12, 22, 1, 34).timestamp(), "total": {"earn_dollars": 100, "arena_wins": 10, "quests": 3}}
        got = H.away(s, seen, datetime(2026, 12, 22, 9, 34).timestamp())
        self.assertEqual([(k, v) for k, v, *_ in got["items"]], [("earn_dollars", 400), ("arena_wins", 2)])
        self.assertEqual((got["time"], got["run"]), ("8 val.", 1))

    def test_silent(self):
        s = {"total": {"earn_dollars": 500}}
        now = 1_800_000_000
        for seen in (None, {}, {"t": "x"}, {"t": now - 60, "total": {}}, {"t": now - 9000, "total": {"earn_dollars": 500}},
                     {"t": now + 9000, "total": {}}, {"t": now - 9000, "total": {"earn_dollars": 900}}):
            self.assertIsNone(H.away(s, seen, now), seen)

    def test_time_words(self):
        self.assertEqual([H.span(v) for v in (31 * 60, 7 * 3600 + 20 * 60, 50 * 3600)], ["31 min.", "7 val. 20 min.", "2 d. 2 val."])


class BadgeTest(unittest.TestCase):
    def test_earn_once_and_keep(self):
        s = make(30)
        s["total"] = {"arena_wins": 1200}
        H.update_badges(s, "2026-12-22")
        self.assertIn("wins1000", s["badges"])
        self.assertEqual(s["badges"]["wins1000"], "")            # had it before badges existed
        self.assertIn("month", s["badges"])
        s["days"] = {}
        s["records"]["win_streak"] = {"v": 31, "day": "x"}
        self.assertEqual(H.update_badges(s, "2026-12-23"), ["run10", "run30"])
        self.assertEqual(s["badges"]["run30"], "2026-12-23")
        self.assertIn("month", s["badges"])                      # days are trimmed, a badge is not
        self.assertEqual(H.update_badges(s, "2026-12-24"), [])

    def test_badge_added_later_is_not_celebrated_as_new(self):
        """An update that brings new badges must not throw a party for things done long ago."""
        s = {"total": {"kisses": 150}, "badges": {"run10": "2026-12-01"}, "badges_known": ["run10", "run30"]}
        self.assertEqual(H.update_badges(s, "2026-12-24"), [])
        self.assertEqual((s["badges"]["kisses"], s["badges"]["run10"]), ("", "2026-12-01"))
        s["total"]["pets"] = 250                                 # reached after the badge existed
        self.assertEqual(H.update_badges(s, "2026-12-25"), ["pets"])

    def test_every_badge_is_explained(self):
        ids = [b.id for b in H.BADGES]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len({b.name for b in H.BADGES}), len(ids))
        self.assertEqual({b.group for b in H.BADGES}, set(range(len(H.BADGE_GROUPS))))
        for b in H.BADGES:
            self.assertTrue(b.desc and b.quip and b.goal > 0, b.id)
            self.assertEqual(bool(b.hint), b.group == 6, b.id)
            self.assertEqual(b.value({}), 0, b.id)               # a brand-new player

    def earned(self, bid, **s):
        return next(b["earned"] for b in H.badges(s) if b["id"] == bid)

    def test_secret_badges(self):
        lost, won = "0900-" * 4, "0901+" * 5
        self.assertTrue(self.earned("phoenix", duels={"a": "0800+" + lost + won}))
        self.assertFalse(self.earned("phoenix", duels={"a": lost + "0901+" * 4 + "0902-"}))
        self.assertTrue(self.earned("midnight", duels={"a": "2359-0000+"}))
        self.assertFalse(self.earned("midnight", duels={"a": "2359+0000-0100+0001+2000+"}))
        clean = {"2026-12-01": "0900+" * 20}
        self.assertTrue(self.earned("clean", duels=clean, last_day="2026-12-02"))
        self.assertFalse(self.earned("clean", duels=clean, last_day="2026-12-01"))      # the day is not over
        self.assertFalse(self.earned("clean", duels={"2026-12-01": "0900+" * 30 + "0901-"}))
        self.assertTrue(self.earned("xmas", days={"2026-12-25": {"arena_wins": 10}}))
        self.assertFalse(self.earned("xmas", days={"2026-12-24": {"arena_wins": 99}}))
        self.assertTrue(self.earned("newyear", days={"2027-01-01": {"arena_wins": 1}}))

    def test_highlights(self):
        shelf = H.badges({"total": {"pets": 240, "kisses": 50}, "badges": {"run10": "2026-12-01", "run30": "2026-12-20"}})
        top = [b["id"] for b in H.highlights(shelf)]
        self.assertEqual((top[:4], len(top)), (["run30", "run10", "pets", "kisses"], 6))
        self.assertFalse(any(b["secret"] for b in H.highlights(shelf)))
        self.assertEqual(len(H.highlights(H.badges({}))), 6)

    def test_shelf(self):
        shelf = {b["id"]: b for b in H.badges({"total": {"arena_wins": 250}, "badges": {"run10": "2026-12-01"}})}
        self.assertEqual(shelf["wins1000"]["frac"], .25)
        self.assertFalse(shelf["wins1000"]["earned"])
        self.assertTrue(shelf["run10"]["earned"])
        self.assertEqual(shelf["run10"]["frac"], 1)

    def test_night_and_week(self):
        s = {"days": {"2026-12-14": {"earn_dollars": 600000}, "2026-12-20": {"earn_dollars": 400000}, "2026-12-21": {"earn_dollars": 9}},
             "duels": {"2026-12-22": "0200+" * 10 + "0600+" * 5}}
        shelf = {b["id"]: b["value"] for b in H.badges(s)}
        self.assertEqual((shelf["million"], shelf["night"]), (1000000, 10))

    def test_gap_breaks_the_month(self):
        s = make(20)
        del s["days"]["2026-12-15"]
        self.assertEqual(H.longest_days(s["days"]), 12)


if __name__ == "__main__":
    unittest.main()
