"""Vykstantys renginiai pradžios lange: kiekvieno žaidimo lenta nupiešiama tokia, kokią robotas matė paskutinį kartą."""
import re
import time
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QAbstractButton, QGridLayout, QSizePolicy, QWidget
import autopanele_info as info
from autopanele_qt_ui import DISPLAY, P, IGNORE, HOVER, explain, icon, mix

SIGN = {"solitaire":"cards","teleport":"house","map":"map","gifts":"gift","fashion_magazine":"star","dice":"dice",
        "calendar":"table","blocks":"grid","slot":"slot","board":"quest","memory":"cards","mados_masina":"slot"}
RANKS = {1:"A",11:"J",12:"Q",13:"K"}


def paint_grid(p, box, cells, width):
    """Langelių lenta: auksinis – rastas, rožinis – pradėta figūra, blankus – tuščias, ryškesnis – dar neatidarytas."""
    rows = max(1,-(-len(cells)//width))
    step = min(box.width()/width,box.height()/rows)
    gap = 3 if width<8 else 1.2
    x0,y0 = box.x()+(box.width()-step*width)/2,box.y()+(box.height()-step*rows)/2
    tones = {"x":P["gold_fill"],"*":P["primary"],"o":mix(P["track"],P["surface"],.62)}
    p.setPen(Qt.NoPen)
    for i,c in enumerate(cells):
        p.setBrush(QColor(tones.get(c,P["grid"])))
        r,k = divmod(i,width)
        p.drawRoundedRect(QRectF(x0+k*step+gap/2,y0+r*step+gap/2,step-gap,step-gap),step*.22,step*.22)


def paint_columns(p, box, columns):
    """Soliterio stulpeliai: matyti atversta korta, kiek po ja dar guli ir kur (auksinė) laukia dovana."""
    n = max(1,len(columns))
    wide = min(20.0,(box.width()-4*(n-1))/n)
    tall = wide*1.4
    step = min(5.2,(box.height()-tall)/max(1,max(map(len,columns),default=1)-1))
    x0 = box.x()+(box.width()-wide*n-4*(n-1))/2
    light = QColor(P["bg"]).lightness()>128
    face,back = "#ffffff" if light else "#fff7f3",mix(P["track"],P["text"],.16)
    font = QFont(DISPLAY)
    font.setPixelSize(max(8,round(wide*.62)))
    font.setBold(True)
    p.setFont(font)
    for i,col in enumerate(columns):
        x = x0+i*(wide+4)
        if not col:
            p.setPen(QPen(QColor(P["faint"]),1,Qt.DotLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(x+.5,box.y()+.5,wide-1,tall-1),3,3)
        for j,(rank,gift) in enumerate(col):
            card = QRectF(x+.5,box.y()+j*step+.5,wide-1,tall-1)
            top = j==len(col)-1
            p.setPen(QPen(QColor(P["faint"] if light else P["bg"]),1))
            p.setBrush(QColor(P["gold_fill"] if gift else face if top else back))
            p.drawRoundedRect(card,3,3)
            if top:
                p.setPen(QColor("#3a1d2d"))
                p.drawText(card,Qt.AlignCenter,RANKS.get(rank,str(rank or "?")))


def left_text(ends, now=None):
    """„Liko 1 d. 14 val.“ – kiek dar vyks renginys."""
    if not ends:
        return ""
    return "Liko "+info.H.span(max(60,ends-(now or time.time())))


class EventCard(QAbstractButton):
    """Vienas renginys: lentos miniatiūra, zona, kiek joje surinkta ir kiek liko laiko. Paspaudus – jo nustatymai."""
    HEIGHT, BOARD, EDGE = 90, 66, 11

    def __init__(self, action):
        super().__init__()
        self.card = {}
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(IGNORE,QSizePolicy.Fixed)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda:action("mados_masina" if self.card.get("type")=="mados_masina" else "renginys"))
        explain(self,lambda:self.card and info.event(self.card,SIGN.get(self.card["type"],"tent")))

    def put(self, card):
        if card!=self.card:
            self.card = card
            self.setAccessibleName(card["name"])
            self.setAccessibleDescription(self.progress())
            self.update()

    def sizeHint(self):
        return QSize(220,self.HEIGHT)

    def progress(self):
        c = self.card
        return f"{c['have']} iš {c['total']}" if c.get("total") and c.get("have") is not None else ""

    def lines(self):
        """Po pavadinimu: (zona ar renginio vardas, kiek liko)."""
        c = self.card
        if not c["known"]:
            return c["title"],"Šio robotas dar nemoka"
        soon = "Robotas žais "+info.clock(c["next"]) if c["next"] and c["next"]>time.time()+60 else "Robotas žais tuoj pat"
        return (c["zone"] or c["title"] or "Lentos dar nematyta",
                left_text(c["ends"]) or ("Vyksta nuolat" if c["type"]=="mados_masina" else soon))

    def paintEvent(self, event):
        if not self.card:
            return
        p = QPainter(self)
        try:
            p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform|QPainter.TextAntialiasing)
            self.draw(p)
        finally:
            p.end()

    def draw(self, p):
        c,w,h = self.card,self.width(),self.HEIGHT
        p.setPen(QPen(QColor(P["sky" if self.hasFocus() else "faint" if self.underMouse() else "border"]),1))
        p.setBrush(QColor(P["tile_hover" if self.underMouse() else "surface"]))
        p.drawRoundedRect(QRectF(.5,.5,w-1,h-1),13,13)
        board = QRectF(self.EDGE,(h-self.BOARD)/2,self.BOARD,self.BOARD)
        if c["columns"]:
            paint_columns(p,board,c["columns"])
        elif c["grid"]:
            paint_grid(p,board,c["grid"],max(1,c["width"] or 11))
        else:
            shade = QColor(P["sky"])
            shade.setAlpha(26)
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawRoundedRect(board,12,12)
            icon(SIGN.get(c["type"],"tent"),P["sky"]).paint(p,board.toRect().adjusted(19,19,-19,-19))
        x = self.EDGE+self.BOARD+12
        room = w-x-self.EDGE
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor(P["text"]))
        count = self.progress().replace(" iš ","/")
        second,third = self.lines()
        p.drawText(QRectF(x,10,room,19),Qt.AlignLeft|Qt.AlignVCenter,p.fontMetrics().elidedText(c["name"],Qt.ElideRight,room))
        font.setPixelSize(12)
        font.setWeight(QFont.Normal)
        p.setFont(font)
        p.setPen(QColor(P["muted"]))
        fm = p.fontMetrics()
        need = fm.horizontalAdvance(count)+6 if count else 0
        p.drawText(QRectF(x,29,room,17),Qt.AlignLeft|Qt.AlignVCenter,fm.elidedText(second,Qt.ElideRight,int(room-need)))
        p.drawText(QRectF(x,63,room,17),Qt.AlignLeft|Qt.AlignVCenter,fm.elidedText(third,Qt.ElideRight,room))
        if count:
            p.setPen(QColor(P["text"]))
            p.drawText(QRectF(x,29,room,17),Qt.AlignRight|Qt.AlignVCenter,count)
            self.draw_steps(p,QRectF(x,51,room,6),c["have"],c["total"])

    def draw_steps(self, p, r, have, total):
        """Kai daiktų nedaug – po padalą kiekvienam, kai daug – ištisinė juosta."""
        p.setPen(Qt.NoPen)
        parts = total if total<=14 else 1
        gap = 2.5 if parts>1 else 0
        size = (r.width()-gap*(parts-1))/parts
        for i in range(parts):
            p.setBrush(QColor(P["gold_fill"] if parts>1 and i<have else P["track"]))
            p.drawRoundedRect(QRectF(r.x()+i*(size+gap),r.y(),size,r.height()),2.5,2.5)
        if parts==1 and have:
            p.setBrush(QColor(P["gold_fill"]))
            p.drawRoundedRect(QRectF(r.x(),r.y(),max(6,r.width()*min(1,have/total)),r.height()),2.5,2.5)


class EventShelf(QWidget):
    """Visi vykstantys renginiai: siaurame lange po du, plačiame – vienoje eilėje."""
    def __init__(self, layout, action):
        super().__init__()
        self.action,self.items,self.cols = action,[],0
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0,0,0,0)
        self.grid.setSpacing(9)
        layout.addWidget(self)

    def put(self, cards):
        while len(self.items)<len(cards):
            self.items.append(EventCard(self.action))
            self.items[-1].setParent(self)
        for item,card in zip(self.items,cards):
            item.put(card)
        for item in self.items[len(cards):]:
            item.card = {}
            item.hide()
        self.setVisible(bool(cards))
        self.place()

    def place(self):
        n = sum(bool(i.card) for i in self.items)
        cols = max(1,min(n,max(2,self.width()//235)))
        if (cols,n)==self.cols:
            return
        self.cols = cols,n
        for i in range(self.grid.columnCount()):
            self.grid.setColumnStretch(i,0)
        for i,item in enumerate(self.items[:n]):
            self.grid.removeWidget(item)
            row,col = divmod(i,cols)
            last = i==n-1
            self.grid.addWidget(item,row,col,1,cols-col if last else 1)     # paskutinis užpildo eilutę iki galo
            item.show()
        for i in range(cols):
            self.grid.setColumnStretch(i,1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.place()


# Kas eilutę po eilutės kartojasi ir nieko nepasako – lieka tik žurnale
ROUTINE = re.compile(r"^(Atidaroma |Arenos energija: |BP (energija|leidimai): |Kitas veiksmas|Zonos: |Leidimų dar |"
                     r"Per mažai energijos|Energija išnaudota|Arenos energija panaudota|Soliteris: nemokamas )")


class Feed(QWidget):
    """Naujausi roboto darbai: naujausias viršuje, rodomos tik sveikos eilutės."""
    ROW = 23

    def __init__(self, layout):
        super().__init__()
        self.rows,self.hover = [],None
        self.setMinimumHeight(self.ROW*3)
        self.setSizePolicy(IGNORE,IGNORE)
        self.setMouseTracking(True)
        layout.addWidget(self,1)

    def add(self, at, text, tone="text"):
        if text and not ROUTINE.match(text):
            times = 1
            if self.rows and self.rows[0][1]==text:      # tas pats dar kartą – viena eilutė su „×2“
                times,self.rows = self.rows[0][3]+1,self.rows[1:]
            self.rows = [(at,text,tone,times),*self.rows[:39]]
            self.setAccessibleDescription("; ".join(f"{a} {t}" for a,t,*_ in self.rows[:8]))
            self.update()

    def line_font(self):
        font = QFont(self.font())
        font.setPixelSize(12)
        return font

    def visible_rows(self):
        """Naujausiam įrašui skiriamos iki dviejų eilučių. Piešimas ir užvedimas naudoja tas pačias ribas."""
        fm = QFontMetrics(self.line_font())
        y = 0
        for at,text,tone,times in self.rows:
            if y+self.ROW>self.height():
                break
            room = self.width()-42-(fm.horizontalAdvance(f"×{times}")+7 if times>1 else 0)
            first = fm.elidedText(text,Qt.ElideRight,room)
            lines = [first]
            if y==0 and first!=text and self.height()>=self.ROW*2:
                # Nekeliame žodžio viduryje. Jei pradžioje ilgas adresas, lieka viena eilutė.
                cut = first.rfind(" ")
                if cut>0:
                    lines = [text[:cut],fm.elidedText(text[cut+1:],Qt.ElideRight,self.width()-42)]
            spot = QRect(0,y,self.width(),len(lines)*self.ROW)
            yield spot,lines
            y += spot.height()

    def seen(self):
        return self.rows[:sum(1 for _ in self.visible_rows())]

    def mouseMoveEvent(self, e):
        pos = e.position().toPoint()
        i,spot = next(((i,r) for i,(r,_) in enumerate(self.visible_rows()) if r.contains(pos)),(None,None))
        if i!=self.hover:
            self.hover = i
            if i is None:
                HOVER.unpeek()
            else:
                at,text,_,times = self.rows[i]
                HOVER.peek(self,spot,
                           {"title":at+(f", {times} kartus iš eilės" if times>1 else ""),"sub":text})
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        HOVER.unpeek()
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setFont(self.line_font())
        if not self.rows:
            p.setPen(QColor(P["muted"]))
            p.drawText(self.rect(),Qt.AlignLeft|Qt.AlignTop|Qt.TextWordWrap,"Kol kas ramu. Čia matysi, ką robotas nuveikė.")
        for (at,_,tone,times),(spot,lines) in zip(self.rows,self.visible_rows()):
            y = spot.y()
            p.setPen(QColor(P["muted"]))
            p.drawText(QRectF(0,y,38,self.ROW),Qt.AlignLeft|Qt.AlignVCenter,at)
            room = self.width()-42
            if times>1:
                p.drawText(QRectF(42,y,room,self.ROW),Qt.AlignRight|Qt.AlignVCenter,f"×{times}")
            p.setPen(QColor(P[tone]))
            for line in lines:
                p.drawText(QRectF(42,y,room,self.ROW),Qt.AlignLeft|Qt.AlignVCenter,line)
                y += self.ROW
        p.end()


class Energy(QWidget):
    """Energija – tiek padalų, kiek jos daugiausia telpa; pilnos nuspalvintos."""
    def __init__(self, layout, tone):
        super().__init__()
        self.tone,self.now,self.most = tone,0,0
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFixedHeight(32)
        self.setSizePolicy(IGNORE,QSizePolicy.Fixed)
        layout.addWidget(self)

    def put(self, now, most):
        if (now,most)!=(self.now,self.most):
            self.now,self.most = now,most
            self.update()

    def paintEvent(self, event):
        if not self.most:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        n = min(self.most,24)
        full = round(self.now*n/self.most)
        step,lean = self.width()/n,6          # pasviros padalos – kaip prietaiso skydelyje
        for i in range(n):
            p.setBrush(QColor(P[self.tone] if i<full else P["track"]))
            x,wide = i*step*(self.width()-lean)/self.width(),max(1,step-3)
            p.drawPolygon(QPolygonF([QPointF(x+lean,13),QPointF(x+lean+wide,13),QPointF(x+wide,31),QPointF(x,31)]))
        p.end()
