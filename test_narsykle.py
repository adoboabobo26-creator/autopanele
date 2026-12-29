"""Vietinis testas su laikinu „Chromium“ profiliu. Be žaidimo ir be tinklo."""
import io
import tempfile
import time
import unittest
from unittest.mock import Mock, patch
from PIL import Image
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
from autopanele_narsykle import BrowserBridge


MOUSE = "Input.dispatchMouseEvent"
KEY = "Input.dispatchKeyEvent"
TEXT = "Input.insertText"


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.b = BrowserBridge()
        self.page = Mock()
        self.page.is_closed.return_value = False
        self.cdp = self.page.context.new_cdp_session.return_value
        self.addCleanup(self.b.close)

    def test_allowed_and_stream_failure(self):
        b, page = self.b, self.page
        b.poll(page)
        b.request("full")
        b.poll(page, True, lambda p: False)
        self.cdp.send.assert_not_called()
        self.cdp.send.side_effect = RuntimeError("private URL")
        b.poll(page, True)
        gen, frame, error, control = b.snapshot()
        self.assertTrue(error)
        self.assertNotIn("private", error)
        self.assertIsNone(frame)
        self.assertFalse(control)
        self.assertFalse(b.send(gen, TEXT, {"text": "a"}))
        self.cdp.detach.assert_called_once()
        self.cdp.send.reset_mock(side_effect=True)
        b.poll(page, True)
        self.cdp.send.assert_not_called()
        b.request("off")
        self.assertEqual(b.snapshot()[1:], (None, "", False))

    def test_latest_frame_only_and_event_lifetime(self):
        b, page = self.b, self.page
        b.request("full")
        b.poll(page, True)
        handler = dict(call.args for call in self.cdp.on.call_args_list)["Page.screencastFrame"]
        for data in ("YQ==", "Yg=="):
            handler(dict(data=data, sessionId=7, metadata={}))
        gen, frame, error, control = b.snapshot()
        self.assertEqual((frame, error, control), (b"b", "", True))
        self.assertFalse(b.send(gen, "Page.navigate", {}))
        for x in range(50):
            self.assertTrue(b.send(gen, MOUSE, dict(type="mouseMoved", x=x, y=0)))
        self.assertEqual(b.poll(page, True), 1)
        self.cdp.send.assert_called_with(MOUSE, dict(type="mouseMoved", x=49, y=0))
        self.assertTrue(b.send(gen, TEXT, {"text": "a"}))
        b.request("off")
        handler(dict(data="YQ==", sessionId=7, metadata={}))
        self.assertFalse(b.send(gen, TEXT, {"text": "b"}))
        self.assertEqual(b.snapshot()[1:], (None, "", False))
        self.assertEqual(b.poll(page, True), 0)
        self.cdp.detach.assert_called_once()

    def test_slow_dialog_never_replays_click(self):
        b = self.b
        b.request("full")
        b.poll(self.page, True)
        handler = dict(call.args for call in self.cdp.on.call_args_list)["Page.screencastFrame"]
        handler(dict(data="YQ==", sessionId=7, metadata={}))
        gen = b.snapshot()[0]
        for _ in range(2):
            self.assertTrue(b.send(gen, MOUSE, dict(type="mousePressed", x=1, y=1)))
        self.cdp.send.side_effect = [PlaywrightTimeout("dialog"), {"data": "Yg=="}]
        b.poll(self.page, True)
        self.assertNotEqual(b.snapshot()[0], gen)
        self.assertEqual(b.snapshot()[1:], (None, "", False))
        b.poll(self.page, True)
        self.assertEqual(b.snapshot()[1:], (b"b", "", True))
        sent = [call.args[0] for call in self.cdp.send.call_args_list]
        self.assertEqual(sent.count(MOUSE), 1)

    def test_static_page_still_gets_frame(self):
        b = self.b
        b.request("mini")
        self.cdp.send.return_value = {"data": "YQ=="}
        with patch("autopanele_narsykle.time.monotonic", return_value=2) as now:
            b.poll(self.page, True)
            now.return_value = 3
            b.poll(self.page, True)
        self.assertEqual(b.snapshot()[1:], (b"a", "", False))


class ChromiumTest(unittest.TestCase):
    HTML = """<!doctype html><meta charset="utf-8">
        <body style="height:3000px;background:#bb0000">
        <input style="position:absolute;left:40px;top:50px;width:200px;height:40px">
        <script>
        window.dragged = false
        window.pressed = false
        onmousemove = e => { if (e.buttons === 1 && e.clientX > 340) dragged = true }
        onkeydown = e => { if (e.key === 'Enter') pressed = true }
        </script>"""

    def setUp(self):
        profile = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(profile.cleanup)
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        ctx = pw.chromium.launch_persistent_context(profile.name, headless=True,
                viewport={"width": 1280, "height": 900}, offline=True)
        self.addCleanup(ctx.close)
        self.page = ctx.pages[0] if ctx.pages else ctx.new_page()
        self.page.set_content(self.HTML)
        self.b = BrowserBridge()
        self.addCleanup(self.b.close)

    def picture(self, interactive, channel=0):
        end = time.monotonic() + 6
        while time.monotonic() < end:
            self.b.poll(self.page, interactive)
            self.page.wait_for_timeout(20)
            gen, data, error, control = self.b.snapshot()
            self.assertFalse(error, error)
            if data:
                with Image.open(io.BytesIO(data)) as im:
                    pixel = im.getpixel((im.width // 2, im.height // 2))
                    if pixel[channel] > 140:
                        self.assertEqual(control, interactive)
                        return gen
        self.fail("Per 6 s neatėjo laukiamas naršyklės kadras")

    def test_from_preview_to_play_and_back(self):
        b, page = self.b, self.page
        b.request("mini")
        mini = self.picture(False)
        self.assertFalse(b.send(mini, TEXT, dict(text="ne")))
        b.request("full")
        watch = self.picture(False)
        self.assertFalse(b.send(watch, TEXT, dict(text="ne")))
        gen = self.picture(True)
        self.assertFalse(b.send(watch, TEXT, dict(text="ne")))

        def mouse(kind, x, y, buttons):
            self.assertTrue(b.send(gen, MOUSE, dict(type=kind, x=x, y=y, buttons=buttons,
                    button="left", clickCount=1)))

        mouse("mousePressed", 90, 75, 1)
        mouse("mouseReleased", 90, 75, 0)
        self.assertTrue(b.send(gen, TEXT, dict(text="ąžuolas")))
        for kind in ("keyDown", "keyUp"):
            self.assertTrue(b.send(gen, KEY, dict(type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13)))
        mouse("mousePressed", 310, 120, 1)
        mouse("mouseMoved", 380, 120, 1)
        mouse("mouseReleased", 380, 120, 0)
        self.assertTrue(b.send(gen, MOUSE, dict(type="mouseWheel", x=70, y=200, deltaX=0, deltaY=120)))
        self.assertEqual(b.poll(page, True), 9)
        page.wait_for_function("window.scrollY > 0", timeout=2500)
        self.assertEqual(page.locator("input").input_value(), "ąžuolas")
        self.assertTrue(page.evaluate("dragged && pressed"))
        page.evaluate("document.body.style.background='#00bb00'")
        self.assertEqual(self.picture(True, channel=1), gen)
        self.assertTrue(b.send(gen, TEXT, dict(text="sena")))
        page.goto("data:text/html,<body style='background:blue'>Next")
        self.assertEqual(b.poll(page, True), 0)
        self.assertFalse(b.send(gen, TEXT, dict(text="sena")))
        self.picture(True, channel=2)
        b.poll(page, True, lambda p: False)
        self.assertEqual(b.snapshot()[1:], (None, "", False))
        self.picture(False, channel=2)
        b.close()
        self.assertEqual(b.snapshot()[1:], (None, "", False))


if __name__ == "__main__":
    unittest.main()
