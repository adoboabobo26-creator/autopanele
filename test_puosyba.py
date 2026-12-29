"""Portretas atskirame nematomame lange, į žaidimą nesijungiama."""
import unittest
from unittest.mock import patch
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication, QWidget
from autopanele_qt_puosyba import Heroine
from autopanele_qt_ui import MOTION, box, theme


class PortraitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def setUp(self):
        self.enterContext(patch.dict(MOTION,on=True))
        self.root = QWidget()
        self.root.setAttribute(Qt.WA_DontShowOnScreen)
        self.addCleanup(self.root.close)
        self.hero = Heroine(box(self.root),"AutoPanelė")
        theme(self.root,"dark")
        self.root.show()
        self.qt.processEvents()

    def test_blink_keeps_the_status_eye_still(self):
        h = self.hero
        organic = QRect(116,94,43,25)
        status = QRect(62,95,32,28)
        normal, light = h.grab(organic).toImage(), h.grab(status).toImage()
        self.assertTrue(h.next_blink.isActive())
        h.next_blink.stop()
        h.next_blink.timeout.emit()
        h.blink.setCurrentTime(80)
        self.assertNotEqual(h.grab(organic).toImage(),normal)
        self.assertEqual(h.grab(status).toImage(),light)
        h.blink.setCurrentTime(h.blink.duration())
        self.assertEqual(h.grab(organic).toImage(),normal)
        self.assertTrue(h.next_blink.isActive())

    def test_celebration_and_motion_limits(self):
        h = self.hero
        normal = h.grab().toImage()
        h.celebrate()
        h.sparkle.setCurrentTime(550)
        self.assertNotEqual(h.grab().toImage(),normal)
        h.sparkle.setCurrentTime(h.sparkle.duration())
        self.assertEqual(h.grab().toImage(),normal)
        self.assertTrue(h.next_blink.isActive())
        for state in ("gold","warn","sky","hidden","still"):
            h.show_state("ok",True)
            h.celebrate()
            h.sparkle.setCurrentTime(450)
            if state=="hidden":
                self.root.hide()
            elif state=="still":
                MOTION["on"] = False
                h.show_state("ok",True)
            else:
                h.show_state(state,False)
            h.celebrate()
            self.assertFalse(h.next_blink.isActive(),state)
            self.assertEqual(h.sparkle.state(),h.sparkle.State.Stopped,state)
            self.assertEqual(h.sparkle.currentValue(),0.,state)
            self.assertIsNone(h.pulse,state)
            self.root.show()


if __name__=="__main__":
    unittest.main()
