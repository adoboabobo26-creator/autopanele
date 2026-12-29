"""Run with python test_qt.py. No bot, live settings, browser or network."""
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QWidget, QLineEdit

# Running this file alone should use the same isolation as patikros.py.
if not os.environ.get("AUTOPANELE_DUOMENYS"):
    _data = tempfile.TemporaryDirectory(prefix="autopanele-qt-",ignore_cleanup_errors=True)
    os.environ["AUTOPANELE_DUOMENYS"] = _data.name

import autopanele_qt as ui  # noqa: E402


class WindowTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setStyle("Fusion")
        cls.addClassCleanup(ui.MOTION.update,dict(ui.MOTION))
        ui.MOTION["on"] = False
        cls.errors = []
        def capture(*args):
            cls.errors.append(args)
            sys.__excepthook__(*args)
        cls.addClassCleanup(setattr,sys,"excepthook",sys.excepthook)
        sys.excepthook = capture

        def hidden_show(w):
            w.setAttribute(Qt.WA_DontShowOnScreen)
            QWidget.show(w)

        with patch.object(ui.Window,"show",hidden_show):
            cls.app = ui.preview()
        cls.app.root.resize(1000,640)

    def tearDown(self):
        self.assertFalse(self.errors)

    def paint(self):
        for _ in range(3):
            self.qt.processEvents()
        return self.app.root.grab().toImage()

    def test_resize_restore(self):
        a = self.app
        for key in a.pages:
            with self.subTest(page=key):
                a.navigate(key)
                self.paint()
                if key in ("dashboard","settings"):
                    bar = a.pages[key].scroller.verticalScrollBar()
                    bar.setValue(380)
                    self.assertEqual(bar.value(),380)
                before = self.paint()
                for width in (1250,1440,1536,1190,1000):
                    a.root.resize(width,640+(width-1000)//2)
                    self.paint()
                a.root.hide()
                a.root.show()
                self.assertEqual(before,self.paint())
                if key in ("dashboard","settings"):
                    self.assertEqual(bar.value(),380)
                    bar.setValue(0)

    def test_all_views(self):
        a = self.app
        for _ in range(2):
            a.toggle_theme()
            for key,nav in a.nav.items():
                nav.click()
                self.assertIs(a.stack.currentWidget(),a.pages[key])
                self.paint()
                if key=="stats":
                    for i in [1,2,3,4,0]:
                        a.pages[key].select(view=i)
                        self.paint()

    def test_nothing_is_cut_off_in_the_smallest_window(self):
        a,ap = self.app,self.app.ap
        today = ap.stats["days"][max(ap.stats["days"])]
        extra = {k:1234 for keys,_ in ui.M.TODAY.values() for k in keys}
        with patch.dict(today,extra), patch.object(ap,"schedule",{k:time.time()+3600 for k in ap.TASKS}):
            a.root.resize(1000,640)
            a.navigate("dashboard")
            self.paint()
            for key,status in a.pages["dashboard"].tiles.items():
                self.assertGreater(status.width(),60)
                self.assertNotIn("…",status.shown(),key)
                when = a.pages["dashboard"].times[key]
                self.assertLessEqual(when.fontMetrics().horizontalAdvance(when.text()),when.width(),key)
            self.assertIn("1 234 pergalės",a.pages["dashboard"].tiles["dvikovos"].shown())
            self.assertNotIn("…",a.sub.shown())
            page = a.pages["dashboard"]
            times = {w.mapTo(page,QPoint(0,0)).x() for w in page.times.values()}
            self.assertEqual(len(times),1)   # su nustatymų mygtuku ir be jo
            for key,(_,_,_,cap,_) in page.cards.items():
                self.assertNotIn("…",cap.shown(),key)
            self.assertIn("XP",page.cards["level"][3].shown())
            self.assertIn("14 d.",page.cards["dollars"][3].shown())

    def test_wide_window_shows_the_full_text(self):
        a,ap = self.app,self.app.ap
        with patch.object(ap,"schedule",{k:time.time()+3600 for k in ap.TASKS}):
            a.root.resize(1250,760)
            a.navigate("dashboard")
            self.paint()
            page = a.pages["dashboard"]
            self.assertRegex(page.tiles["dvikovos"].shown(),r"^Šiandien \d+ pergal")
            self.assertRegex(page.times["dvikovos"].text(),r"^\d\d:\d\d$")
            self.assertRegex(page.states["dvikovos"],r"^Kitas – .*\d\d:\d\d$")
        a.root.resize(1000,640)

    def test_settings_line_up_in_one_column(self):
        a = self.app
        page = a.pages["settings"]
        with patch.object(ui.M,"active_events",return_value=None):
            a.navigate("settings")
            self.paint()
            edges = {}
            for key,(kind,holder,w) in page.fields.items():
                if holder.isVisibleTo(page):
                    first = next(iter(w.values())) if isinstance(w,dict) else w
                    edges[key] = first.mapTo(page,QPoint(0,0)).x()
            a.root.resize(1000,640)
            self.paint()
            self.assertLessEqual(page.scroller.widget().width(),page.scroller.viewport().width())   # nothing sticks out
        self.assertGreater(len(edges),15)
        self.assertEqual(len(set(edges.values())),1,edges)

    def test_limits_are_grouped_and_typed_freely(self):
        w = self.app.pages["settings"].fields["mm_daily_dollars"][2]
        w.setValue(30000)
        self.assertEqual(w.text().replace("\u00a0"," "),"30 000")
        for typed in ("45000","45 000","45\u00a0000"):
            w.setValue(0)
            w.lineEdit().setText(typed)
            w.interpretText()
            self.assertEqual(w.value(),45000,repr(typed))

    def test_controls(self):
        a = self.app
        a.navigate("settings")
        w = a.pages["settings"]
        for key in ("bf_call_limit","mm_daily_dollars"):
            control = w.fields[key][2]
            control.setValue(345)
            w.edit(key)
            self.assertEqual(a.cfg[key],345)
        a.set_module("vaikinas",False)
        self.assertTrue(w.groups["vaikinas"].isHidden())
        a.set_module("vaikinas",True)
        self.assertFalse(w.groups["vaikinas"].isHidden())

    def test_log_recolours_with_theme(self):
        a = self.app
        a.append("[10:00:00] BP energija: 5\n[10:00:01] Arenos pergale\n[10:00:02] Klaida\n")
        def colours():
            out = {}
            block = a.text.document().begin()
            while block.isValid():
                it = block.begin()
                while not it.atEnd():
                    out[it.fragment().text()] = it.fragment().charFormat().foreground().color().name()
                    it += 1
                block = block.next()
            return out
        for _ in range(2):
            a.toggle_theme()
            got = colours()
            for text,tone in (("[10:00:00] ","muted"),("BP energija: 5","text"),("Arenos pergale","gold"),("Klaida","warn")):
                self.assertEqual(got[text],ui.P[tone])

    def test_saving_and_state(self):
        a = self.app
        ap = a.ap
        a.navigate("dashboard")
        arena = a.pages["dashboard"].tiles["dvikovos"]
        at = ui.time.time()+7*60
        clock = ui.time.strftime("%H:%M",ui.time.localtime(at))
        with patch.object(ap,"arena_targets",lambda:[(at,"populiarumo priedams")]), \
             patch.object(ap,"arena_keep",lambda:8), patch.dict(ap.header,arena=dict(now=8,max=10)):
            a.refresh_status()
            self.assertIn("priedams iki "+clock,arena.text())
            self.assertIn("priedams iki "+clock,a.pill.toolTip())
            ap.header["arena"] = dict(now=9,max=10)      # more than it keeps: it will fight
            a.refresh_status()
            self.assertNotIn("Taupo",arena.text())
        for change,text,tone in ((patch.object(ap.ctl,"paused",True),"Pristabdyta","gold"),
                                 (patch.dict(ap.offline,since=1.0),"Nėra ryšio","warn"),
                                 (patch.dict(ap.heartbeat,quiet=120),"Neatsako","warn"),
                                 (patch.dict(ap.heartbeat,quiet=60),"Veikia","ok"),
                                 (patch.object(a,"bot_done",True),"Sustojo","warn"),
                                 (patch.object(ap.ctl,"status","jungiamasi"),"Jungiamasi","sky")):
            with change:
                a.refresh_status()
                self.assertIn(text,a.pill.text())
                self.assertEqual(a.pill.styleSheet(),"color:"+ui.P[tone])
        a.refresh_status()
        self.assertIn("Veikia",a.pill.text())
        self.assertEqual(a.pill.styleSheet(),"color:"+ui.P["ok"])

    def test_take_over_without_connection_does_not_promise_the_game(self):
        # 2026-12-25: be ryšio langas rodė „Robotas baigia veiksmą“ ir atrodė pakibęs
        a = self.app
        ap = a.ap
        with patch.object(ap.ctl,"takeover",None), patch.dict(ap.offline,since=1.0), patch.object(a,"toast") as toast:
            a.toggle_takeover()
            self.assertEqual(ap.ctl.takeover,"request")
            self.assertIn("Nėra ryšio",toast.call_args.args[0])
            self.assertIn("Nėra ryšio",a.pill.text())
            self.assertIn("Nėra ryšio",a.banner.text())
        with patch.object(ap.ctl,"takeover","request"):
            a.refresh_status()
            self.assertIn("Perimama",a.pill.text())
            self.assertIn("baigia veiksmą",a.banner.text())
        a.refresh_status()

    def test_numbers_and_feed(self):
        from autopanele_qt_pages import pretty, brief
        for raw,shown in (("1,914","1 914"),("10.22m","10,22 mln."),("838","838"),(40,"40"),("1.5B","1,5 mlrd."),
                          ("12,345,678","12 345 678"),("?","?")):
            self.assertEqual(pretty(raw).replace("\u00a0"," "),shown)
        self.assertEqual(brief("Arenos pergalė: taškai +5 [340 | 8 378], raktai +15 [1 | 2]   [šią sesiją | iš viso]"),
                         "Arenos pergalė: taškai +5, raktai +15")
        self.assertEqual(brief("Pabučiuotas vaikinas +1 | šią sesiją 2 | iš viso 73"),"Pabučiuotas vaikinas +1")

    def event_state(self, *kinds):
        """Boards as the bot notes them, one event per kind."""
        now = time.time()
        looks = {"solitaire":dict(columns=[[[4,1],[9,0]],[],[[2,0]]],zone="Mados forma",have=1,total=7),
                 "teleport":dict(grid="x.o*"*30+".",width=11,zone="Žiemos rūmai",have=31,total=37),
                 "calendar":dict(grid="x"*24+".",width=5,have=24,total=25), "dice":{}, "naujas":{}}
        keys = {k:k+":/x" for k in kinds}
        return dict(events_now=[dict(key=keys[k],type=k,title="Didysis Kalėdų pokylis",name="Naujovė",ends=now+90000) for k in kinds],
                    boards={k:dict(looks[k],key=keys[k],at=now) for k in kinds if looks[k]},event_next={k:now+900 for k in keys.values()})

    def test_running_events_are_drawn(self):
        a = self.app
        page = a.pages["dashboard"]
        a.navigate("dashboard")
        with patch.object(a.ap.ctl,"enabled",[m for m in a.ap.TASKS if m!="mados_masina"]):
            for kinds in (["solitaire","teleport","calendar","dice"],["teleport"],["solitaire","dice","naujas"],[]):
                for width in (1000,1250,1700):
                    with self.subTest(kinds=kinds,width=width), patch.dict(a.ap.state,self.event_state(*kinds)):
                        a.root.resize(width,700)
                        a.refresh_status()
                        self.paint()
                        cards = [c for c in page.events.items if c.isVisibleTo(a.root)]
                        self.assertEqual([c.card["type"] for c in cards],kinds)
                        self.assertEqual(page.events.isVisibleTo(a.root),bool(kinds))
                        for c in cards:
                            self.assertGreater(c.width(),195)
                            self.assertLessEqual(c.mapTo(page.events,c.rect().topRight()).x(),page.events.width())
                            self.enter(c)
                            self.check_card(c)
                            self.leave(c)
            with patch.dict(a.ap.state,self.event_state("solitaire","naujas")):
                a.refresh_status()
                first,new = page.events.items[:2]
                self.assertEqual(first.progress(),"1 iš 7")
                self.assertIn("nemoka",new.lines()[1])
                first.click()
                self.assertEqual(a.page,"settings")
        a.root.resize(1000,640)

    def test_feed_shows_whole_news_only(self):
        self.app.navigate("dashboard")
        self.paint()
        page = self.app.pages["dashboard"]
        with patch.object(page.feed,"rows",[]):
            self.app.append("[10:00:00] Atidaroma /duels.php\n[10:00:01] BP energija: 5\n[10:00:02] Butas: surinkta 500\n"
                            "[10:00:03] Arenos pergalė: taškai +5\n[10:00:04] Arenos pergalė: taškai +5\n")
            self.assertEqual(page.feed.rows,[("10:00","Arenos pergalė: taškai +5","gold",2),("10:00","Butas: surinkta 500","text",1)])
            self.assertLessEqual(len(page.feed.seen())*page.feed.ROW,page.feed.height())
            page.feed.add("10:01","Surinkti dienos prizai ir grožio konkurso laimėjimai")
            rows = list(page.feed.visible_rows())
            self.assertEqual(len(rows[0][1]),2)
            self.assertEqual(rows[1][0].top(),rows[0][0].bottom()+1)
            self.assertLess(rows[-1][0].bottom(),page.feed.height())
            self.paint()

    def test_signs_cover_every_module(self):
        from autopanele_qt_pages import SIGNS, TONES
        from autopanele_qt_zaidimai import SIGN as EVENT_SIGNS
        self.assertLessEqual(set(self.app.ap.EVENT_HANDLERS),set(EVENT_SIGNS)&set(ui.M.EVENT_NAMES))
        self.assertEqual(set(SIGNS),set(ui.M.MODULES))
        self.assertEqual(set(TONES),set(ui.M.MODULES))
        blank = bytes(48*48*4)
        from autopanele_stilius import draw_icon
        for name in set(SIGNS.values())|{"diamond","flower","chevron","eye","eye_off","gear"}|set(EVENT_SIGNS.values()):
            self.assertNotEqual(draw_icon(name,48,"#ffffff").tobytes(),blank,name)

    def test_running_row_is_exact(self):
        a = self.app
        a.navigate("dashboard")
        page = a.pages["dashboard"]
        with patch.object(a.ap.ctl,"status","vykdoma užduotis „dienos_prizai“"):
            a.refresh_status()
            on = [k for k,(tile,_) in page.rows.items() if tile.glow]
            self.assertEqual(on,["dienos_prizai"])      # not "prizai", whose name is inside it
        a.refresh_status()
        self.assertFalse(any(tile.glow for tile,_ in page.rows.values()))

    def test_the_eye_shows_what_the_robot_is_doing(self):
        a,ctl = self.app,self.app.ap.ctl
        def eye():
            """Average colour of the robot eye, as painted."""
            self.paint()
            hero = a.portrait
            image = hero.grab().toImage()
            k = image.width()/hero.width()
            x,y = (int(v*k) for v in (ui.EYE_AT[0]*ui.SIDE,ui.EYE_AT[1]*ui.TALL))
            spots = [image.pixelColor(x+dx,y+dy) for dx in range(-9,10) for dy in range(-5,6)]
            return [sum(getattr(c,part)() for c in spots)/len(spots) for part in ("red","green","blue")]
        for theme in range(2):
            a.refresh_status()
            red = eye()
            self.assertGreater(red[0],red[2]+50)
            with patch.object(ctl,"takeover","active"):
                a.refresh_status()
                blue = eye()
                self.assertGreater(blue[2],blue[0]+50)
            with patch.object(ctl,"paused",True):
                a.refresh_status()
                amber = eye()
                self.assertTrue(amber[0]>amber[1]>amber[2]+20,amber)
            with patch.dict(a.ap.offline,since=time.time()-600):
                a.refresh_status()
                self.assertLess(max(eye()),100)                        # no connection: the light is out
            a.refresh_status()
            self.assertEqual(eye(),red)
            a.toggle_theme()

    def test_every_state_name_fits_under_the_portrait(self):
        a = self.app
        a.root.resize(1000,640)
        self.paint()
        pill = a.pill
        for text in ("Pristabdyta","Jungiamasi","Nėra ryšio","Perimama…","Valdai tu"):
            self.assertLess(pill.fontMetrics().horizontalAdvance(text),pill.width()-16,text)
        last = a.portrait.mapTo(a.root,QPoint(0,a.portrait.height())).y()
        spots = [w.mapTo(a.root,QPoint(0,0)).y() for w in a.nav.values()]+[a.lady.mapTo(a.root,QPoint(0,0)).y()]
        self.assertEqual(sorted([last]+spots),[last]+spots)            # nothing lies on top of anything else
        self.assertLess(a.browser_btn.mapTo(a.root,QPoint(0,a.browser_btn.height())).y(),640)

    def test_timeline_countdown_and_rows(self):
        a,ap = self.app,self.app.ap
        now = time.time()
        with patch.object(ap,"schedule",{"dvikovos":now+30*60-5,"konkursas":now+3*3600,"butas":now+4*3600}):
            a.navigate("dashboard")
            self.paint()
            up = a.pages["dashboard"].upcoming
            clock = time.strftime("%H:%M",time.localtime(ap.schedule["dvikovos"]))
            self.assertEqual((up.rows[0][2],up.share),(clock+" · po 30 min.",.5))
            self.assertEqual(up.fitting_rows(),3)
            places = [up.place(i) for i in range(3)]
            self.assertFalse(any(x.intersects(y) for x,y in zip(places,places[1:])))
            self.assertLessEqual(places[-1].bottom(),up.height())
        with patch.object(ap,"schedule",{"dvikovos":now+5*3600}):
            a.refresh_status()
            self.assertEqual(up.share,1.0)
        a.refresh_status()

    def test_timeline_respects_manual_control_and_pause(self):
        a,ap = self.app,self.app.ap
        a.navigate("dashboard")
        page = a.pages["dashboard"]
        up = page.upcoming
        with patch.object(ap,"schedule",{"dvikovos":0,"butas":time.time()+900}), \
                patch.object(ap.ctl,"status","vykdoma užduotis „butas“"):
            a.refresh_status()
            self.assertEqual((page.order[0],up.rows[0][2],up.marker),("butas","Vyksta dabar","play"))
            self.assertEqual(up.about(0)["rows"][0][1],"Vyksta dabar")
            self.assertIsNone(up.share)
            self.paint()
            for change,marker,text in ((patch.object(ap.ctl,"paused",True),"pause","Po pauzės"),
                                       (patch.object(ap.ctl,"takeover","active"),"gamepad","Kai grąžinsi kontrolę")):
                with change:
                    a.refresh_status()
                    self.assertEqual((up.marker,up.share),(marker,None))
                    self.assertEqual([r[2] for r in up.rows],[text,""])
                    self.assertEqual(up.about(1)["rows"][0][1],text)
                    self.assertNotIn("dabar",up.accessibleDescription())
                    self.paint()
                    self.assertNotIn("…",page.tiles["dvikovos"].shown())
            with patch.object(ap.ctl,"takeover","request"), patch.dict(ap.offline,since=time.time()):
                a.refresh_status()
                self.assertEqual(up.rows[0][2],"Laukiama ryšio")
        a.refresh_status()
        self.assertIsNone(up.marker)

    def test_stopped_dashboard_clears_jobs_even_during_takeover(self):
        from PySide6.QtWidgets import QPushButton
        a,ap = self.app,self.app.ap
        page = a.pages["dashboard"]
        with patch.object(ap,"schedule",{"dvikovos":0,"augintiniai":time.time()+900}), \
                patch.object(ap.ctl,"enabled",["dvikovos","augintiniai"]), \
                patch.object(ap.ctl,"status","vykdoma užduotis „dvikovos“"):
            a.navigate("dashboard")
            self.paint()
            self.assertTrue(page.rows["dvikovos"][0].glow)
            self.assertTrue(page.times["augintiniai"].text())
            self.assertTrue(page.upcoming.rows)
            with patch.object(a,"bot_done",True), patch.object(ap.ctl,"takeover","request"):
                a.refresh_status()
                self.paint()
                self.assertFalse(page.order or page.upcoming.rows or page.upcoming.marker)
                self.assertEqual(page.upcoming.accessibleDescription(),"Robotas sustojo")
                for key,run in page.run_buttons.items():
                    state = "Sustojo" if key in ap.ctl.enabled else "Išjungtas"
                    self.assertEqual(page.states[key],state)
                    self.assertEqual(page.tiles[key].shown(),state)
                    self.assertFalse(page.times[key].text() or page.rows[key][0].glow)
                    self.assertFalse(run.isEnabled())
                with patch.object(a,"run_module_now") as run:
                    page.run_buttons["augintiniai"].click()
                    run.assert_not_called()
                row = page.rows["augintiniai"][0]
                self.assertNotIn("foot",row.hover_facts())
                gear = next(b for b in row.findChildren(QPushButton) if b.property("symbol")=="gear")
                gear.click()
                self.assertEqual(a.page,"settings")
            a.navigate("dashboard")
            self.assertTrue(page.upcoming.rows)
            self.assertTrue(page.run_buttons["augintiniai"].isEnabled())
        a.refresh_status()

    def test_resource_gain_only_flashes_on_increase(self):
        a,ap = self.app,self.app.ap
        a.navigate("dashboard")
        self.paint()
        value = a.pages["dashboard"].cards["dollars"][1]
        with patch.dict(ap.header,dollars=None), patch.dict(ui.MOTION,on=True):
            a.refresh_status()
            for raw,lit in (("9.99m",False),("10.01m",True),("9.98m",False)):
                ap.header["dollars"] = raw
                a.refresh_status()
                self.assertEqual(value.glow>0,lit)
                self.paint()
            ui.MOTION["on"] = False
            ap.header["dollars"] = "10.02m"
            a.refresh_status()
            self.assertEqual(value.glow,0)
        a.refresh_status()

    def test_jewels_are_drawn(self):
        from PySide6.QtGui import QImage, QPainter
        seen = set()
        for name in (*ui.FACETS,"coin"):
            image = QImage(48,48,QImage.Format_ARGB32)
            image.fill(0)
            p = QPainter(image)
            ui.draw_jewel(p,name,"#59dfbc",0,0,48)
            p.end()
            shades = {image.pixel(x,y) for x in range(4,44,2) for y in range(4,44,2)}
            self.assertGreater(len(shades),4,name)
            seen.add(bytes(image.constBits()))
        self.assertEqual(len(seen),6)

    def test_motion_and_celebration(self):
        from PySide6.QtTest import QTest
        a = self.app
        a.navigate("dashboard")
        a.last_level = None
        ui.MOTION["on"] = True
        try:
            a.refresh_status()
            self.assertFalse(a.root.findChildren(ui.Celebration))
            with patch.dict(a.ap.header,level=41):
                a.refresh_status()
                a.refresh_status()
                self.assertEqual(len(a.root.findChildren(ui.Celebration)),1)
                switch = a.switches[0][1]
                switch.setChecked(False)
                switch.setChecked(True)
                with patch.object(a.ap.ctl,"status","vykdoma užduotis „dvikovos“"):
                    a.refresh_status()
                    self.assertIsNotNone(a.portrait.pulse)
                    QTest.qWait(600)
                    self.paint()
                a.refresh_status()
                self.assertIsNone(a.portrait.pulse)
                self.assertEqual(switch.at,1.0)
                self.assertTrue(a.toaster.isVisible())
                QTest.qWait(3600)
                self.assertFalse(a.root.findChildren(ui.Celebration))
        finally:
            ui.MOTION["on"] = False
            a.last_level = None
            a.toaster.hide()

    def test_quit_really_ends_the_program(self):
        import os
        import subprocess
        # a really shown window (only on an invisible platform): Qt skips WA_DontShowOnScreen windows when quitting
        env = dict(os.environ,QT_QPA_PLATFORM="offscreen")
        code = ("import sys; from PySide6.QtCore import QTimer; from PySide6.QtWidgets import QApplication; "
                "import autopanele_qt as ui; "
                "q=QApplication([]); q.setQuitOnLastWindowClosed(False); "
                "a=ui.preview(); QTimer.singleShot(300,a.exit_now); q.exec(); print('ended')")
        done = subprocess.run([sys.executable,"-c",code],capture_output=True,text=True,timeout=25,env=env)
        self.assertIn("ended",done.stdout)

    def story(self):
        """Stats with a clear yesterday: 12 duels, the last 7 won in a row at night."""
        ap = self.app.ap
        today = ui.date.fromisoformat(ap.game_day())
        day = lambda n:(today-ui.timedelta(days=n)).isoformat()
        days = {day(i):dict(earn_exp=200,arena=60,arena_wins=50,arena_losses=10,earn_dollars=100000,clicks=300) for i in range(20)}
        days[day(0)].update(arena_wins=10,earn_exp=5,earn_dollars=5)
        stats = {"days":days,"since":day(19),"total":{"earn_dollars":5000,"arena_wins":40,"earn_exp":9,"bp_wins":3,"quests":2},
                 "by_source":{k:{"earn_dollars":100*i+1} for i,k in enumerate(ap.EARN_SOURCES)},"badges":{},
                 "records":{"arena_wins":{"v":60,"day":day(3)},"earn_exp":{"v":900,"day":day(3)}},
                 "duels":{day(1):"0130+0131-0132+0133-0134+"+"".join(f"02{i:02}+" for i in range(7))}}
        return stats,day

    def test_story_page(self):
        a = self.app
        stats,day = self.story()
        page = a.pages["stats"]
        with patch.object(a.ap,"stats",stats):
            a.navigate("stats")
            page.select(view=0)
            self.paint()
            o = page.overview
            self.assertIn("Vakar",o.head.text())
            self.assertIn("8 pergalės iš eilės, 01:34–02:06",o.run.text())
            self.assertEqual((len(o.ribbon.data),o.ribbon.run),(12,(8,4)))
            self.assertEqual(sum(v for _,v in o.sources.data),sum(v["earn_dollars"] for v in stats["by_source"].values()))
            self.assertFalse(o.back.isVisibleTo(a.root))
            i = [d for d,_ in o.calendar.data].index(day(5))
            o.calendar.pick(i)                                   # a day whose duels were never stored
            self.assertIn("neišsaugota",o.legend.text())
            self.assertTrue(o.back.isVisibleTo(a.root))
            self.paint()
            o.back.click()
            self.assertIn("Vakar",o.head.text())
            for size in ((1000,640),(1700,900)):
                a.root.resize(*size)
                self.paint()
            a.root.resize(1000,640)
        with patch.object(a.ap,"stats",{"total":{}}):            # the very first start
            for view in range(5):
                page.select(view=view)
                self.paint()
            page.select(view=0)

    def test_text_on_every_calendar_shade_is_readable(self):
        from autopanele_qt_istorija import ink, mix
        def lum(h):
            c = ui.QColor(h)
            return sum(k*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                       for k,v in ((.2126,c.redF()),(.7152,c.greenF()),(.0722,c.blueF())))
        for t in ui.THEMES.values():
            for tone in [t["gold"],t["gold_fill"],t["track"]]+[mix(t["track"],t["primary"],i/20) for i in range(21)]:
                a,b = sorted((lum(tone),lum(ink(tone))))
                self.assertGreaterEqual((b+.05)/(a+.05),4.2,tone)

    def enter(self, w):
        from PySide6.QtCore import QEvent, QPointF
        from PySide6.QtGui import QEnterEvent
        self.qt.sendEvent(w,QEnterEvent(QPointF(1,1),QPointF(1,1),QPointF(1,1)))
        ui.HOVER.opening.stop()
        ui.HOVER.open_base()                                     # do not wait for the short delay

    def leave(self, w):
        from PySide6.QtCore import QEvent
        self.qt.sendEvent(w,QEvent(QEvent.Leave))
        ui.HOVER.hide()

    def check_card(self, what):
        card = ui.HOVER.card
        self.assertTrue(ui.HOVER.showing(),what)
        self.assertTrue(self.app.root.rect().contains(card.geometry()),(what,card.geometry()))
        self.assertGreaterEqual(card.body.height(),card.body.heightForWidth(card.body.width()),what)    # no line cut off
        self.assertGreaterEqual(card.height(),card.body.height()+10,what)

    def test_hover_explains_everything(self):
        a = self.app
        stats,day = self.story()
        everything = [w for w in a.root.findChildren(QWidget) if hasattr(w,"hover_facts")]
        self.assertGreater(len(everything),80)
        seen = set()
        stats["days"][day(0)]["arena_wins"] = 58                 # the record chase is on screen too
        with patch.object(a.ap,"stats",stats), patch.object(a.ap,"schedule",{"dvikovos":ui.time.time()+400,"butas":ui.time.time()+9000}):
            for page,view in (("dashboard",None),("stats",0),("stats",1),("stats",4),("settings",None),("log",None)):
                a.navigate(page)
                if view is not None:
                    a.pages[page].select(view=view)
                self.paint()
                for w in everything:
                    if w.isVisibleTo(a.root):
                        self.enter(w)
                        self.check_card(w)
                        seen.add(w)
                        self.leave(w)
                        self.assertFalse(ui.HOVER.showing())
                for w in a.pages[page].findChildren(QWidget):    # parts of drawings: days, duels, bars, upcoming jobs
                    if not w.isVisibleTo(a.root):
                        continue
                    if hasattr(w,"area") and w.data:
                        for i in range(len(w.data)):
                            ui.HOVER.peek(w,w.area(i),w.facts(i))
                            self.check_card((w,i))
                    elif isinstance(w,ui.Graph) and w.data and w.height()!=9:
                        w.select(len(w.data)-1)
                        self.check_card(w)
                ui.HOVER.hide()
            a.navigate("dashboard")
            up = a.pages["dashboard"].upcoming
            self.assertEqual(up.about(0)["title"],"Arena")
        self.assertGreater(len(seen),80)
        self.assertFalse(ui.HOVER.showing())

    def test_hover_goes_away(self):
        a = self.app
        a.navigate("stats")
        a.pages["stats"].select(view=4)
        self.paint()
        badge = a.pages["stats"].collection.groups[0][1].items[0]
        ui.HOVER.card = None                                     # the very first card must fit its text as well
        self.enter(badge)
        self.check_card(badge)
        a.navigate("dashboard")                                  # its page is gone, so must be the explanation
        self.assertFalse(ui.HOVER.showing())
        a.pages["stats"].select(view=0)

    def test_while_you_were_away(self):
        a = self.app
        stats,_ = self.story()
        card = a.pages["dashboard"].away
        a.navigate("dashboard")
        now = ui.time.time()
        with patch.object(a.ap,"stats",stats), patch.object(a,"seen",None), patch.object(a,"was_present",False), \
             patch.object(a,"present",lambda:here[0]), patch.object(ui.time,"time",lambda:now+gone[0]):
            here,gone = [True],[0]
            a.look_around()
            self.assertTrue(card.isHidden())                     # nothing to compare with yet
            here[0] = False
            a.look_around()
            stats["total"]["earn_dollars"] += 74900
            here[0],gone[0] = True,600
            a.look_around()
            self.assertTrue(card.isHidden())                     # ten minutes is not "away"
            here[0] = False
            a.look_around()
            stats["total"].update(earn_dollars=999000,earn_exp=500,arena_wins=90,bp_wins=70,quests=9,earn_emerald=55.5)
            here[0],gone[0] = True,600+7*3600
            a.look_around()
            self.assertFalse(card.isHidden())
            self.assertIn("7 val.",card.title.text())
            for width in (1000,1500):
                a.root.resize(width,640)
                self.paint()
                shown = [c for c in card.parts if c.isVisibleTo(card)]
                self.assertGreaterEqual(len(shown),4)
                for c in shown:
                    self.assertGreaterEqual(c.width(),c.sizeHint().width())
            card.close_button.click()
            self.assertTrue(card.isHidden())
            a.look_around()
            self.assertTrue(card.isHidden())
        a.root.resize(1000,640)

    def test_record_chase_and_party(self):
        a = self.app
        stats,day = self.story()
        a.navigate("dashboard")
        chase = a.pages["dashboard"].chase
        with patch.object(a.ap,"stats",stats), patch.object(a,"party",None), patch.dict(a.ap.state,arena_streak={}):
            a.refresh_status()
            self.assertTrue(chase.isHidden())
            stats["days"][day(0)]["arena_wins"] = 58
            a.refresh_status()
            self.assertIn("trūksta 2",chase.text.text())
            self.assertFalse(chase.isHidden())
            a.toaster.setText("")
            stats["days"][day(0)]["arena_wins"] = 61
            a.refresh_status()
            self.assertEqual(a.toaster.text(),"Naujas arenos pergalių rekordas!")
            a.toaster.setText("")
            stats["days"][day(0)]["arena_wins"] = 62
            stats["badges"]["run10"] = ""                        # had it before badges existed: no party
            a.refresh_status()
            self.assertEqual(a.toaster.text(),"")
            stats["badges"]["run30"] = day(0)
            a.refresh_status()
            self.assertIn("Nesustabdoma serija",a.toaster.text())
        a.toaster.hide()
        a.refresh_status()

    def test_week_card(self):
        from PySide6.QtWidgets import QFileDialog
        import tempfile
        from pathlib import Path
        import autopanele_qt_istorija as I
        a = self.app
        stats,_ = self.story()
        with patch.object(a.ap,"stats",stats):
            d = I.WeekDialog(a)
            facts = I.week_facts(a.ap,d.mondays[0])
            self.assertEqual(facts["days"],7)
            self.assertEqual((d.image.width(),d.image.height()),(1080,1080))
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder,"kortelė.png")
                with patch.object(QFileDialog,"getSaveFileName",lambda *_:(str(path),"")):
                    d.save()
                self.assertGreater(path.stat().st_size,10000)
            d.choose(1)
            d.deleteLater()
        with patch.object(a.ap,"stats",{"total":{}}):
            I.WeekDialog(a).deleteLater()

    def test_input(self):
        a = self.app
        a.navigate("log")
        a.entry.setEchoMode(QLineEdit.Password)
        a.entry.setText("test-secret")
        a.on_enter()
        self.assertEqual(a.inp.lines.get_nowait(),"test-secret")
        self.assertNotIn("test-secret",a.text.toPlainText())
        self.assertNotIn("test-secret",a.history)
        a.entry.setEchoMode(QLineEdit.Normal)


if __name__=="__main__":
    unittest.main()

