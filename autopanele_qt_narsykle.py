"""Naršyklė. Qt gija mato tik paskutinį kadrą, o Playwright valdo roboto gija."""
import time
from PySide6.QtCore import Qt, QRect, QEvent
from PySide6.QtGui import QImage, QPainter, QColor
from PySide6.QtWidgets import QWidget, QFrame
from autopanele_qt_pages import Choice
from autopanele_qt_ui import P, IGNORE, box, frame, row, label, button, check, icon, Switch

VIEW = (1280, 900)
IDLE = (5, 10, 20, 30, 60)
MOUSE = {Qt.LeftButton: ("left", 1), Qt.RightButton: ("right", 2), Qt.MiddleButton: ("middle", 4)}
KEYS = {Qt.Key_Backspace: ("Backspace",8), Qt.Key_Tab: ("Tab",9), Qt.Key_Return: ("Enter",13),
        Qt.Key_Enter: ("Enter",13), Qt.Key_Escape: ("Escape",27), Qt.Key_Space: (" ",32),
        Qt.Key_PageUp: ("PageUp",33), Qt.Key_PageDown: ("PageDown",34), Qt.Key_End: ("End",35),
        Qt.Key_Home: ("Home",36), Qt.Key_Left: ("ArrowLeft",37), Qt.Key_Up: ("ArrowUp",38),
        Qt.Key_Right: ("ArrowRight",39), Qt.Key_Down: ("ArrowDown",40), Qt.Key_Delete: ("Delete",46),
        Qt.Key_Control: ("Control",17), Qt.Key_Shift: ("Shift",16), Qt.Key_Alt: ("Alt",18)}


def modifiers(e):
    return sum(bit for flag,bit in ((Qt.AltModifier,1),(Qt.ControlModifier,2),(Qt.MetaModifier,4),
                                    (Qt.ShiftModifier,8)) if e.modifiers() & flag)


class GameView(QWidget):
    """Įvestis taikoma tik tam žaidėjos kadrui, kurį ji matė. Koordinatės – CSS pikseliais."""
    def __init__(self, app, mini=False):
        super().__init__()
        self.app, self.mini = app, mini
        self.setMouseTracking(True)
        self.setSizePolicy(IGNORE, IGNORE)
        self.setAccessibleName("Žaidimo peržiūra" if mini else "Žaidimo langas")
        self.image, self.data, self.generation = QImage(), None, None
        self.playing = False
        self.point = (0,0)
        self.buttons, self.keys = {}, {}
        self.setCursor(Qt.PointingHandCursor if mini else Qt.ArrowCursor)

    def put(self, generation=None, data=None, playing=False):
        if self.generation != generation or self.playing != playing:
            self.release_inputs()
        if self.data is not data:
            self.data = data
            self.image = QImage.fromData(data, "JPEG") if data else QImage()
            self.update()
        self.generation = generation
        self.playing = playing and not self.mini and not self.image.isNull()
        self.setFocusPolicy(Qt.StrongFocus if self.playing else Qt.NoFocus)

    def target(self):
        scale = min(self.width()/VIEW[0], self.height()/VIEW[1])
        w,h = (round(scale*v) for v in VIEW)
        return QRect((self.width()-w)//2, (self.height()-h)//2, w, h)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(P["surface"]))
        if not self.image.isNull():
            p.drawImage(self.target(), self.image)
        else:
            icon("browser", P["faint"]).paint(p,self.width()//2-18,self.height()//2-18,36,36)
        p.end()

    def send(self, method, **params):
        ctl = self.app.ap.ctl
        if self.playing and ctl.takeover=="active" and not (ctl.external or ctl.takeover_end):
            self.app.ap.bridge.send(self.generation, "Input."+method, params)

    def coords(self, e, clamp=False):
        r,pos = self.target(),e.position()
        if r.isEmpty() or (not clamp and not r.contains(pos.toPoint())):
            return None
        return (max(0,min(VIEW[0]-1,(pos.x()-r.x())*VIEW[0]/r.width())),
                max(0,min(VIEW[1]-1,(pos.y()-r.y())*VIEW[1]/r.height())))

    def mouse(self, e, kind, clicks=1):
        if not self.playing:
            return
        pt = self.coords(e, bool(self.buttons))
        if pt is None:
            return
        self.point = pt
        name, bit = MOUSE.get(e.button(), ("none",0))
        if kind=="mousePressed":
            if not bit:
                return
            self.setFocus()
            self.buttons[name] = (bit,clicks)
        elif kind=="mouseReleased":
            if name not in self.buttons:
                return
            _,clicks = self.buttons.pop(name)
        elif self.buttons:
            name = next(iter(self.buttons))
        self.send("dispatchMouseEvent", type=kind, x=pt[0], y=pt[1], button=name,
                  buttons=sum(b for b,_ in self.buttons.values()), modifiers=modifiers(e),
                  clickCount=0 if kind=="mouseMoved" else clicks)

    def mousePressEvent(self, e):
        if self.mini and e.button()==Qt.LeftButton:
            self.app.navigate("browser")
        else:
            self.mouse(e, "mousePressed")

    def mouseMoveEvent(self, e):
        self.mouse(e, "mouseMoved")

    def mouseReleaseEvent(self, e):
        self.mouse(e, "mouseReleased")

    def mouseDoubleClickEvent(self, e):
        self.mouse(e, "mousePressed", 2)

    def wheelEvent(self, e):
        pt = self.coords(e)
        if pt and self.playing:
            delta = e.pixelDelta() if not e.pixelDelta().isNull() else e.angleDelta()
            self.send("dispatchMouseEvent", type="mouseWheel", x=pt[0], y=pt[1],
                      deltaX=-delta.x(), deltaY=-delta.y(), modifiers=modifiers(e))
            e.accept()
        else:
            e.ignore()

    def event(self, e):
        if e.type() == QEvent.KeyPress and e.key() in (Qt.Key_Tab, Qt.Key_Backtab) and self.playing:
            self.keyPressEvent(e)
            return True
        return super().event(e)

    def keyPressEvent(self, e):
        if e.key()==Qt.Key_Escape and self.app.focus_mode:
            self.app.toggle_focus()
            return
        if not self.playing:
            return
        raw,mods = e.key(),modifiers(e)
        text = e.text() if e.text().isprintable() and not (mods & 7) else ""
        key,vk = KEYS.get(raw, (text or (chr(raw).lower() if 32<=raw<=126 else ""),e.nativeVirtualKey()))
        if raw==Qt.Key_Backtab:
            key,vk = "Tab",9
        if not key:
            return
        if key=="Enter":
            text = "\r"
        code = ("Key"+chr(raw) if 65<=raw<=90 else "Digit"+chr(raw) if 48<=raw<=57 else
                "Space" if key==" " else key)
        params = dict(key=key,code=code,windowsVirtualKeyCode=int(vk or (raw if raw<=127 else 0)))
        self.keys[raw] = params
        self.send("dispatchKeyEvent", type="keyDown" if text else "rawKeyDown", text=text,
                  autoRepeat=e.isAutoRepeat(), modifiers=mods, **params)

    def keyReleaseEvent(self,e):
        if e.key() in self.keys and not e.isAutoRepeat():
            self.send("dispatchKeyEvent", type="keyUp", modifiers=modifiers(e), **self.keys.pop(e.key()))

    def release_inputs(self):
        for name,(_,clicks) in self.buttons.items():
            self.send("dispatchMouseEvent", type="mouseReleased", button=name, buttons=0,
                      x=self.point[0],y=self.point[1],clickCount=clicks)
        for key in self.keys.values():
            self.send("dispatchKeyEvent", type="keyUp", **key)
        self.buttons.clear()
        self.keys.clear()

    def focusOutEvent(self,e):
        self.release_inputs()
        super().focusOutEvent(e)


class MiniPreview(QFrame):
    def __init__(self, app):
        super().__init__()
        self.setObjectName("card")
        body = box(self,pad=10,gap=4)
        head = row(body,4)
        button(head,"Naršyklė",lambda:app.navigate("browser"),"small","expand")
        head.addStretch()
        button(head,"Veikla",lambda:app.pages["browser"].show_activity(),"small")
        self.view = GameView(app,True)
        self.view.setToolTip("Atverti naršyklę")
        body.addWidget(self.view,1)
        self.task = label(body)
        self.task.setAlignment(Qt.AlignCenter)


class BrowserPage(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.started = None
        self.dismissed = None
        self.last_state = None
        self.last_mini = 0
        self.controls_state = None
        self.config_open = False
        self.options = {}
        main = box(self,gap=10)
        tools = row(main,7)
        self.visibility = button(tools,"Rodyti naršyklę",app.toggle_browser,"small","eye")
        self.external = button(tools,"Atskirame lange",app.external_browser,"small","external")
        tools.addStretch()
        self.zoom = button(tools,"Visas ekranas",app.toggle_focus,"small","expand")
        self.settings = button(tools,"Parinktys",self.toggle_settings,"small","sliders",True)
        self.give_back = button(tools,"Grąžinti robotui",app.toggle_takeover,"small","hand_back")
        area = row(main,10)
        content = frame(area,stretch=1,pad=10,gap=6)
        self.view = GameView(app)
        content.addWidget(self.view,1)
        self.blank = QWidget()
        content.addWidget(self.blank,1)
        empty = box(self.blank,gap=8,pad=8)
        empty.addStretch()
        self.badge = label(empty)
        self.heading = label(empty,"","headline",wrap=True)
        self.info = label(empty,wrap=True)
        for item in (self.badge,self.heading,self.info):
            item.setAlignment(Qt.AlignCenter)
        empty.addSpacing(5)
        actions = row(empty)
        actions.addStretch()
        self.start = button(actions,"Rodyti naršyklę",app.toggle_browser,"primary","eye")
        actions.addStretch()
        empty.addStretch()
        self.legend = label(content)
        self.legend.setAlignment(Qt.AlignCenter)
        form = frame(area,pad=15,gap=12)
        self.panel = form.parentWidget()
        self.panel.setFixedWidth(288)
        label(form,"Naršyklės parinktys","bold")
        label(form,"Pradžia","module")
        self.option(form,"mini","Rodyti mažą peržiūrą")
        self.option(form,"actions_only","Tik atliekant veiksmus")
        label(form,"Valdymas","module")
        self.option(form,"auto_open","Perėmus atverti „Naršyklę“")
        self.option(form,"play_external","Žaisti atskirame lange",False)
        line = row(form)
        label(line,"Grąžinti po neveiklumo",stretch=1)
        self.idle = Choice()
        self.idle.setAccessibleName("Grąžinti robotui po neveiklumo")
        for minutes in IDLE:
            self.idle.addItem(f"{minutes} min.", minutes)
        self.idle.setCurrentIndex(IDLE.index(app.ap.ctl.idle_minutes))
        self.idle.activated.connect(lambda _: self.save("idle_minutes",self.idle.currentData()))
        line.addWidget(self.idle)
        form.addStretch()
        label(form,"Peržiūra skirta stebėti. Norėdama žaisti, spausk „Perimti kontrolę“.",wrap=True)

    def option(self, layout, key, title, default=True):
        line = row(layout)
        label(line,title,"when",stretch=1)
        w = Switch(line,title,lambda on:self.save(key,on))
        self.options[key] = w
        check(w,self.app.gui.get(key,default))

    def save(self,key,value):
        self.app.gui[key] = value
        if key=="idle_minutes":
            self.app.ap.ctl.idle_minutes = value
        self.app.save_window()
        self.app.refresh_status()

    def toggle_settings(self):
        self.config_open = not self.config_open
        self.app.refresh_status()

    def show_activity(self):
        self.dismissed = self.app.ap.ctl.status
        self.sync()

    def sync(self, frame_only=False):
        a = self.app
        ap,gui,dash = a.ap,a.gui,a.pages["dashboard"]
        ctl = ap.ctl
        active = ctl.takeover=="active"
        external = active and ctl.external
        enabled = gui.get("browser_visible", True) or active
        work = "vykdoma užduotis" in ctl.status and not ctl.paused and not ctl.takeover
        ok = not (a.bot_done or ap.offline["since"] or ctl.quit)
        if self.dismissed != ctl.status:
            self.dismissed = None
        mini = (enabled and gui.get("mini",True) and self.dismissed is None and not external and
                (active or work or not gui.get("actions_only",True)))
        full = a.page=="browser" and enabled and not external
        mode = "off"
        if ok and a.awake():
            mode = "full" if full else "mini" if a.page=="dashboard" and mini else "off"
        if ap.bridge.mode != mode:
            ap.bridge.request(mode)
            self.started = time.monotonic() if mode!="off" else None
        generation,data,error,interactive = ap.bridge.snapshot()
        manual = active and not ctl.takeover_end and not external
        if (mode=="full" and interactive != manual) or mode=="off":
            data = None
        # Pereinant į kitą žaidimo puslapį keliems kadrams nedingsta visas skydelis.
        if mode=="mini" and data:
            self.last_mini = time.monotonic()
        has_mini = mode=="mini" and time.monotonic()-self.last_mini < .9
        dash.preview.setVisible(has_mini)
        dash.live.setVisible(not has_mini)
        dash.preview.view.put(generation,data if has_mini else None)
        if has_mini:
            dash.preview.task.setText("Valdai tu" if manual else a.status.text().split("   ·")[0])
        self.view.put(generation,data if full else None,manual and interactive and full)
        if a.page!="browser":
            return
        has_view = bool(data) and not self.view.image.isNull()
        visible = enabled and not a.bot_done
        slow = bool(self.started and time.monotonic()-self.started > 10)
        # Kadrų gali būti daug. Valdiklių ir išdėstymo nekeičiame su kiekvienu kadru.
        state = (has_view,visible,active,external,manual,slow,error,ctl.can_takeover,ctl.headless,
                 ctl.takeover,ctl.relaunch,ok,gui.get("theme"),a.focus_mode,self.config_open)
        if frame_only and self.controls_state==state:
            return
        self.controls_state = state
        options = not a.focus_mode and (not visible or self.config_open)
        self.view.setVisible(has_view)
        self.blank.setVisible(not has_view)
        self.panel.setVisible(options)
        self.settings.setVisible(visible and not a.focus_mode)
        check(self.settings, options)
        self.options["actions_only"].setEnabled(gui.get("mini",True))
        self.visibility.setText(a.browser_btn.text().strip())
        a.set_symbol(self.visibility,"eye_off" if enabled else "eye")
        self.visibility.setVisible(visible and not ctl.takeover)
        self.visibility.setEnabled(not a.bot_done)
        self.give_back.setVisible(a.focus_mode)
        self.give_back.setText(a.take.text().strip())
        a.set_symbol(self.give_back,a.take.property("symbol"))
        self.zoom.setVisible(has_view or a.focus_mode)
        self.zoom.setText("Uždaryti visą ekraną" if a.focus_mode else "Visas ekranas")
        native = not ctl.headless and ctl.can_takeover
        self.external.setVisible(not a.bot_done and not external and not (native and not ctl.has_credentials))
        self.external.setText("Tik programoje" if native else "Atskirame lange")
        a.set_symbol(self.external,"browser" if native else "external")
        self.external.setToolTip("Žaidimas bus atvertas iš naujo. Neišsaugoti pakeitimai gali dingti." if manual
                                 else "Paleisti naršyklę iš naujo pasirinktu režimu")
        self.external.setEnabled(ctl.can_takeover and not (ctl.takeover=="request" or a.bot_done or ctl.relaunch))
        self.start.setVisible(not visible and not a.bot_done)
        self.legend.setVisible(has_view and not manual and not a.focus_mode)
        if has_view:
            self.legend.setText("Tik peržiūra  ·  Norėdama žaisti, perimk kontrolę")
        else:
            if a.bot_done:
                title,desc = "Naršyklė uždaryta","Norėdama vėl prisijungti, spausk „Paleisti iš naujo“."
            elif not enabled:
                title,desc = "Naršyklė paslėpta","Robotas gali dirbti ir be peržiūros."
            elif external:
                title,desc = "Žaidi atskirame lange","Baigusi grąžink kontrolę robotui."
            elif ap.offline["since"]:
                title,desc = "Nėra ryšio","Peržiūra atsiras, kai grįš ryšys."
            elif not ctl.can_takeover:
                title,desc = "Jungiamasi prie žaidimo","Prisijungimo langas peržiūroje nerodomas."
            elif error or slow:
                title,desc = "Peržiūra nepasiekiama",error or "Gali atverti žaidimą atskirame lange."
            else:
                title,desc = "Atveriamas žaidimas","Laukiama naršyklės vaizdo…"
            state = (title,desc,gui.get("theme"))
            if state != self.last_state:
                self.heading.setText(title)
                self.info.setText(desc)
                self.badge.setPixmap(icon("eye_off" if not enabled else "browser", P["primary"]).pixmap(46,46))
                self.last_state = state
