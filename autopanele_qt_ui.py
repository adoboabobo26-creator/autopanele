"""AutoPanelė – bendri Qt valdikliai. Visa grafika piešiama Qt lango buferyje."""
from functools import lru_cache
from PySide6.QtCore import Qt, QPointF, QRectF, QSize, Signal
from PySide6.QtGui import (QColor, QPainter, QPen, QPixmap, QImage, QIcon,
                           QPainterPath, QLinearGradient)
from PySide6.QtWidgets import (QWidget, QFrame, QGridLayout, QHBoxLayout, QVBoxLayout, QPushButton,
                               QLabel, QScrollArea, QSizePolicy, QAbstractButton, QToolTip)
from autopanele_stilius import THEMES, compact, full, nice_max, draw_icon

P = {}
EXP = QSizePolicy.Policy.Expanding
IGNORE = QSizePolicy.Policy.Ignored


def pixmap(image):
    data = image.convert("RGBA").tobytes()
    return QPixmap.fromImage(QImage(data, image.width, image.height, QImage.Format_RGBA8888))


@lru_cache(maxsize=128)
def icon(name, color):
    return QIcon(pixmap(draw_icon(name, 40, color)))


def theme(root, name):
    P.update(THEMES[name])
    css = """
    QWidget { color:@text; font: 13px "Segoe UI"; }
    QWidget#window, QScrollArea, QStackedWidget, QWidget#body { background:@bg; border:0; }
    QFrame#side { background:@sidebar; border-right:1px solid @border; }
    QFrame#stripe { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 @primary,stop:1 @gold); }
    QFrame#card, QFrame#chosen { background:@surface; border:1px solid @border; border-radius:14px; }
    QFrame#chosen { border-color:@gold; }
    QLabel { background:transparent; color:@text; border:none; }
    QLabel#sub { color:@muted; font-size:12px; }
    QLabel#title { font-size:23px; font-weight:700; }
    QLabel#brand { font-size:20px; font-weight:700; }
    QLabel#bold { font-size:15px; font-weight:600; }
    QLabel#value { font-size:21px; font-weight:700; }
    QLabel#section { color:@gold; font-size:11px; font-weight:600; padding-top:5px; }
    QLabel#pill { background:@surface2; border-radius:15px; padding:7px 12px; color:@ok; font-weight:600; }
    QLabel#status { border-top:1px solid @border; color:@muted; padding:7px 22px; font-size:12px; }
    QPushButton { border:1px solid @border; border-radius:10px; padding:7px 12px;
                  background:@surface2; font-weight:600; }
    QPushButton#small { padding:4px 10px; font-size:12px; }
    QPushButton#action { padding:4px; background:transparent; border:none; }
    QPushButton#nav { background:transparent; color:@muted; text-align:left; padding:11px 13px; border:none; }
    QPushButton:hover, QPushButton#nav:hover, QPushButton#action:hover { background:@secondary_hover; }
    QPushButton#nav:checked { background:@nav_active; color:@primary; }
    QPushButton:checked, QPushButton#primary, QPushButton#small:checked { background:@primary; color:@on_primary; border-color:@primary; }
    QPushButton#primary:hover { background:@primary_hover; }
    QPushButton:focus, QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border:1px solid @sky; }
    QLineEdit, QSpinBox, QComboBox, QPlainTextEdit, QTableWidget {
        background:@input_bg; border:1px solid @border; border-radius:7px; padding:6px; selection-background-color:@sel; }
    QPlainTextEdit#log { background:@log_bg; font:13px Consolas; padding:12px; }
    QPlainTextEdit#feed { background:transparent; color:@muted; border:none; font-size:12px; padding:0; }
    QHeaderView::section, QComboBox QAbstractItemView, QToolTip {
        color:@text; background:@surface2; border:1px solid @border; padding:5px; }
    QTableWidget { gridline-color:@border; alternate-background-color:@surface; }
    QScrollBar { background:transparent; border:0; }
    QScrollBar:vertical { width:10px; }
    QScrollBar:horizontal { height:10px; }
    QScrollBar::handle { background:@faint; border-radius:3px; margin:2px; min-height:24px; min-width:24px; }
    QScrollBar::add-line, QScrollBar::sub-line { height:0; width:0; }
    QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }
    """
    import re
    root.setStyleSheet(re.sub(r"@(\w+)", lambda m: P[m[1]], css))
    for button in root.findChildren(QPushButton):
        refresh_icon(button)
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


def frame(parent, name="card", pad=13, stretch=0, gap=7):
    widget = QFrame()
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


class Switch(QAbstractButton):
    def __init__(self, layout, title, action):
        super().__init__()
        self.setAccessibleName(title)
        self.setToolTip(title)
        self.setFixedSize(40,23)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(action)
        layout.addWidget(self)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(P["gold"]),2) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(P["primary" if self.isChecked() else "switch_off"]))
        p.drawRoundedRect(QRectF(1,1,38,21),11,11)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.white)
        p.drawEllipse(QPointF(28 if self.isChecked() else 12,11.5),8,8)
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
        parent.addWidget(self,1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.resized.emit(self.viewport().width())

    def jump(self, widget):
        self.verticalScrollBar().setValue(widget.mapTo(self.widget(), widget.rect().topLeft()).y()-4)


class Graph(QWidget):
    def __init__(self, layout, color, height=32, trend=False):
        super().__init__()
        self.color, self.trend = color, trend
        self.data, self.hover = [], None
        self.setFixedHeight(height)
        self.setSizePolicy(IGNORE, QSizePolicy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus if trend else Qt.NoFocus)
        layout.addWidget(self)

    def series(self, data):
        if self.data != data:
            self.data, self.hover = data, None
            self.update()

    def mouseMoveEvent(self, e):
        if self.data:
            margin = 60 if self.trend else 0
            f = (e.position().x()-margin)/max(1,self.width()-margin)
            self.select(max(0,min(len(self.data)-1,int(f*len(self.data)))))

    def select(self, i):
        self.hover = i
        day, value, note = self.data[i]
        QToolTip.showText(self.mapToGlobal(self.rect().center()), day+"  ·  "+
                          (full(value) if value is not None else "Nėra įrašo")+" "+note, self)
        self.update()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Left, Qt.Key_Right) and self.data:
            self.select(max(0,min(len(self.data)-1,(self.hover or 0)+(1 if e.key()==Qt.Key_Right else -1))))
        else:
            super().keyPressEvent(e)

    def leaveEvent(self, e):
        self.hover = None
        QToolTip.hideText()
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
        color = QColor(P[self.color])
        values = [float(v or 0) for _,v,_ in self.data]
        peak = max(values)
        if h==9:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["track"]))
            p.drawRoundedRect(QRectF(0,1,w,7),3,3)
            p.setBrush(color)
            p.drawRoundedRect(QRectF(0,1,w*min(1,peak),7),3,3)
            return
        if not self.trend:
            gap = w/len(values)
            p.setPen(Qt.NoPen)
            for i,v in enumerate(values):
                p.setBrush(color.lighter(125) if i==self.hover else color if v else QColor(P["track"]))
                size = max(2,(h-1)*v/max(peak,1))
                p.drawRoundedRect(QRectF(i*gap+1,h-size,max(1,gap-2),size),2,2)
            return
        top = nice_max(peak)
        w,h = max(1,w-78),h-36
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

