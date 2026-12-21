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

