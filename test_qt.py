"""Run with python test_qt.py. No bot, live settings, browser or network."""
import sys
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QWidget, QLineEdit
import autopanele_qt as ui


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
                    for i in [1,2,3,0]:
                        a.pages[key].select(view=i)
                        self.paint()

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
                    out[it.fragment().text()[11:]] = it.fragment().charFormat().foreground().color().name()
                    it += 1
                block = block.next()
            return out
        for _ in range(2):
            a.toggle_theme()
            got = colours()
            for text,tone in (("BP energija: 5","text"),("Arenos pergale","gold"),("Klaida","warn")):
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

    def test_numbers_and_feed(self):
        from autopanele_qt_pages import pretty, brief
        for raw,shown in (("1,914","1 914"),("10.22m","10,22 mln."),("838","838"),(40,"40"),("1.5B","1,5 mlrd."),
                          ("12,345,678","12 345 678"),("?","?")):
            self.assertEqual(pretty(raw).replace("\u00a0"," "),shown)
        self.assertEqual(brief("Arenos pergalė: taškai +5 [340 | 8 378], raktai +15 [1 | 2]   [šią sesiją | iš viso]"),
                         "Arenos pergalė: taškai +5, raktai +15")
        self.assertEqual(brief("Pabučiuotas vaikinas +1 | šią sesiją 2 | iš viso 73"),"Pabučiuotas vaikinas +1")

    def test_signs_cover_every_module(self):
        from autopanele_qt_pages import SIGNS, TONES
        self.assertEqual(set(SIGNS),set(ui.M.MODULES))
        self.assertEqual(set(TONES),set(ui.M.MODULES))
        blank = bytes(48*48*4)
        from autopanele_stilius import draw_icon
        for name in set(SIGNS.values())|{"diamond","flower","chevron","eye","eye_off","gear"}:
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
                    self.assertIsNotNone(a.portrait.spin)
                    QTest.qWait(600)
                    self.paint()
                a.refresh_status()
                self.assertIsNone(a.portrait.spin)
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

