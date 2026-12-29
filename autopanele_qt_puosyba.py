"""Lango puošyba: herojė su būseną rodančia akimi ir briaunuotos brangenybės prie turto skaičių."""
import math
import random
from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget
from autopanele_logo import EYE_AT, HERO_BOX, heroine
from autopanele_qt_ui import DISPLAY, MOTION, P, box, label, pixmap, repeat
from autopanele_stilius import mix, rgb

SIDE = 215                                                        # šoninės juostos plotis be jos krašto
TALL = round(SIDE*(HERO_BOX[3]-HERO_BOX[1])/(HERO_BOX[2]-HERO_BOX[0]))
GLOW = QRect(0,round(EYE_AT[1]*TALL)-38,SIDE,76)                  # tik šią juostelę perpiešia pulsuojanti akis
# Būsena -> akies spalva ir šviesumas. Raudona – robotas dirba, užgesusi – kažkas negerai.
EYES = {"ok": (None,1.0,"#ff2f2f"), "gold": ((255,176,64),.8,"#ffb040"), "sky": ((70,170,255),1.0,"#46aaff"),
        "warn": ((150,60,60),.12,None)}


def eyelid(p, closed):
    """Judantis viršutinis vokas pagal logo.png kontūrus. Vyzdys lieka vietoje."""
    p.save()
    p.scale(SIDE/(HERO_BOX[2]-HERO_BOX[0]), TALL/(HERO_BOX[3]-HERO_BOX[1]))
    p.translate(-HERO_BOX[0],-HERO_BOX[1])
    p.setOpacity(min(1.0,closed*5))
    line = QPainterPath(QPointF(1152,846))
    line.cubicTo(1195,765+92*closed,1304,724+134*closed,1352,787)
    lid = QPainterPath(line)
    lid.lineTo(1287,714)
    lid.cubicTo(1244,731,1164,765,1152,846)
    skin = QLinearGradient(1155,844,1333,765)
    for stop,color in ((0,"#eda187"),(.45,"#f7b99b"),(.82,"#c57971"),(1,"#65273a")):
        skin.setColorAt(stop,QColor(color))
    p.fillPath(lid,skin)
    lashes = QColor("#290d22")
    edge = QPainterPath(line)
    edge.cubicTo(1304,698+134*closed,1195,751+92*closed,1150,848)
    p.fillPath(edge,lashes)
    for t in (.56,.64,.72,.80,.88):
        x,y = line.pointAtPercent(t).toTuple()
        tip = QPainterPath(QPointF(x-5,y))
        tip.quadTo(x+8,y+28*closed-17,x+8+15*closed,y+51*closed-29)
        tip.quadTo(x+12,y+26*closed-14,x+7,y)
        p.fillPath(tip,lashes)
    p.restore()


def glint(p, x, y, size):
    """Trumpas šviesos blyksnis ant metalo ir akies atspindžio."""
    if size<=0:
        return
    p.save()
    p.translate(x,y)
    p.scale(size,size)
    halo = QRadialGradient(0,0,1.6)
    halo.setColorAt(0,QColor(255,215,132,195))
    halo.setColorAt(1,QColor(255,191,96,0))
    p.setBrush(halo)
    p.drawEllipse(QPointF(0,0),1.6,1.6)
    star = QPainterPath(QPointF(0,-1))
    for dx,dy in ((.8,0),(0,1),(-.8,0),(0,-1)):
        star.quadTo(0,0,dx,dy)
    p.fillPath(star,QColor("#fffbe9"))
    p.restore()


class Heroine(QWidget):
    """Herojė šoninės juostos viršuje. Jos robotiška akis – būsenos lemputė; kol robotas ką nors daro, ji pulsuoja."""
    def __init__(self, layout, name):
        super().__init__()
        self.setFixedSize(SIDE,TALL+27)
        layout.addWidget(self)
        self.mood, self.level, self.pulse, self.pictures = "ok", .35, None, {}
        words = box(self,gap=0,pad=(0,0,0,4))
        words.addStretch()
        label(words,name,"brand").setAlignment(Qt.AlignCenter)
        self.pill = label(words,"","pill")
        self.pill.setAlignment(Qt.AlignCenter)
        self.next_blink = QTimer(self)
        self.next_blink.setSingleShot(True)
        self.blink = QVariantAnimation(self)
        self.blink.setDuration(235)
        self.blink.setKeyValues([(0.,0.),(.30,1.),(.40,1.),(.8,.12),(1.,0.)])
        self.next_blink.timeout.connect(self.blink.start)
        self.sparkle = QVariantAnimation(self)
        self.sparkle.setDuration(980)
        self.sparkle.setKeyValues([(0.,0.),(1.,1.)])
        for motion in (self.blink,self.sparkle):
            motion.valueChanged.connect(lambda _: self.update(QRect(44,61,115,64)))
            motion.finished.connect(self.schedule_blink)

    def can_move(self):
        return MOTION["on"] and self.mood=="ok" and self.isVisible() and not self.window().isMinimized()

    def schedule_blink(self):
        if not self.can_move():
            self.next_blink.stop()
            for motion in (self.blink,self.sparkle):
                motion.stop()
                motion.setCurrentTime(0)
        elif not self.next_blink.isActive() and all(a.state()==a.State.Stopped for a in (self.blink,self.sparkle)):
            self.next_blink.start(random.randint(6500,13500))

    def celebrate(self):
        if self.can_move():
            self.next_blink.stop()
            self.sparkle.start()

    def hideEvent(self, event):
        self.show_state(self.mood,False)
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self.schedule_blink()

    def show_state(self, mood, working):
        """mood – būsenos spalvos pavadinimas (ok, gold, sky, warn); working – ar robotas dabar ką nors daro."""
        mood = mood if mood in EYES else "ok"
        if mood!=self.mood:
            self.mood = mood
            self.update()
        self.schedule_blink()
        moving = working and self.can_move()
        if moving==(self.pulse is not None):
            return
        if self.pulse:
            self.pulse.stop()
            self.pulse.deleteLater()
            self.pulse = None
            self.level = .35
            self.update(GLOW)
        else:
            self.pulse = repeat(self,2600,self.beat)

    def beat(self, v):
        self.level = .62-.38*math.cos(2*math.pi*v)
        self.update(GLOW)

    def picture(self):
        """Viskas, kas nejuda: prožektorius ir herojė. Piešiama tik ta būsena, kurios prireikia, ir įsimenama."""
        scale = max(1.0,self.devicePixelRatioF())
        key = self.mood,scale,P["violet"]
        if key not in self.pictures:
            color,light,_ = EYES[self.mood]
            person = pixmap(heroine(round(SIDE*scale),color,light))
            still = QPixmap(round(SIDE*scale),round(TALL*scale))
            still.setDevicePixelRatio(scale)
            still.fill(Qt.transparent)
            p = QPainter(still)
            p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
            halo = QRadialGradient(QPointF(SIDE*.6,TALL*.4),TALL*.6)       # prožektorius už nugaros
            for at,alpha in ((0,120),(.55,54),(1,0)):
                shade = QColor(P["violet"])
                shade.setAlpha(alpha)
                halo.setColorAt(at,shade)
            p.fillRect(QRectF(0,0,SIDE,TALL),halo)
            p.drawPixmap(QRectF(0,0,SIDE,TALL),person,QRectF(person.rect()))
            p.end()
            self.pictures[key] = still
        return self.pictures[key]

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.drawPixmap(0,0,self.picture())
        if self.blink.currentValue():
            eyelid(p,self.blink.currentValue())
        tone = EYES[self.mood][2]
        if tone:
            eye,level = QPointF(EYE_AT[0]*SIDE,EYE_AT[1]*TALL),self.level
            p.setCompositionMode(QPainter.CompositionMode_Screen)
            reach = 20+16*level
            glow = QRadialGradient(eye,reach)
            for at,alpha in ((0,210*level),(.35,110*level),(1,0)):
                shade = QColor(tone)
                shade.setAlpha(int(alpha))
                glow.setColorAt(at,shade)
            p.setBrush(glow)
            p.drawEllipse(eye,reach,reach)
            wide = 34+58*level                                    # spindulys išilgai akies
            ray = QLinearGradient(eye.x()-wide,0,eye.x()+wide,0)
            for at,alpha in ((0,0),(.5,235*level),(1,0)):
                shade = QColor(mix(tone,"#ffffff",.25))
                shade.setAlpha(int(alpha))
                ray.setColorAt(at,shade)
            p.setBrush(ray)
            p.drawRoundedRect(QRectF(eye.x()-wide,eye.y()-.9,2*wide,1.8),.9,.9)
        t = self.sparkle.currentValue()
        if 0<t<1:
            glint(p,66,79,10*math.sin(math.pi*min(1,t/.65)))
            glint(p,138,108,8*math.sin(math.pi*max(0,(t-.3)/.7)))
        p.end()


# Briaunos: (taškai 24 × 24 lauke, atspalvis). Atspalvis: < 0 – tamsesnė už pagrindinę spalvą, > 0 – šviesesnė.
FACETS = {
    "gem": [(((7,2.5),(17,2.5),(15,7),(9,7)),.5), (((17,2.5),(21.5,7),(17,9),(15,7)),.22), (((21.5,7),(21.5,17),(17,15),(17,9)),-.12),
            (((21.5,17),(17,21.5),(15,17),(17,15)),-.38), (((17,21.5),(7,21.5),(9,17),(15,17)),-.5),
            (((7,21.5),(2.5,17),(7,15),(9,17)),-.36), (((2.5,17),(2.5,7),(7,9),(7,15)),-.05), (((2.5,7),(7,2.5),(9,7),(7,9)),.32),
            (((9,7),(15,7),(17,9),(17,15),(15,17),(9,17),(7,15),(7,9)),.08), (((9,7),(15,7),(17,9),(7,15),(7,9)),.36)],
    "diamond": [(((6.5,3.5),(12,3.5),(8,9.5)),.62), (((12,3.5),(16,9.5),(8,9.5)),.36), (((12,3.5),(17.5,3.5),(16,9.5)),.12),
                (((6.5,3.5),(8,9.5),(1.5,9.5)),.2), (((17.5,3.5),(22.5,9.5),(16,9.5)),-.18),
                (((1.5,9.5),(8,9.5),(12,21.5)),-.08), (((8,9.5),(16,9.5),(12,21.5)),.22), (((16,9.5),(22.5,9.5),(12,21.5)),-.4)],
    "crown": [(((2.5,7),(7.4,12),(7,18),(4.6,18)),.3), (((7.4,12),(12,3.5),(12,18),(7,18)),.12), (((12,3.5),(16.6,12),(17,18),(12,18)),-.16),
              (((16.6,12),(21.5,7),(19.4,18),(17,18)),-.36), (((4.6,18.8),(19.4,18.8),(19.4,21.6),(4.6,21.6)),.42)],
    "swords": [],
    "star": [],
}
for _k in range(5):                                               # žvaigždės spinduliai – po dvi briaunas
    _a = -math.pi/2+_k*2*math.pi/5
    _tip,_in1,_in2 = [(12+_r*math.cos(_x),12.8+_r*math.sin(_x)) for _r,_x in ((10.6,_a),(4.6,_a-math.pi/5),(4.6,_a+math.pi/5))]
    FACETS["star"] += [(((12,12.8),_in1,_tip),.38-.09*_k), (((12,12.8),_tip,_in2),-.1-.09*_k)]
for _side in (1,-1):                                              # sukryžiuoti kalavijai
    def _turn(x, y, s=_side):
        c = math.sqrt(.5)
        return 12+s*c*(x-y),12+c*(x+y)
    for _pts,_shade in ((((0,-13.4),(-1.7,-10.6),(-1.7,4.4),(0,4.4)),.62), (((0,-13.4),(1.7,-10.6),(1.7,4.4),(0,4.4)),.2),
                        (((-4.4,4.4),(4.4,4.4),(4.4,6.4),(-4.4,6.4)),-.12), (((-1.2,6.4),(1.2,6.4),(1.2,11.4),(-1.2,11.4)),-.42)):
        FACETS["swords"].append((tuple(_turn(*q) for q in _pts),_shade))


def shaded(tone, amount):
    return QColor(mix(tone,"#ffffff" if amount>0 else "#1c0d1e",abs(amount)))


def draw_jewel(p, name, tone, x, y, size):
    """Briaunuota brangenybė size × size lauke."""
    p.save()
    p.translate(x,y)
    p.scale(size/24,size/24)
    if name=="coin":
        p.setPen(Qt.NoPen)
        rim = QLinearGradient(4,2,20,22)
        rim.setColorAt(0,shaded(tone,.6))
        rim.setColorAt(1,shaded(tone,-.45))
        p.setBrush(rim)
        p.drawEllipse(QPointF(12,12),10.4,10.4)
        face = QLinearGradient(4,2,20,22)
        face.setColorAt(0,shaded(tone,-.2))
        face.setColorAt(1,shaded(tone,.25))
        p.setBrush(face)
        p.drawEllipse(QPointF(12,12),8,8)
        font = QFont(DISPLAY)
        font.setPixelSize(13)
        font.setBold(True)
        p.setFont(font)
        p.setPen(shaded(tone,-.62))
        p.drawText(QRectF(2,2,20,20.4),Qt.AlignCenter,"$")
    else:
        for points,amount in FACETS[name]:
            color = shaded(tone,amount)
            p.setPen(QPen(color,.35))                             # plonas tos pačios spalvos kraštas – be tarpelių tarp briaunų
            p.setBrush(color)
            p.drawPolygon(QPolygonF([QPointF(*q) for q in points]))
    p.restore()


class Jewel(QWidget):
    def __init__(self, layout, name, tone, size=25):
        super().__init__()
        self.name, self.tone = name, tone
        self.setFixedSize(size,size)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout.addWidget(self)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        draw_jewel(p,self.name,P["gold_fill" if self.tone=="gold" else self.tone],0,0,self.width())
        p.end()
