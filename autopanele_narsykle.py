"""Vietinis „Chromium“ vaizdas. Visos „Playwright“ operacijos vyksta roboto gijoje.

Į langą perduodamas tik naujausias JPEG atmintyje. Naršyklės dydis nesikeičia,
o pasikeitus kortelei ar dokumentui ankstesnio vaizdo paspaudimai atmetami.
"""
import base64
import inspect
import threading
import time
from collections import deque
from contextlib import suppress
from playwright.sync_api import TimeoutError as PlaywrightTimeout


INPUT = {"Input.dispatchMouseEvent", "Input.dispatchKeyEvent", "Input.insertText"}
FAILED = "Nepavyko parodyti žaidimo. Gali atidaryti atskirą langą."


class BrowserBridge:
    def __init__(self):
        self._lock = threading.Lock()
        self._mode = "off"
        self._generation = 0
        self._jpeg, self._error, self._interactive = None, "", False
        self._events = deque()
        self._stream = None
        self._retry_at = 0

    def _reset(self, error=""):
        # Kviečiama tik su užraktu. Čia niekada nelaukiama naršyklės.
        self._generation += 1
        self._jpeg, self._error, self._interactive = None, error, False
        self._events.clear()
        return self._generation

    @property
    def mode(self):
        with self._lock:
            return self._mode

    def request(self, mode):
        """Langas gali tuoj pat nutraukti vaizdo rodymą ir valdymą."""
        if mode not in ("off", "mini", "full"):
            raise ValueError(mode)
        with self._lock:
            if self._mode != mode:
                self._mode = mode
                self._retry_at = 0
                self._reset()

    def snapshot(self):
        with self._lock:
            return self._generation, self._jpeg, self._error, self._interactive

    def send(self, generation, method, params):
        """Iš Qt gijos. Nesiųsti paspaudimo, jei langas teberodo seną kadrą."""
        with self._lock:
            if generation != self._generation or not self._interactive or method not in INPUT:
                return False
            event = method, dict(params)
            if (params.get("type") == "mouseMoved" and self._events
                    and self._events[-1][1].get("type") == "mouseMoved"):
                self._events[-1] = event
            elif len(self._events) >= 128:
                # Po užstrigimo geriau praleisti veiksmus nei netikėtai juos atkartoti.
                self._reset()
                return False
            else:
                self._events.append(event)
            return True

    def _detach(self):
        stream, self._stream = self._stream, None
        if stream is not None:
            stream.stop()

    def close(self):
        """Roboto gijoje, prieš uždarant kortelę ar grąžinant valdymą."""
        with self._lock:
            self._reset()
            self._retry_at = 0
        self._detach()

    def poll(self, page, interactive=False, allowed=None):
        """Roboto gijoje. Grąžina perduotų veiksmų skaičių. Peržiūra neprivaloma."""
        with self._lock:
            mode, generation = self._mode, self._generation
            retry_at = self._retry_at
        try:
            if mode == "off" or page is None or page.is_closed() or (allowed and not allowed(page)):
                if self._stream is not None or retry_at:
                    self.close()
                return 0
            if time.monotonic() < retry_at:
                return 0
            interactive = bool(interactive and mode == "full")
            s = self._stream
            if (s is None or s.page is not page or s.interactive != interactive
                    or s.generation != generation):
                with self._lock:
                    if generation != self._generation:
                        return 0
                    generation = self._reset()
                    self._retry_at = 0
                self._detach()
                s = self._stream = _Stream(self, page, generation, interactive, mode, allowed)
                s.start()
            s.allowed = allowed
            return s.pump()
        except Exception:
            # Atjungta kortelė ar nepalaikoma komanda neturi sustabdyti roboto.
            with self._lock:
                if self._mode == mode:
                    self._reset(FAILED)
                    self._retry_at = time.monotonic() + 3
            self._detach()
            return 0


class _Stream:
    def __init__(self, bridge, page, generation, interactive, mode, allowed):
        self.bridge, self.page, self.generation = bridge, page, generation
        self.interactive, self.allowed = interactive, allowed
        self.mini = mode == "mini"
        self.every = 1 if interactive else (5 if self.mini else 2)
        self.quality = 65 if self.mini else 85
        self.cdp = None
        self.broken = False
        self.document_at = 0
        self.next_capture = time.monotonic() + 0.6

    def call(self, method, params=None):
        return self.cdp.send(method, params or {}, **self.timeout)

    def start(self):
        self.cdp = self.page.context.new_cdp_session(self.page)
        # Playwright nuo 1.65 leidžia apriboti CDP užklausos trukmę.
        self.timeout = {"timeout": 1800} if "timeout" in inspect.signature(self.cdp.send).parameters else {}
        self.page.on("framenavigated", self.navigated)
        self.cdp.on("Page.screencastFrame", self.frame)
        self.cdp.on("close", self.disconnected)
        self.call("Page.startScreencast", dict(format="jpeg", quality=self.quality,
                  maxWidth=480 if self.mini else 1280, maxHeight=338 if self.mini else 900,
                  everyNthFrame=self.every))

    def stop(self):
        with suppress(Exception):
            self.page.remove_listener("framenavigated", self.navigated)
        if self.cdp is not None:
            with suppress(Exception):
                self.cdp.remove_listener("close", self.disconnected)
                self.cdp.remove_listener("Page.screencastFrame", self.frame)
                self.call("Page.stopScreencast")
            with suppress(Exception):
                self.cdp.detach()

    def disconnected(self, *_):
        self.broken = True

    def invalidate(self):
        with self.bridge._lock:
            if self.generation == self.bridge._generation:
                self.generation = self.bridge._reset()

    def navigated(self, frame):
        if frame is self.page.main_frame:
            self.document_at = time.time()
            self.next_capture = time.monotonic() + 0.6
            self.invalidate()

    def permitted(self):
        return not self.page.is_closed() and (self.allowed is None or self.allowed(self.page))

    def publish(self, data):
        if not self.permitted():
            return
        jpeg = base64.b64decode(data)
        with self.bridge._lock:
            if self.generation == self.bridge._generation:
                self.bridge._jpeg = jpeg
                self.bridge._interactive = self.interactive
                self.next_capture = time.monotonic() + 3 if self.every > 1 else float("inf")

    def frame(self, event):
        try:
            if event["metadata"].get("timestamp", time.time()) >= self.document_at:
                self.publish(event["data"])
        except Exception:
            self.broken = True
        # Net atmestą kadrą reikia patvirtinti, kitaip „Chromium“ sustabdo srautą.
        try:
            self.call("Page.screencastFrameAck", {"sessionId": event["sessionId"]})
        except Exception:
            self.broken = True

    def pump(self):
        if self.broken:
            raise RuntimeError("Nutrūko vaizdo ryšys")
        # „Chromium“ siunčia tik pakitusius kadrus. Pradėjus rodyti statišką
        # puslapį, retinant srautą net pirmo kadro gali neatsiųsti.
        if time.monotonic() >= self.next_capture and self.permitted():
            generation = self.generation
            image = self.call("Page.captureScreenshot", dict(format="jpeg", quality=self.quality))
            if self.generation == generation:
                self.publish(image["data"])
        count = 0
        while count < 24 and self.interactive and self.permitted():
            with self.bridge._lock:
                if self.generation != self.bridge._generation or not self.bridge._events:
                    break
                event = self.bridge._events.popleft()
            try:
                self.call(*event)
            except PlaywrightTimeout:
                # Laukiant atsakymo į dialogą paspaudimas gali būti įvykęs, nors
                # CDP jau nebesulaukė atsakymo. Jo nekartojame. Užstrigusį
                # puslapį aptiks kito kadro užklausa.
                self.invalidate()
                self.next_capture = 0
                break
            count += 1
        return count
