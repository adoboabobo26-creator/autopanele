"""
Run with python test_dienos_uzduotys.py. Daily tasks: skipped ones are tried again the same day (no browser), and the
photo / outfit clicks work when the button never stops moving or is covered (the bot's own browser, made-up pages, no network).
"""
import tempfile
import time
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch
import autopanele as A

MORNING = datetime(2026, 12, 26, 1, 15).timestamp()
MIN = 60
PHOTO, OUTFIT, VIDEO, BOOSTER, PURCHASE = "400022", "400023", "400017", "400024", "400018"


class RetryTest(unittest.TestCase):
    """26 Dec, 01:15: the photo and the outfit were skipped until the next day, though the game answered again a minute later."""

    def setUp(self):
        self.now = MORNING
        self.open = {PHOTO}                 # tasks still not done, as the game's list shows them
        self.works = set()                  # tasks that succeed when the bot does them
        self.done_by_bot = []
        self.lists = 0

        def handler(quest):
            def run(page):
                self.done_by_bot.append(quest)
                if quest not in self.works:
                    raise A.PlaywrightError("Timeout 10000ms exceeded.\nCall log:\n  - element is not stable")
                self.open.discard(quest)
                return True
            return run

        def quest_list(page):
            self.lists += 1
            return [{"id": q, "open": q in self.open, "name": q} for q in (PHOTO, OUTFIT, BOOSTER, PURCHASE)]
        fixed = MagicMock(wraps=datetime)
        fixed.now.side_effect = lambda *a: datetime.fromtimestamp(self.now)
        for p in (patch.object(A.time, "time", side_effect=lambda: self.now), patch.object(A, "datetime", fixed),
                  patch.object(A, "state", {}), patch.object(A, "save_state"), patch.object(A, "count"),
                  patch.object(A, "open_quest_list", side_effect=quest_list),
                  patch.object(A, "photo_quest", side_effect=handler(PHOTO)),
                  patch.object(A, "wardrobe_change", side_effect=handler(OUTFIT)),
                  patch.object(A, "boost_quest", side_effect=handler(BOOSTER)),
                  patch.object(A, "chests_due", return_value=False),
                  patch.object(A, "fresh_header", return_value={"quests": 0})):
            p.start()
            self.addCleanup(p.stop)

    def visit(self, minutes=0):
        """The daily-tasks visit, this many minutes after 01:15. Returns how long the bot waits until the next one."""
        self.now = MORNING + minutes * MIN
        return A.quests_task(MagicMock())

    def test_skipped_task_is_done_later_the_same_day(self):
        with self.assertLogs(A.log, "INFO") as seen:
            self.visit()
        self.assertIn("bandysiu dar kartą 01:45", "\n".join(seen.output))
        self.assertIn("element is not stable", "\n".join(seen.output))      # the log says what was in the way
        self.works.add(PHOTO)
        self.visit(31)
        self.assertEqual(self.done_by_bot, [PHOTO, PHOTO])
        self.assertEqual(self.open, set())
        lists = self.lists
        self.visit(300)
        self.assertEqual(self.lists, lists)                                 # done: the list is not opened again

    def test_not_tried_again_too_early(self):
        self.visit()
        lists = self.lists
        self.visit(20)
        self.assertEqual(self.done_by_bot, [PHOTO])
        self.assertEqual(self.lists, lists)

    def test_next_visit_is_planned_for_the_retry(self):
        self.assertAlmostEqual(self.visit(), 30 * MIN, delta=5)
        self.assertAlmostEqual(self.visit(20), 10 * MIN, delta=5)

    def test_list_that_does_not_open_is_not_hammered(self):
        self.visit()
        with patch.object(A, "open_quest_list", return_value=None):
            self.assertIsNone(self.visit(31))                               # the usual 30 minutes, not every minute
        self.works.add(PHOTO)
        self.visit(62)
        self.assertEqual(self.done_by_bot, [PHOTO, PHOTO])

    def test_gives_up_after_four_tries(self):
        for minutes in range(0, 20 * 60, 30):
            last = self.visit(minutes)
        self.assertEqual(self.done_by_bot, [PHOTO] * 4)
        self.assertIsNone(last)                                             # back to the usual rhythm

    def test_only_the_skipped_task_is_repeated(self):
        self.open, self.works = {PHOTO, OUTFIT}, {OUTFIT}
        self.visit()
        self.visit(31)
        self.assertEqual(sorted(self.done_by_bot), sorted([PHOTO, OUTFIT, PHOTO]))

    def test_task_done_by_the_player_is_not_repeated(self):
        self.visit()
        self.open.clear()
        self.visit(31)
        self.visit(300)
        self.assertEqual(self.done_by_bot, [PHOTO])
        self.assertEqual(self.lists, 3)                                     # start + check after the try + one look later

    def test_boosters_are_never_used_twice_and_nothing_is_bought(self):
        self.open = {BOOSTER, PURCHASE}
        for minutes in range(0, 20 * 60, 30):
            self.visit(minutes)
        self.assertEqual(self.done_by_bot, [BOOSTER])

    def test_new_day_starts_afresh(self):
        self.visit()
        self.works.add(PHOTO)
        self.visit(24 * 60)
        self.assertEqual(self.done_by_bot, [PHOTO, PHOTO])
        self.assertEqual(A.state["quests_auto"]["day"], "2026-12-27")

    def test_no_retry_is_promised_after_the_day_ends(self):
        with self.assertLogs(A.log, "INFO") as seen:
            self.visit(23 * 60 + 30)                                        # 00:45, the game's day ends at 01:01
        self.assertIn("šiandien daugiau nebandysiu", "\n".join(seen.output))

    def test_browser_restart_in_the_middle_does_not_lose_the_task(self):
        with patch.object(A, "photo_quest", side_effect=A.RelaunchRequested):
            self.assertRaises(A.RelaunchRequested, self.visit)
        self.works.add(PHOTO)
        self.visit(31)
        self.assertEqual(self.done_by_bot, [PHOTO])

    def test_state_from_the_previous_version(self):
        A.state["quests_auto"] = {"day": "2026-12-26", "tried": [PHOTO]}
        self.assertIsNone(self.visit(10))
        self.assertEqual(self.done_by_bot, [])


MOVING = "@keyframes m {from {transform: translateX(0)} to {transform: translateX(60px)}} .moves {animation: m .3s linear infinite alternate}"
COVER = "<div style='position:fixed;inset:0;z-index:99;background:#0003'></div>"
PHOTO_PAGE = """<style>%s</style><div id=root></div>%s<script>
    let blocked = %d;
    window.StandaloneContext = {showPhotoBooth() {
        root.innerHTML = '<div class="lg-photobooth-layout"><div class="take-photo-button moves" style="width:60px;height:60px">o</div></div>';
        root.querySelector('.take-photo-button').onclick = () => {
            if (blocked-- > 0) return;
            localStorage.photos = +(localStorage.photos || 0) + 1;
            root.innerHTML = '<div class="share-button" onclick="localStorage.shared = 1">Dalintis</div>'; }; }};
</script>"""
WARDROBE_PAGE = """<style>%s .thumb {width:50px;height:50px}</style>
<div class="subMenu-categories"><a data-id="21">Akiniai</a></div><div id="items"></div>
<div class="itemColorTooltip"><div class="color-list"></div></div>
<div id="rightThumbsList"></div><button id="save-wardrobe" style="display:none">Saugoti</button>%s<script>
    let worn = JSON.parse(localStorage.worn || '["dress"]');
    const save = document.getElementById('save-wardrobe'), list = document.getElementById('rightThumbsList');
    const draw = () => list.innerHTML = worn.map(w =>
        `<div class="thumbnail-container-js" id="thumb-item-id-${w}"><i class="thumbnail-close-js" onclick="take('${w}')">x</i></div>`).join('');
    const take = w => { worn = worn.filter(x => x != w); draw(); save.style.display = ''; };
    save.onclick = () => { localStorage.worn = JSON.stringify(worn); localStorage.saves = +(localStorage.saves || 0) + 1;
        save.style.display = 'none'; };
    document.querySelector('.subMenu-categories a').onclick = () => {
        document.getElementById('items').innerHTML =
            '<div class="wardrobe-item-js" style="display:none">paslėptas</div><div class="wardrobe-item-js thumb moves">akiniai</div>';
        document.querySelectorAll('.wardrobe-item-js')[1].onclick = () => {
            document.querySelector('.color-list').innerHTML = '<dd style="width:0;height:0"></dd><dd class="thumb moves">c</dd>';
            document.querySelectorAll('.color-list dd')[1].onclick = () => { worn.push('glasses'); draw(); save.style.display = ''; }; }; };
    draw();
</script>"""


class RealClickTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.pw = A.sync_playwright().start()
        cls.browser, cls.page = A.launch_browser(cls.pw, cls.tmp.name + "/profile", True)
        cls.page.set_default_timeout(8000)   # a stuck click fails the test sooner than after 30 s
        cls.html = ""
        cls.page.route("**/*", lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=cls.html))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def setUp(self):
        for p in (patch.object(A, "read_header"), patch.object(A, "random_delay"), patch.object(A, "count"),
                  patch.object(A, "notify_problem"),
                  patch.object(A, "nap", side_effect=lambda sec: time.sleep(min(sec, 0.2)))):   # these pages answer at once
            p.start()
            self.addCleanup(p.stop)

    def run_on(self, html, task):
        type(self).html = html
        self.page.goto(A.BASE_URL + "/welcome.php")
        self.page.evaluate("() => localStorage.clear()")
        start = time.monotonic()
        ok = task(self.page)
        self.took = time.monotonic() - start
        self.saved = self.page.evaluate("() => ({...localStorage})")
        return ok

    def test_photo_is_taken_when_the_button_keeps_moving(self):
        with self.assertLogs(A.log, "INFO") as seen:
            self.assertTrue(self.run_on(PHOTO_PAGE % (MOVING, "", 0), A.photo_quest))
        self.assertEqual(self.saved, {"photos": "1"})                       # one photo, nothing shared
        self.assertIn("not stable", "\n".join(seen.output))
        self.assertLess(self.took, 15)

    def test_photo_is_taken_when_the_button_is_covered(self):
        with self.assertLogs(A.log, "INFO") as seen:
            self.assertTrue(self.run_on(PHOTO_PAGE % ("", COVER, 0), A.photo_quest))
        self.assertIn("intercepts pointer events", "\n".join(seen.output))
        self.assertEqual(self.saved, {"photos": "1"})

    def test_photo_button_that_ignores_the_first_click(self):
        with patch.object(A, "PHOTO_WAIT_SEC", 2):
            self.assertTrue(self.run_on(PHOTO_PAGE % ("", "", 1), A.photo_quest))
        self.assertEqual(self.saved, {"photos": "1"})

    def test_outfit_is_changed_and_put_back(self):
        for style, cover in ((MOVING, ""), ("", COVER), ("", "")):
            with self.subTest(moving=bool(style), covered=bool(cover)):
                self.assertTrue(self.run_on(WARDROBE_PAGE % (style, cover), A.wardrobe_change))
                self.assertEqual(self.saved, {"worn": '["dress"]', "saves": "2"})


if __name__ == "__main__":
    unittest.main()
