"""Vietinė Qt → Chromium patikra. Jokio tikro profilio, žaidimo ar interneto."""
import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch, MagicMock
from PySide6.QtCore import QBuffer, QIODevice, QPoint, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from playwright.sync_api import sync_playwright


class ViewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(temp.cleanup)
        cls.data = temp.name
        env = patch.dict(os.environ, AUTOPANELE_DUOMENYS=cls.data)
        env.start()
        cls.addClassCleanup(env.stop)
        import autopanele_qt as ui
        cls.qt = QApplication.instance() or QApplication([])
        cls.qt.setStyle("Fusion")
        cls.addClassCleanup(ui.MOTION.update, dict(ui.MOTION))
        ui.MOTION["on"] = False
        def hidden(w):
            w.setAttribute(Qt.WA_DontShowOnScreen)
            QWidget.show(w)
        with patch.object(ui.Window, "show", hidden):
            cls.a = ui.preview()
        cls.ap = cls.a.ap
        cls.view = cls.a.pages["browser"]
        cls.dash = cls.a.pages["dashboard"]

    def setUp(self):
        a,ap = self.a,self.ap
        self.addCleanup(ap.bridge.request, "off")
        self.addCleanup(a.gui.update, dict(a.gui))
        a.gui.update(browser_visible=True,auto_open=True,mini=True,actions_only=True,play_external=False)
        ap.ctl = ap.Control()
        ap.ctl.can_takeover = ap.ctl.headless = ap.ctl.embedded = ap.ctl.has_credentials = True
        ap.ctl.status = "laukiama kito veiksmo"
        ap.ctl.enabled = list(ap.TASKS)
        self.view.config_open = False
        a.root.resize(1000,640)
        a.navigate("dashboard")
        QTest.qWait(50)

    def test_controls_visibility_and_settings(self):
        a,ap,b = self.a,self.ap,self.view
        self.assertEqual(ap.bridge.mode,"off")
        a.nav["browser"].click()
        self.assertEqual(ap.bridge.mode,"full")
        b.visibility.click()
        self.assertFalse(a.gui["browser_visible"])
        self.assertTrue(b.panel.isVisible())
        self.assertTrue(b.start.isVisible())
        self.assertTrue(a.take.isVisible())
        b.options["mini"].click()
        self.assertFalse(a.gui["mini"])
        b.start.click()
        self.assertEqual(ap.bridge.mode,"full")
        self.assertFalse(b.panel.isVisible())
        a.navigate("dashboard")
        ap.ctl.status = "vykdoma užduotis „dvikovos“"
        a.refresh_status()
        self.assertEqual(ap.bridge.mode,"off")
        b.options["mini"].click()
        self.assertEqual(ap.bridge.mode,"mini")
        a.root.hide()
        b.sync()
        self.assertEqual(ap.bridge.mode,"off")
        a.root.show()
        b.sync()
        self.assertEqual(ap.bridge.mode,"mini")
        a.navigate("log")
        self.assertEqual(ap.bridge.mode,"off")

    def pictures_per_second(self, playing):
        """Kiek skirtingų kadrų langas parodo, kai naršyklė jų siunčia daugiau, nei spėjama rodyti."""
        a,ap,view = self.a,self.ap,self.view.view
        ap.ctl.takeover = "active" if playing else None
        a.navigate("browser")
        picture = QImage(64,45,QImage.Format_RGB32)
        picture.fill(Qt.red)
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        picture.save(buffer,"JPEG")
        jpeg,stop = bytes(buffer.data()),threading.Event()
        def browser():
            while not stop.wait(.005):
                with ap.bridge._lock:
                    ap.bridge._jpeg = bytes(bytearray(jpeg))
                    ap.bridge._interactive = playing
        t = threading.Thread(target=browser,daemon=True)
        t.start()
        shown = []
        put = view.put
        def seen(*args):
            put(*args)
            if not view.image.isNull() and view.image.cacheKey() not in shown[-1:]:
                shown.append(view.image.cacheKey())
        try:
            QTest.qWait(300)
            self.assertEqual(view.playing,playing)
            with patch.object(view,"put",seen):
                start = time.monotonic()
                QTest.qWait(1000)
                return len(shown)/(time.monotonic()-start)
        finally:
            stop.set()
            t.join(timeout=2)

    def test_playing_shows_pictures_faster(self):
        self.assertGreater(self.pictures_per_second(True),30)

    def test_watching_stays_light(self):
        self.pictures_per_second(True)
        self.assertLess(self.pictures_per_second(False),30)

    def wait_for(self, condition, message, timeout=9):
        until = time.monotonic()+timeout
        while not condition():
            if self.errors:
                raise self.errors[0]
            self.assertLess(time.monotonic(),until,message)
            QTest.qWait(25)

    def test_interactive_player_tab_and_handback(self):
        a,ap,b = self.a,self.ap,self.view
        self.errors = []
        stopped,clicked,typed,returned = (threading.Event() for _ in range(4))
        origin = "https://local-test.invalid"
        content = """<html><body style="background:#5e3984">
        <input style="position:absolute;left:480px;top:380px;width:320px;height:140px"
          onclick="window.clicked()" oninput="if(this.value=='labas')window.typed()"></body></html>"""
        def worker():
            try:
                with sync_playwright() as pw:
                    ctx = pw.chromium.launch_persistent_context(os.path.join(self.data,"profile"),
                          offline=True,service_workers="block",viewport={"width":1280,"height":900},headless=True)
                    ctx.route("**/*",lambda route:route.fulfill(content_type="text/html",body=content))
                    ctx.expose_function("clicked",clicked.set)
                    ctx.expose_function("typed",typed.set)
                    page = ctx.pages[0]
                    page.goto(origin+"/watch")
                    ap.guard_page(page)
                    ap.ctl.page = page
                    ap.ctl.browser_thread = threading.get_ident()
                    ap.ctl.status = "vykdoma užduotis „dvikovos“"
                    try:
                        while not stopped.is_set():
                            try:
                                ap.nap(.25)
                            except ap.TakeoverRequested:
                                ap.take_control(page)
                                self.assertEqual(ctx.pages,[page])
                                self.assertEqual(page.url,origin+"/watch")
                                returned.set()
                                break
                    finally:
                        ap.bridge.close()
                        ap.ctl.page = ap.ctl.browser_thread = None
                        ctx.close()
            except Exception as e:
                self.errors.append(e)
        with patch.object(ap,"BASE_URL",origin), patch.object(ap,"read_header"):
            t = threading.Thread(target=worker,daemon=True)
            t.start()
            try:
                self.wait_for(lambda:self.dash.preview.isVisible(),"nėra mažos peržiūros")
                QTest.mouseClick(self.dash.preview.view, Qt.LeftButton)
                self.assertEqual(a.page,"browser")
                self.wait_for(lambda:b.view.isVisible(),"nėra didelės peržiūros")
                QTest.mouseClick(b.view,Qt.LeftButton)
                QTest.qWait(200)
                self.assertFalse(clicked.is_set())
                a.take.click()
                self.wait_for(lambda:b.view.playing and b.view.isVisible(),"nepavyko perimti valdymo")
                self.assertFalse(ap.ctl.external)
                a.root.resize(1270,680)
                QTest.qWait(80)
                QTest.mouseClick(b.view,Qt.LeftButton,pos=QPoint(2,2))
                QTest.qWait(100)
                self.assertFalse(clicked.is_set())
                QTest.mouseClick(b.view,Qt.LeftButton,pos=b.view.target().center())
                self.wait_for(clicked.is_set,"paspaudimas nepasiekė naršyklės")
                QTest.keyClicks(b.view,"labas")
                self.wait_for(typed.is_set,"tekstas nepasiekė naršyklės")
                b.zoom.click()
                self.assertTrue(a.focus_mode)
                self.assertTrue(b.give_back.isVisible())
                b.zoom.click()
                self.assertFalse(a.focus_mode)
                a.take.click()
                self.wait_for(returned.is_set,"nepavyko grąžinti kontrolės")
                self.assertIsNone(ap.ctl.takeover)
                self.assertFalse(ap.bridge.snapshot()[3])
            finally:
                stopped.set()
                ap.ctl.takeover_end = True
                t.join(timeout=10)
                self.assertFalse(t.is_alive())
                if self.errors:
                    raise self.errors[0]

    def test_external_requested_restarts_before_any_bot_work(self):
        a,ap = self.a,self.ap
        a.gui["play_external"] = True
        a.take.click()
        self.assertTrue(ap.ctl.external)
        with self.assertRaises(ap.RelaunchRequested):
            ap.take_control(MagicMock())
        self.assertTrue(ap.ctl.takeover_restore_headless)
        self.assertFalse(ap.ctl.headless)
        self.assertEqual(ap.ctl.takeover,"request")
        # Atskirame lange uždarius žaidėjos kortelę grįžtama į ankstesnį režimą.
        page = MagicMock()
        page.is_closed.return_value = False
        page.context.new_page.return_value.is_closed.return_value = True
        with self.assertRaises(ap.RelaunchRequested):
            ap.take_control(page)
        self.assertTrue(ap.ctl.headless)
        self.assertIsNone(ap.ctl.takeover)
        self.assertFalse(ap.ctl.takeover_restore_headless)

    def test_idle_while_paused_can_show_and_park_without_running_tasks(self):
        ap = self.ap
        page = MagicMock()
        page.url = "about:blank"
        def goto(url,**kwargs):
            page.url = url
        page.goto.side_effect = goto
        ap.ctl.paused = True
        ap.ctl.enabled = ["dvikovos"]
        phases = iter(["full"]*4+["off"]*4+["quit"])
        def tick(_):
            phase = next(phases)
            if phase=="quit":
                ap.ctl.quit = True
            else:
                ap.bridge.request(phase)
        with patch.object(ap,"schedule",{"dvikovos":time.time()+900}), patch.object(ap,"check_new_day"), \
                patch.object(ap.time,"sleep",side_effect=tick):
            with self.assertRaises(ap.QuitRequested):
                ap.wait_until_next(page)
        self.assertTrue(ap.ctl.paused)
        self.assertEqual([x.args[0] for x in page.goto.call_args_list],[ap.BASE_URL+"/welcome.php","about:blank"])

    def test_native_switch_preserves_pause(self):
        ap = self.ap
        ap.ctl.paused = True
        with patch("builtins.input",side_effect=["h",EOFError()]):
            ap.command_listener()
        self.assertTrue(ap.ctl.paused)
        self.assertFalse(ap.ctl.headless)
        self.assertTrue(ap.ctl.relaunch)

    def test_worker_exit_cannot_leave_an_uncancellable_handoff(self):
        a,ap = self.a,self.ap
        ap.ctl.takeover = "request"
        ap.ctl.takeover_restore_headless = ap.ctl.external = True
        a.navigate("browser")
        self.assertIn("Atšaukti",a.take.text())
        with patch.object(a,"bot_done",False), patch.object(a,"show"), patch.object(a.inp,"feed"):
            a.on_bot_done(0)
            self.assertIsNone(ap.ctl.takeover)
            self.assertFalse(ap.ctl.external or ap.ctl.takeover_restore_headless or ap.ctl.can_takeover)
            self.assertEqual(ap.bridge.mode,"off")
            for key in ("log","browser","dashboard"):
                a.navigate(key)
                self.assertEqual(a.take.text().strip(),"Paleisti iš naujo")
                self.assertTrue(a.banner.isHidden())
                self.assertTrue(a.pause.isHidden() and a.every.isHidden())
            with patch.object(a,"restart_bot") as restart:
                a.take.click()
                restart.assert_called_once()
            with patch("autopanele_gui.subprocess.Popen") as launch, patch.object(a,"exit_now") as stop:
                a.take.click()
                self.assertIn("--restart",launch.call_args.args[0])
                stop.assert_called_once()
        a.entry.setEnabled(True)

    def test_no_player_image_moves_to_external_window(self):
        ap = self.ap
        ap.ctl.takeover = "request"
        page = MagicMock()
        player = page.context.new_page.return_value
        player.is_closed.return_value = False
        with patch.object(ap,"bridge") as bridge, patch.object(ap.time,"monotonic",side_effect=[1,15]):
            bridge.mode = "full"
            bridge.snapshot.return_value = (1,None,"",False)
            with self.assertRaises(ap.RelaunchRequested):
                ap.take_control(page)
        self.assertFalse(ap.ctl.headless)
        self.assertTrue(ap.ctl.takeover_restore_headless)
        self.assertEqual(ap.ctl.takeover,"request")
        self.assertTrue(ap.ctl.browser_note)
        player.close.assert_called_once()

if __name__=="__main__":
    unittest.main()
