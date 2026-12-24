"""AutoPanelė – bendri Qt valdikliai. Visa grafika piešiama Qt lango buferyje."""
import html
import math
import random
import sys
import time
from functools import lru_cache
from PySide6.QtCore import (Qt, QEvent, QObject, QPoint, QPointF, QRect, QRectF, QSize, Signal, QTimer, QVariantAnimation,
                            QEasingCurve)
from PySide6.QtGui import (QColor, QPainter, QPen, QPixmap, QImage, QIcon, QFont, QFontMetrics,
                           QPainterPath, QLinearGradient, QConicalGradient)
from PySide6.QtWidgets import (QWidget, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QPushButton,
                               QLabel, QScrollArea, QSizePolicy, QAbstractButton)
import autopanele_info as info
from autopanele_stilius import THEMES, compact, full, nice_max, draw_icon, mix


def windows_animations():
    """Ar Windows nustatymuose įjungti animacijos efektai (jei ne – ir čia viskas keičiasi iš karto)."""
    try:
        import ctypes
        on = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042,0,ctypes.byref(on),0)
        return bool(on.value)
    except Exception:
        return True


MOTION = {"on": windows_animations()}


def animate(owner, ms, step, start=0.0, end=1.0, curve=QEasingCurve.OutCubic, done=None):
    """Sklandžiai keičia reikšmę; step(v) kviečiama kiekvienam kadrui."""
    a = QVariantAnimation(owner)
    a.setDuration(ms)
    a.setStartValue(float(start))
    a.setEndValue(float(end))
    a.setEasingCurve(curve)
    a.valueChanged.connect(step)
    if done:
        a.finished.connect(done)
    a.start()
    return a


def repeat(owner, ms, step, frame=80):
    """Nesibaigiantis lėtas judesys: step(0..1). Kadrai reti (~12 per sek.), kad robotas neapkrautų kompiuterio."""
    t = QTimer(owner)
    began = time.monotonic()
    t.timeout.connect(lambda: step((time.monotonic()-began)*1000%ms/ms))
    t.start(frame)
    return t


P = {}
EXP = QSizePolicy.Policy.Expanding
IGNORE = QSizePolicy.Policy.Ignored


def pixmap(image):
    data = image.convert("RGBA").tobytes()
    return QPixmap.fromImage(QImage(data, image.width, image.height, QImage.Format_RGBA8888))


@lru_cache(maxsize=512)
def icon(name, color):
    return QIcon(pixmap(draw_icon(name, 48, color)))


def title_bar(root):
    """Windows 11: lango antraštė nudažoma programos spalva (senesnėse versijose – tiesiog tamsi / šviesi)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        def put(what, value):
            v = ctypes.c_int(value)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(int(root.winId())),what,ctypes.byref(v),4)
        c = QColor(P["side_top"])
        put(20,int(c.lightness()<128))
        put(35,c.red()|c.green()<<8|c.blue()<<16)
    except Exception:
        pass


def theme(root, name):
    P.update(THEMES[name])
    css = """
    QWidget { color:@text; font: 13px "Segoe UI Variable Text","Segoe UI"; }
    QWidget#window, QScrollArea, QStackedWidget, QWidget#body { background:@bg; border:0; }
    QDialog { background:@surface; }
    QFrame#side { background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 @side_top,stop:0.45 @sidebar);
                  border-right:1px solid @border; }
    QFrame#card { background:@surface; border:1px solid @border; border-radius:14px; }
    QFrame#tile { background:transparent; border:none; border-radius:9px; }
    QFrame#tile:hover { background:@tile_hover; }
    QFrame#cell { background:transparent; border:none; border-left:1px solid @border; }
    QFrame#first { background:transparent; border:none; }
    QLabel { background:transparent; color:@text; border:none; }
    QLabel#sub { color:@muted; font-size:12px; }
    QLabel#title { font:700 24px "Segoe UI Variable Display","Segoe UI"; }
    QLabel#headline { font:700 21px "Segoe UI Variable Display","Segoe UI"; }
    QLabel#brand { font:700 20px "Segoe UI Variable Display","Segoe UI"; }
    QLabel#bold { font-size:15px; font-weight:600; }
    QLabel#module { font-size:14px; font-weight:600; }
    QLabel#value { font:700 21px "Segoe UI Variable Display","Segoe UI"; }
    QLabel#section { font-size:15px; font-weight:600; padding-top:8px; }
    QLabel#group { color:@muted; font-size:12px; font-weight:600; padding:1px 8px 3px 8px; }
    QLabel#when { font-size:12px; color:@text; }
    QLabel#pill { padding:6px 8px; color:@ok; font-weight:600; }
    QLabel#status { border-top:1px solid @border; color:@muted; padding:7px 22px; font-size:12px; }
    QLabel#toast { background:@surface2; border:1px solid @soft_border; border-radius:17px; padding:8px 18px;
                   font-weight:600; }
    QFrame#hover { background:@surface2; border:1px solid @soft_border; border-radius:12px; }
    QPushButton { border:1px solid @border; border-radius:10px; padding:7px 12px;
                  background:@surface2; font-weight:600; }
    QPushButton#small { padding:4px 10px; font-size:12px; }
    QPushButton#action { padding:4px; background:transparent; border:none; }
    QPushButton#link, QPushButton#tab { background:transparent; border:none; border-radius:0; color:@muted; padding:5px 2px; margin-right:12px; }
    QPushButton#tab { border-bottom:2px solid transparent; }
    QPushButton#link:hover, QPushButton#tab:hover { background:transparent; color:@text; }
    QPushButton#tab:checked { background:transparent; color:@text; border-bottom:2px solid @primary; }
    QPushButton#option { text-align:left; padding:0; border-radius:12px; background:@surface; }
    QPushButton#option:hover { background:@tile_hover; }
    QPushButton#option:checked { background:@nav_active; border-color:@soft_border; }
    QPushButton#nav { background:transparent; color:@muted; text-align:left; padding:10px 13px; border:none; }
    QPushButton:hover, QPushButton#nav:hover, QPushButton#action:hover { background:@secondary_hover; }
    QPushButton:pressed, QPushButton#nav:pressed, QPushButton#action:pressed { background:@nav_active; }
    QPushButton#nav:checked { background:@nav_active; color:@primary; }
    QPushButton:checked, QPushButton#small:checked { background:@nav_active; color:@primary; border-color:@soft_border; }
    QPushButton#primary { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 @primary,stop:1 @primary2);
                          color:@on_primary; border-color:@primary; }
    QPushButton#primary:hover { background:@primary_hover; }
    QPushButton#primary:pressed { background:@primary; }
    QPushButton#link:focus, QPushButton#tab:focus { border:none; border-bottom:2px solid @sky; }
    QPushButton:focus, QPushButton#option:focus, QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border:1px solid @sky; }
    QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTableWidget {
        background:@input_bg; border:1px solid @border; border-radius:8px; padding:6px;
        selection-background-color:@sel; selection-color:@text; }
    QComboBox { padding-right:26px; }
    QComboBox::drop-down { border:0; width:24px; }
    QComboBox::down-arrow { image:none; }
    QPlainTextEdit#log { background:@log_bg; font:13px "Cascadia Mono",Consolas; padding:12px; border-radius:12px; }
    QHeaderView::section, QComboBox QAbstractItemView, QToolTip {
        color:@text; background:@surface2; border:1px solid @border; padding:5px; }
    QHeaderView { background:@surface2; border:none; }
    QHeaderView::section { border:none; font-weight:600; }
    QTableWidget { gridline-color:@border; alternate-background-color:@surface; }
    QScrollBar { background:transparent; border:0; }
    QScrollBar:vertical { width:10px; }
    QScrollBar:horizontal { height:10px; }
    QScrollBar::handle { background:@faint; border-radius:3px; margin:2px; min-height:24px; min-width:24px; }
    QScrollBar::handle:hover { background:@primary; }
    QScrollBar::handle:disabled { background:transparent; }
    QScrollBar::add-line, QScrollBar::sub-line { height:0; width:0; }
    QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }
    """
    import re
    root.setStyleSheet(re.sub(r"@(\w+)", lambda m: P[m[1]], css))
    for button in root.findChildren(QPushButton):
        refresh_icon(button)
    title_bar(root)
    root.update()


def refresh_icon(b):
    key = b.property("symbol")
    if key:
        color = "on_primary" if b.objectName()=="primary" else "primary" if b.isChecked() else "muted"
        b.setIcon(icon(key, P[color]))


def box(parent=None, horizontal=False, gap=9, pad=0):
    layout = (QHBoxLayout if horizontal else QVBoxLayout)(parent)
    layout.setContentsMargins(*((pad,)*4 if isinstance(pad,int) else pad))
    layout.setSpacing(gap)
    return layout


def row(parent, gap=8):
    layout = box(horizontal=True, gap=gap)
    parent.addLayout(layout)
    return layout


def frame(parent, name="card", pad=13, stretch=0, gap=7, kind=QFrame):
    widget = kind()
    widget.setObjectName(name)
    if isinstance(parent, QGridLayout):
        parent.addWidget(widget)
    else:
        parent.addWidget(widget, stretch)
    return box(widget, gap=gap, pad=pad)


def label(layout, text="", role="sub", stretch=0, wrap=False):
    w = QLabel(str(text))
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(role)
    w.setWordWrap(wrap)
    if stretch:
        w.setSizePolicy(IGNORE, QSizePolicy.Preferred)
    layout.addWidget(w, stretch)
    return w


def button(layout, text, callback, role="", symbol="", check=False):
    b = QPushButton(text)
    b.setObjectName(role)
    b.setCheckable(check)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False: callback())
    if symbol:
        b.setProperty("symbol", symbol)
        b.setIconSize(QSize(17,17))
        refresh_icon(b)
    layout.addWidget(b)
    return b


def check(widget, enabled):
    if widget.isChecked() != enabled:
        widget.setChecked(enabled)
        refresh_icon(widget)


def pick(layout, name, callback, symbol, tone, height=104):
    """Kortelė-mygtukas: paspaudus parodo savo grafiką. Grąžina (mygtukas, jos turinys)."""
    b = QPushButton()
    b.setObjectName("option")
    b.setCheckable(True)
    b.setCursor(Qt.PointingHandCursor)
    b.setAccessibleName(name)
    b.setSizePolicy(IGNORE,QSizePolicy.Fixed)
    b.setFixedHeight(height)
    b.clicked.connect(lambda checked=False: callback())
    body = box(b,gap=3,pad=(13,10,12,10))
    head = row(body,7)
    Symbol(head,symbol,tone,22)
    label(head,name).setSizePolicy(IGNORE,QSizePolicy.Preferred)
    layout.addWidget(b,1)
    return b,body


class Option(QPushButton):
    """Pasirinkimas su paaiškinimu: visa kortelė – vienas mygtukas."""
    def __init__(self, layout, title, text, callback, symbol):
        super().__init__()
        self.setObjectName("option")
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(text)
        self.setSizePolicy(IGNORE,QSizePolicy.Preferred)
        self.clicked.connect(lambda checked=False: callback())
        self.symbol = symbol
        body = box(self,gap=3,pad=(42,10,12,11))
        self.words = [label(body,title,"bold"),label(body,text,wrap=True)]
        body.addStretch()
        for w in self.words:
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
            w.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        layout.addWidget(self,1)

    def sizeHint(self):
        return QSize(200,self.minimumHeight())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for w in self.words:
            w.ensurePolished()
        tall = self.words[1].heightForWidth(max(60,self.width()-56))
        self.words[1].setFixedHeight(tall)
        self.setMinimumHeight(self.words[0].sizeHint().height()+tall+26)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        icon(self.symbol,P["primary" if self.isChecked() else "muted"]).paint(p,14,12,18,18)
        p.end()


class Elided(QLabel):
    """Vienos eilutės tekstas: jei netelpa, rodomas trumpesnis variantas (jei duotas), paskutinis – su daugtaškiu;
    visas matomas užvedus pelę (quiet – kai apie viską papasakoja bendra kortelė)."""
    quiet = False
    shorter = ()

    def __init__(self, layout):
        super().__init__()
        self.setObjectName("sub")
        self.setSizePolicy(IGNORE, QSizePolicy.Preferred)
        layout.addWidget(self, 1)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(QColor(P["muted"]))
        p.drawText(self.rect(), Qt.AlignLeft | Qt.AlignVCenter, self.shown())
        p.end()

    def shown(self):
        """Ką tikrai matyti dabartiniame plotyje."""
        fm = self.fontMetrics()
        for text in (self.text(), *self.shorter):
            if fm.horizontalAdvance(text) <= self.width():
                return text
        return fm.elidedText(text, Qt.ElideRight, self.width())

    def setText(self, text, *shorter):
        if shorter != self.shorter:
            self.shorter = shorter
            self.update()
        super().setText(text)
        self.setToolTip("" if self.quiet else text)


class Symbol(QWidget):
    """Piktograma švelniai nuspalvintame apskritime; spalva visada pagal dabartinę temą."""
    def __init__(self, layout, name, tone, size=28):
        super().__init__()
        self.name, self.tone = name, tone
        self.setFixedSize(size,size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout.addWidget(self)

    def set_tone(self, tone):
        if tone != self.tone:
            self.tone = tone
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = self.width()
        shade = QColor(P[self.tone])
        shade.setAlpha(34)
        p.setPen(Qt.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(QRectF(0,0,s,s),s*.32,s*.32)
        inner = round(s*.6)
        icon(self.name,P[self.tone]).paint(p,(s-inner)//2,(s-inner)//2,inner,inner)
        p.end()


class Tile(QFrame):
    """Modulio eilutė. Kol modulis dirba – jos kraštas švelniai pulsuoja."""
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_StyledBackground)
        self.setAttribute(Qt.WA_Hover)
        self.glow, self.pulse = 0.0, None

    def set_running(self, on):
        if on == (self.pulse is not None or self.glow > 0):
            return
        if self.pulse:
            self.pulse.stop()
            self.pulse.deleteLater()
            self.pulse = None
        self.glow = 1.0 if on else 0.0
        if on and MOTION["on"]:
            self.pulse = repeat(self,2400,self.breathe)
        self.update()

    def breathe(self, v):
        self.glow = .55+.45*math.cos(2*math.pi*v)
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.glow <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(P["primary"])
        for width,alpha in ((5,45),(1.6,230)):
            color.setAlpha(int(alpha*self.glow))
            p.setPen(QPen(color,width))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),8.5,8.5)
        p.end()


class Switch(QAbstractButton):
    def __init__(self, layout, title, action):
        super().__init__()
        self.at, self.slide = 0.0, None
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setFixedSize(36,20)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.toggled.connect(self.move_knob)
        self.clicked.connect(action)
        layout.addWidget(self)

    def move_knob(self, on):
        if self.slide:
            self.slide.stop()
            self.slide.deleteLater()
            self.slide = None
        if MOTION["on"] and self.isVisible():
            self.slide = animate(self,190,self.place,self.at,float(on))
        else:
            self.place(float(on))

    def place(self, v):
        self.at = v
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        # įjungta – spalvotas mygtukas ant blankaus takelio: 18 ryškių jungiklių užgožtų visą puslapį
        rim = P["sky"] if self.hasFocus() else mix(P["switch_off"],P["primary"],self.at*.45)
        p.setPen(QPen(QColor(rim),1.4))
        p.setBrush(QColor(mix(P["input_bg"],P["nav_active"],self.at)))
        p.drawRoundedRect(QRectF(1,1,34,18),9,9)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(mix(P["muted"],P["primary"],self.at)))
        p.drawEllipse(QPointF(10+16*self.at,10),5.5+self.at,5.5+self.at)
        p.end()


class Portrait(QWidget):
    """Roboto portretas su spalvotu žiedu. Kol robotas ką nors daro – žiedas lėtai sukasi."""
    def __init__(self, layout, picture):
        super().__init__()
        self.picture, self.angle, self.spin = picture, 60.0, None
        self.setFixedSize(98,98)
        layout.addWidget(self,0,Qt.AlignHCenter)

    def set_working(self, on):
        if (on and MOTION["on"]) == (self.spin is not None):
            return
        if self.spin:
            self.spin.stop()
            self.spin.deleteLater()
            self.spin = None
        else:
            self.spin = repeat(self,9000,self.turn)

    def turn(self, v):
        self.angle = 60-360*v
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        ring = QConicalGradient(QPointF(49,49),self.angle%360)
        for at,tone in ((0,"primary"),(.35,"gold"),(.7,"violet"),(1,"primary")):
            ring.setColorAt(at,QColor(P[tone]))
        p.setPen(QPen(ring,2.6))
        p.drawEllipse(QPointF(49,49),46.5,46.5)
        p.drawPixmap(QRectF(7,7,84,84),self.picture,QRectF(self.picture.rect()))
        p.end()


class Toast(QLabel):
    """Trumpas pranešimas, išnyrantis lango apačioje."""
    def __init__(self, root):
        super().__init__(root)
        self.setObjectName("toast")
        self.setTextFormat(Qt.PlainText)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAlignment(Qt.AlignCenter)
        self.move_anim = None
        self.hide()

    def say(self, text, tone="ok"):
        root = self.parentWidget()
        room = root.width()-216-60
        self.setText(text)
        self.setToolTip(text)
        self.setStyleSheet("color:"+P[tone])
        self.setWordWrap(False)
        self.adjustSize()
        if self.width() > room:
            self.setText(self.fontMetrics().elidedText(text,Qt.ElideRight,room-40))
            self.adjustSize()
        x = 216+(root.width()-216-self.width())//2
        y = root.height()-52-self.height()
        self.raise_()
        self.show()
        self.glide(x,root.height() if MOTION["on"] else y,y)

    def leave(self):
        if self.isVisible():
            self.glide(self.x(),self.y(),self.parentWidget().height(),self.hide)

    def glide(self, x, start, end, done=None):
        if self.move_anim:
            self.move_anim.stop()
            self.move_anim.deleteLater()
            self.move_anim = None
        if MOTION["on"]:
            curve = QEasingCurve.InCubic if done else QEasingCurve.OutBack
            self.move_anim = animate(self,260,lambda v:self.move(x,int(v)),start,end,curve,done=done)
        else:
            self.move(x,int(end))
            if done:
                done()


class Celebration(QWidget):
    """Konfeti pasiekus naują lygį. Netrukdo spausti ir pati pradingsta."""
    def __init__(self, root):
        super().__init__(root)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(root.rect())
        self.t = 0.0
        tones = ("primary","gold","violet","sky","ok")
        self.bits = [(random.random(),random.uniform(-.5,-.02),random.uniform(.9,1.9),random.uniform(-.06,.06),
                      random.uniform(5,11),random.uniform(-500,500),random.choice(tones),random.random()<.3)
                     for _ in range(110)]
        self.raise_()
        self.show()
        animate(self,3200,self.step,curve=QEasingCurve.Linear,done=self.deleteLater)

    def step(self, v):
        self.t = v
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        p.setPen(Qt.NoPen)
        w,h,t = self.width(),self.height(),self.t
        p.setOpacity(min(1,(1-t)*4))
        for x,y,speed,drift,size,spin,tone,star in self.bits:
            p.save()
            p.translate((x+drift*math.sin(t*9+x*20))*w,(y+speed*t)*h)
            p.rotate(spin*t)
            if star:
                icon("sparkle",P[tone]).paint(p,-8,-8,16,16)
            else:
                p.setBrush(QColor(P[tone]))
                p.drawRoundedRect(QRectF(-size/2,-size/4,size,size/2),1.5,1.5)
            p.restore()
        p.end()


class Scroll(QScrollArea):
    resized = Signal(int)

    def __init__(self, parent):
        super().__init__()
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        body = QWidget()
        body.setObjectName("body")
        self.content = box(body, pad=(0,0,9,12), gap=10)
        self.content.setAlignment(Qt.AlignTop)
        self.setWidget(body)
        bar = self.verticalScrollBar()
        bar.setEnabled(False)
        bar.rangeChanged.connect(lambda low,high: bar.setEnabled(high>low))
        parent.addWidget(self,1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit(self.viewport().width())

    def jump(self, widget):
        self.verticalScrollBar().setValue(widget.mapTo(self.widget(), widget.rect().topLeft()).y()-4)


class HoverCard(QFrame):
    """Paaiškinimas šalia to, ant ko užvesta pelė."""
    WIDTH = 290

    def __init__(self, root):
        super().__init__(root)
        self.setObjectName("hover")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedWidth(self.WIDTH)
        self.body = QLabel(self)
        self.body.setTextFormat(Qt.RichText)
        self.body.setWordWrap(True)
        self.frac = None
        self.hide()

    def tell(self, facts, spot):
        """spot – sritis lango koordinatėmis; kortelė dedama po ja, o jei netelpa – virš jos ar šalia."""
        e = lambda v:html.escape(str(v))
        tone = P[facts.get("tone") or "primary"]
        text = f'<div style="font-size:15px;font-weight:700;color:{P["text"]}">{e(facts["title"])}</div>'
        if facts.get("sub"):
            text += f'<div style="color:{P["muted"]}">{e(facts["sub"])}</div>'
        if facts.get("rows"):
            text += '<table width="100%" cellspacing="0" cellpadding="1" style="margin-top:6px">'+"".join(
                f'<tr><td style="color:{P["muted"]}">{e(a)}&nbsp;&nbsp;</td><td align="right" style="font-weight:600">{e(b)}</td></tr>'
                for a,b in facts["rows"])+"</table>"
        if facts.get("quote"):
            text += f'<div style="margin-top:6px;color:{tone}">{e(facts["quote"])}</div>'
        if facts.get("foot"):
            text += f'<div style="margin-top:6px;font-size:11px;color:{P["muted"]}">{e(facts["foot"])}</div>'
        self.frac,self.tone = facts.get("frac"),tone
        self.body.ensurePolished()      # pirmą kartą šriftas dar nepritaikytas – aukštis būtų per mažas
        self.body.setText(text)
        inner = self.WIDTH-28
        tall = self.body.heightForWidth(inner)
        self.body.setGeometry(14,10,inner,tall)
        self.setFixedHeight(tall+20+(14 if self.frac is not None else 0))
        root,h = self.parentWidget(),self.height()
        x = min(max(8,spot.center().x()-self.WIDTH//2),root.width()-self.WIDTH-8)
        y = spot.bottom()+8
        if y+h>root.height()-8:
            y = spot.top()-h-8
        if y<8:       # aukštas elementas – kortelė šone
            y = max(8,min(spot.top(),root.height()-h-8))
            x = spot.right()+8 if spot.right()+self.WIDTH+16<root.width() else max(8,spot.left()-self.WIDTH-8)
        self.move(x,max(8,min(y,root.height()-h-8)))
        self.raise_()
        self.show()
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.frac is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        w,y = self.width()-28,self.height()-18
        p.setBrush(QColor(P["track"]))
        p.drawRoundedRect(QRectF(14,y,w,6),3,3)
        p.setBrush(QColor(self.tone))
        p.drawRoundedRect(QRectF(14,y,max(6,w*min(1,self.frac)),6),3,3)
        p.end()


class Hover(QObject):
    """Vienas paaiškinimų vedlys visai programai: explain() – visam valdikliui, peek() – daliai piešinio."""
    def __init__(self):
        super().__init__()
        self.card = self.base = self.opening = self.closing = None

    def ready(self, widget):
        """Kortelė gyvena tame pačiame lange, kaip ir valdiklis."""
        if self.opening is None:
            self.opening,self.closing = QTimer(self),QTimer(self)
            self.opening.setSingleShot(True)
            self.closing.setSingleShot(True)
            self.opening.timeout.connect(self.open_base)
            self.closing.timeout.connect(self.hide)
        root = widget.window()
        try:
            if self.card is None or self.card.parentWidget() is not root:
                self.card = HoverCard(root)
        except RuntimeError:      # ankstesnis langas jau uždarytas
            self.card = HoverCard(root)
        return self.card

    def showing(self):
        try:
            return self.card is not None and self.card.isVisible()
        except RuntimeError:
            return False

    def eventFilter(self, w, e):
        kind = e.type()
        if kind==QEvent.Enter or kind==QEvent.FocusIn and e.reason() in (Qt.TabFocusReason,Qt.BacktabFocusReason):
            self.ready(w)
            self.base = w
            self.closing.stop()
            if self.showing():
                self.open_base()
            else:
                self.opening.start(w.property("hover_delay") or 0)
        elif kind in (QEvent.Leave,QEvent.Hide,QEvent.FocusOut) and self.base is w:
            self.base = None
            self.opening.stop()
            self.hide() if kind==QEvent.Hide else self.closing.start(90)
        elif kind==QEvent.ToolTip:
            return True           # vietoj paprasto patarimo – kortelė
        return False

    def open_base(self):
        w = self.base
        try:
            if w is None or not w.isVisible():
                return
            self.put(w,w.rect(),w.hover_facts())
        except RuntimeError:
            self.base = None

    def put(self, w, rect, facts):
        if not facts:
            self.hide()
            return
        root = w.window()
        spot = QRect(w.mapTo(root,rect.topLeft()),rect.size())
        self.ready(w).tell(facts,spot)

    def peek(self, w, rect, facts):
        self.ready(w)
        self.opening.stop()
        self.closing.stop()
        self.put(w,rect,facts)

    def unpeek(self):
        """Nuo piešinio dalies grįžta prie viso valdiklio paaiškinimo arba pasislepia."""
        if self.base is not None and self.base.underMouse():
            self.open_base()
        elif self.closing:
            self.closing.start(90)

    def hide(self):
        if self.showing():
            self.card.hide()


HOVER = Hover()


def explain(widget, facts, delay=280):
    """facts – funkcija, grąžinanti autopanele_info kortelę; kviečiama tik tada, kai jos prireikia."""
    widget.hover_facts = facts
    widget.setProperty("hover_delay",delay)
    widget.installEventFilter(HOVER)
    return widget


def explain_text(widget, title, text):
    return explain(widget,lambda:{"title":title,"sub":text},500)


class Graph(QWidget):
    def __init__(self, layout, color, height=32, trend=False, name=""):
        super().__init__()
        self.name = name
        if height==9:       # energijos juosta: apie ją papasakoja visa kortelė
            self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.color, self.trend = color, trend
        self.data, self.hover = [], None
        self.shown, self.fill = 0.0, None
        self.setFixedHeight(height)
        self.setSizePolicy(IGNORE, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus if trend else Qt.NoFocus)
        layout.addWidget(self)

    def series(self, data):
        if self.data != data:
            self.data, self.hover = data, None
            if self.height()==9:
                self.refill(min(1.0,float(data[0][1] or 0)) if data else 0.0)
            self.update()

    def refill(self, end):
        if self.fill:
            self.fill.stop()
            self.fill.deleteLater()
            self.fill = None
        if MOTION["on"] and self.isVisible():
            self.fill = animate(self,650,self.show_level,self.shown,end)
        else:
            self.shown = end

    def show_level(self, v):
        self.shown = v
        self.update()

    def mouseMoveEvent(self, e):
        if self.data:
            n = len(self.data)
            if self.trend:
                i = round((e.position().x()-65)/max(1,self.width()-90)*(n-1))
            else:
                i = int(e.position().x()/max(1,self.width())*n)
            self.select(max(0,min(n-1,i)))

    def select(self, i):
        if i==self.hover and HOVER.showing():
            return
        self.hover = i
        n = len(self.data)
        x = 65+(self.width()-90)*i/max(1,n-1) if self.trend else (i+.5)*self.width()/n
        HOVER.peek(self,QRect(QPoint(int(x)-8,0),QSize(16,self.height())),info.point(self.name,self.data,i))
        self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right) and self.data:
            self.select(max(0,min(len(self.data)-1,(self.hover or 0)+(1 if e.key()==Qt.Key_Right else -1))))
        else:
            super().keyPressEvent(e)

    def leaveEvent(self, e):
        self.hover = None
        HOVER.unpeek()
        self.update()

    def paintEvent(self, event):
        if not self.data or self.width()<5:
            return
        painter = QPainter(self)
        try:
            self.draw(painter)
        finally:
            painter.end()

    def draw(self, p):
        p.setRenderHint(QPainter.Antialiasing)
        w,h = self.width(),self.height()
        shade = P["gold_fill" if self.color=="gold" else self.color]
        color = QColor(shade)
        values = [float(v or 0) for _,v,_ in self.data]
        peak = max(values)
        if h==9:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["track"]))
            p.drawRoundedRect(QRectF(0,1,w,7),3,3)
            if self.shown>0:
                shine = QLinearGradient(0,0,w,0)
                shine.setColorAt(0,color)
                shine.setColorAt(1,QColor(mix(P[self.color],P["gold"],.6)))
                p.setBrush(shine)
                p.drawRoundedRect(QRectF(0,1,max(7,w*self.shown),7),3.5,3.5)
            return
        if not self.trend:
            gap = w/len(values)
            p.setPen(Qt.NoPen)
            soft = QColor(mix(shade,P["surface"],.58 if h<50 else .3))
            for i,v in enumerate(values):   # šiandiena – ryški, ankstesnės dienos – blankesnės
                p.setBrush(QColor(P["track"]) if not v else color if i in (self.hover,len(values)-1) else soft)
                size = max(2,(h-1)*v/max(peak,1))
                p.drawRoundedRect(QRectF(i*gap+1,h-size,max(1,gap-2),size),2,2)
            return
        top = nice_max(peak)
        w,h = max(1,w-90),h-36
        for frac in [0,.5,1]:
            y = int(10+h*(1-frac))
            p.setPen(QColor(P["grid"]))
            p.drawLine(65,y,65+w,y)
            p.setPen(QColor(P["muted"]))
            p.drawText(0,y-10,59,20,Qt.AlignRight|Qt.AlignVCenter,compact(top*frac))
        dx = w/max(1,len(values)-1)
        for j in range(7):
            i = round((len(values)-1)*j/6)
            p.drawText(int(65+dx*i)-22,h+13,44,21,Qt.AlignCenter,self.data[i][0][5:])
        grad = QLinearGradient(0,10,0,h+10)
        shade = QColor(color)
        shade.setAlpha(100)
        grad.setColorAt(0,shade)
        shade.setAlpha(0)
        grad.setColorAt(1,shade)
        last = None
        for i,v in enumerate(values):
            xy = QPointF(65+dx*i,10+h*(1-v/top))
            if self.data[i][1] is None:
                last = None
                continue
            if last is not None:
                path = QPainterPath(last)
                path.lineTo(xy)
                path.lineTo(xy.x(),h+10)
                path.lineTo(last.x(),h+10)
                p.fillPath(path,grad)
                p.setPen(QPen(color,2))
                p.drawLine(last,xy)
            radius = 5 if i==self.hover else 3 if len(values)<=30 else 1.5
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(xy,radius,radius)
            last = xy

