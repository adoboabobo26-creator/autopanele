"""Statistikos pasakojimų valdikliai: dvikovų juosta, kalendorius, šaltiniai, ženkliukai, „kol tavęs nebuvo“, savaitės kortelė."""
from datetime import date, timedelta
from PySide6.QtCore import Qt, QEvent, QRect, QRectF, QSize, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QGuiApplication, QImage, QLinearGradient, QPainter, QPen, QPixmap)
from PySide6.QtWidgets import QDialog, QFileDialog, QFrame, QGridLayout, QLabel, QSizePolicy, QWidget
import autopanele_info as info
import autopanele_istorija as H
from autopanele_logo import logo_image
from autopanele_stilius import THEMES
from autopanele_qt_ui import (DISPLAY, P, IGNORE, HOVER, MOTION, EXP, Graph, Scroll, Symbol, animate, box, button, check, compact,
                              explain, explain_text, frame, full, icon, label, mix, pixmap, row)

WEEKDAYS = ("Pr","An","Tr","Kt","Pn","Št","Sk")


def ink(background):
    """Tamsus arba šviesus tekstas – kuris ant šio fono geriau įskaitomas."""
    def light(h):
        c = QColor(h)
        return sum(k*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4)
                   for k,v in ((.2126,c.redF()),(.7152,c.greenF()),(.0722,c.blueF())))
    l = light(background)
    return max(("#ffffff","#24101c"),key=lambda t:(max(l,light(t))+.05)/(min(l,light(t))+.05))


class Reveal(QWidget):
    """Piešinys, kuris pasikeitus duomenims vieną kartą sklandžiai atsiskleidžia."""
    def __init__(self, layout, height, ms=700):
        super().__init__()
        self.data, self.hover, self.at, self.ms, self.anim = None, None, 1.0, ms, None
        self.setFixedHeight(height)
        self.setSizePolicy(IGNORE,QSizePolicy.Fixed)
        self.setMouseTracking(True)
        layout.addWidget(self)

    def put(self, data):
        if data==self.data:
            return
        fresh = self.data is None or len(data)!=len(self.data)+1     # viena nauja dvikova – be animacijos
        self.data, self.hover = data, None
        if self.anim:
            self.anim.stop()
            self.anim.deleteLater()
            self.anim = None
        self.at = 1.0
        if fresh and MOTION["on"] and self.isVisible():
            self.anim = animate(self,self.ms,self.step)
        self.update()

    def step(self, v):
        self.at = v
        self.update()

    def spot(self, x, y):
        """Kuris elementas po pele."""

    def area(self, i):
        """Elemento sritis – prie jos rodoma kortelė."""
        return self.rect()

    def facts(self, i):
        """Ką apie elementą papasakoti (žr. autopanele_info)."""

    def mouseMoveEvent(self, e):
        i = self.spot(e.position().x(),e.position().y()) if self.data else None
        if i!=self.hover:
            self.hover = i
            if i is None:
                HOVER.unpeek()
            else:
                HOVER.peek(self,self.area(i),self.facts(i))
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        HOVER.unpeek()
        self.update()

    def paintEvent(self, event):
        if self.data:
            p = QPainter(self)
            p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
            try:
                self.draw(p,self.width(),self.height())
            finally:
                p.end()


class Ribbon(Reveal):
    """Kiekviena dvikova – brūkšnys: aukštas – pergalė, žemas – pralaimėjimas, auksinis – ilgiausia serija."""
    TIMES = 20      # apačioje – pirmos ir paskutinės dvikovos laikas, tiksliai po jomis
    def __init__(self, layout):
        super().__init__(layout,72+self.TIMES,900)

    def put(self, data):
        super().put(data)
        self.run = H.best_run(data)
        won = sum(w for _,w in data)
        self.setAccessibleName(f"Dvikovų eiga: {won} pergalių iš {len(data)}, ilgiausia serija {self.run[0]}")

    def step_width(self):
        return min(22,self.width()/max(1,len(self.data)))

    def spot(self, x, y):
        i = int(x/self.step_width())
        return i if 0<=i<len(self.data) else None

    def area(self, i):
        dx = self.step_width()
        return QRect(int(i*dx),0,max(1,round(dx)),self.height())

    def facts(self, i):
        return info.duel(self.data,i)

    def draw(self, p, w, h):
        dx = self.step_width()
        gap = 1.5 if dx>4 else .5
        length,start = self.run
        h -= self.TIMES
        p.setPen(QColor(P["muted"]))
        room = p.fontMetrics().horizontalAdvance("00:00")+4
        end = max(dx*len(self.data),room*2+14)
        p.drawText(QRectF(0,h+3,room,self.TIMES-3),Qt.AlignLeft|Qt.AlignBottom,self.data[0][0])
        if len(self.data)>1:
            p.drawText(QRectF(end-room,h+3,room,self.TIMES-3),Qt.AlignRight|Qt.AlignBottom,self.data[-1][0])
        p.setPen(Qt.NoPen)
        for i,(_,won) in enumerate(self.data[:round(len(self.data)*self.at)]):
            hot = length>=5 and start<=i<start+length
            size = h if hot else h*.62 if won else h*.16
            color = QColor(P["gold_fill" if hot else "primary" if won else "faint"])
            p.setBrush(color.lighter(125) if i==self.hover else color)
            p.drawRoundedRect(QRectF(i*dx,(h-size)/2,max(1,dx-gap),size),min(2.5,dx/3),min(2.5,dx/3))


class Calendar(Reveal):
    """Penkios savaitės: kuo ryškesnė diena, tuo daugiau patirties; auksinė – rekordas. Dieną galima pasirinkti."""
    picked = Signal(str)
    WEEKS, HEAD, CELL = 5, 20, 33

    def __init__(self, layout):
        super().__init__(layout,self.HEAD+self.CELL*self.WEEKS)
        self.chosen = self.today = ""
        self.about = lambda day:None      # apie dieną papasakoja puslapis – jis turi visus duomenis
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)

    def show_days(self, days, today, chosen, record):
        last = date.fromisoformat(today)
        first = last-timedelta(days=last.weekday()+7*(self.WEEKS-1))
        cells = [(first+timedelta(days=i)).isoformat() for i in range(7*self.WEEKS)]
        self.today = today
        self.record = record
        data = [(d,(days.get(d) or {}).get("earn_exp",0) if days.get(d) else None) for d in cells]
        if data!=self.data:
            fresh = self.data is None
            self.data = data
            if fresh and MOTION["on"] and self.isVisible():
                self.anim = animate(self,self.ms,self.step)
        self.chosen = chosen
        self.setAccessibleName(f"Kalendorius, pasirinkta {chosen}")
        self.update()

    def spot(self, x, y):
        col,line = int(x/(self.width()/7)),int((y-self.HEAD)//self.CELL)
        i = line*7+col
        return i if 0<=col<7 and 0<=line<self.WEEKS and self.data[i][0]<=self.today else None

    def area(self, i):
        dx = self.width()/7
        return QRect(int(i%7*dx),self.HEAD+i//7*self.CELL,int(dx),self.CELL)

    def facts(self, i):
        return self.about(self.data[i][0])

    def pick(self, i):
        if 0<=i<len(self.data) and self.data[i][1] is not None:
            self.picked.emit(self.data[i][0])

    def mousePressEvent(self, e):
        i = self.spot(e.position().x(),e.position().y()) if self.data else None
        if i is not None:
            self.pick(i)

    def keyPressEvent(self, e):
        move = {Qt.Key_Left:-1,Qt.Key_Right:1,Qt.Key_Up:-7,Qt.Key_Down:7}.get(e.key())
        if move and self.data:
            days = [d for d,_ in self.data]
            self.pick((days.index(self.chosen) if self.chosen in days else len(days)-1)+move)
        else:
            super().keyPressEvent(e)

    def draw(self, p, w, h):
        dx = w/7
        font = self.font()
        font.setPixelSize(11)
        p.setFont(font)
        p.setPen(QColor(P["muted"]))
        for i,name in enumerate(WEEKDAYS):
            p.drawText(QRectF(i*dx,0,dx,self.HEAD-3),Qt.AlignCenter,name)
        peak = max([v or 0 for _,v in self.data]+[1])
        shown = round(len(self.data)*self.at)
        font.setPixelSize(12)
        for i,(day,v) in enumerate(self.data[:shown]):
            if day>self.today:
                break
            cell = QRectF(i%7*dx+2,self.HEAD+i//7*self.CELL+2,dx-4,self.CELL-4)
            best = day==self.record
            tone = P["gold_fill"] if best else P["track"] if not v else mix(P["track"],P["primary"],.12+.88*min(1,v/peak))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(tone) if v is not None else Qt.NoBrush)
            if v is None:
                p.setPen(QPen(QColor(P["border"]),1))
            p.drawRoundedRect(cell,8,8)
            if day==self.chosen or i==self.hover:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(P["sky" if self.hasFocus() and day==self.chosen else "text"]),2 if day==self.chosen else 1))
                p.drawRoundedRect(cell.adjusted(-1,-1,1,1),9,9)
            font.setBold(best or day==self.today)
            p.setFont(font)
            p.setPen(QColor(P["muted"] if v is None else ink(tone)))
            p.drawText(cell,Qt.AlignCenter,str(int(day[8:])))


class Bars(Reveal):
    """Iš kur atėjo doleriai: gulsti stulpeliai nuo didžiausio."""
    LINE = 37

    def __init__(self, layout, tone, count=5):
        super().__init__(layout,self.LINE*count)
        self.tone = tone
        self.days, self.other = 0, []

    def spot(self, x, y):
        i = int(y//self.LINE)
        return i if 0<=i<len(self.data) else None

    def area(self, i):
        return QRect(0,i*self.LINE,self.width(),self.LINE-4)

    def facts(self, i):
        name,v = self.data[i]
        return info.source(name,v,self.total,self.days,self.other if name=="Kita" else ())

    def put(self, data):
        self.total = sum(v for _,v in data) or 1
        super().put(data)

    def draw(self, p, w, h):
        for i,(name,v) in enumerate(self.data):
            y = i*self.LINE
            right = f"{compact(v)}  ·  {v/self.total:.0%}"
            p.setPen(QColor(P["muted"]))
            p.drawText(QRectF(0,y,w,20),Qt.AlignRight|Qt.AlignVCenter,right)
            p.setPen(QColor(P["text"]))
            room = w-p.fontMetrics().horizontalAdvance(right)-12
            p.drawText(QRectF(0,y,room,20),Qt.AlignLeft|Qt.AlignVCenter,p.fontMetrics().elidedText(name,Qt.ElideRight,int(room)))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["track"]))
            p.drawRoundedRect(QRectF(0,y+23,w,7),3.5,3.5)
            p.setBrush(QColor(P["gold_fill" if self.tone=="gold" else self.tone]))
            p.drawRoundedRect(QRectF(0,y+23,max(7,w*v/self.total*self.at),7),3.5,3.5)


class Badge(QWidget):
    """Ženkliukas: pelnytas – auksinis, kitu atveju žiedas rodo, kiek jau nueita."""
    def __init__(self):
        super().__init__()
        self.b = None
        self.setFixedHeight(98)
        self.setSizePolicy(EXP,QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.TabFocus)
        explain(self,lambda:self.b and info.badge(self.b),0)

    def event(self, e):
        if e.type() in (QEvent.Enter,QEvent.Leave,QEvent.FocusIn,QEvent.FocusOut):
            self.update()
        return super().event(e)

    def put(self, b):
        if b==self.b:
            return
        self.b = b
        about = info.badge(b)
        self.setAccessibleName(f"{about['title']}. {about['sub']}. "+", ".join(" ".join(r) for r in about.get("rows",[])))
        self.update()

    def paintEvent(self, event):
        b = self.b
        if not b:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        w,mid = self.width(),self.width()/2
        if self.underMouse() or self.hasFocus():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(P["tile_hover"]))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1,0,-1,-1),10,10)
        ring = QRectF(mid-24,5,48,48)
        if b["earned"]:
            shade = QColor(P["gold_fill"])
            shade.setAlpha(40)
            p.setPen(QPen(QColor(P["gold_fill"]),2.5))
            p.setBrush(shade)
            p.drawEllipse(ring)
        else:
            p.setPen(QPen(QColor(P["track"]),2.5))
            p.drawEllipse(ring)
            p.setPen(QPen(QColor(P["primary"]),2.5,Qt.SolidLine,Qt.RoundCap))
            if b["frac"] and not b["secret"]:
                p.drawArc(ring,90*16,-round(360*16*b["frac"]))
        font = self.font()
        if b["secret"]:
            font.setPixelSize(22)
            font.setBold(True)
            p.setFont(font)
            p.setPen(QColor(P["faint"]))
            p.drawText(ring,Qt.AlignCenter,"?")
        else:
            icon(b["icon"],P["gold" if b["earned"] else "faint"]).paint(p,round(mid-11),18,22,22)
        font.setPixelSize(12)
        font.setBold(b["earned"])
        p.setFont(font)
        p.setPen(QColor(P["text" if b["earned"] else "muted"]))
        p.drawText(QRectF(2,57,w-4,18),Qt.AlignCenter,p.fontMetrics().elidedText("Slaptas" if b["secret"] else b["name"],Qt.ElideRight,int(w-6)))
        font.setPixelSize(11)
        font.setBold(False)
        p.setFont(font)
        p.setPen(QColor(P["muted"]))
        p.drawText(QRectF(2,75,w-4,16),Qt.AlignCenter,(b["day"][5:] or "Pelnyta") if b["earned"] else
                   "Rask užuominą" if b["secret"] else f"{int(b['frac']*100)} %")
        p.end()


class Shelf(QWidget):
    """Ženkliukų lentyna: kiek telpa į eilutę."""
    def __init__(self, layout, count):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0,0,0,0)
        self.grid.setSpacing(4)
        self.cols, self.items = 0, [Badge() for _ in range(count)]
        layout.addWidget(self)
        self.place(6)

    def place(self, cols):
        if cols==self.cols:
            return
        for i in range(max(self.cols,cols)):
            self.grid.setColumnStretch(i,int(i<cols))
        self.cols = cols
        for i,w in enumerate(self.items):
            self.grid.addWidget(w,i//cols,i%cols)

    def put(self, badges):
        for w,b in zip(self.items,badges):
            w.put(b)


class Collection(QWidget):
    """Visi ženkliukai pagal grupes."""
    def __init__(self, layout, app):
        super().__init__()
        self.app = app
        layout.addWidget(self)
        body = box(self,gap=11)
        self.head = label(body,"","headline",wrap=True)
        label(body,"Šiuos ženkliukus sugalvojo AutoPanelė, žaidime jų nėra. Užvesk pelę ir pamatysi, už ką jie",wrap=True)
        self.groups = []
        grid = QGridLayout()
        grid.setSpacing(11)
        body.addLayout(grid)
        for g,name in enumerate(H.BADGE_GROUPS):
            card = frame(grid,gap=4)
            grid.addWidget(card.parentWidget(),g,0)
            line = row(card)
            label(line,name,"bold",1)
            count = label(line)
            self.groups.append((count,Shelf(card,sum(b.group==g for b in H.BADGES))))

    def refresh(self):
        shelf = H.badges(H.frozen(self.app.ap.stats))
        done = sum(b["earned"] for b in shelf)
        self.head.setText(f"Surinkta {done} iš {len(shelf)}")
        for g,(count,row_) in enumerate(self.groups):
            mine = [b for b in shelf if b["group"]==g]
            row_.put(mine)
            count.setText(f"{sum(b['earned'] for b in mine)} iš {len(mine)}")


class Overview(QWidget):
    """Statistikos apžvalga: kas nutiko, o ne tik kiek."""
    def __init__(self, layout, app, all_badges):
        super().__init__()
        self.app, self.day = app, None
        layout.addWidget(self)
        body = box(self,gap=11)
        top = row(body,14)
        story = QWidget()
        top.addWidget(story,1)
        line = box(story,True,14)
        self.sign = Symbol(line,"crown","gold",50)
        words = box(gap=1)
        line.addLayout(words,1)
        explain(story,lambda:self.about(self.shown))
        self.head = label(words,"","headline",wrap=True)
        self.detail = label(words,wrap=True)
        self.back = button(top,"Rodyti naujausią",lambda:self.choose(None),"small")
        fights = frame(body)
        line = row(fights)
        label(line,"Dvikovų eiga","bold",1)
        self.run = label(line)
        self.ribbon = Ribbon(fights)
        self.legend = label(fights)
        pair = row(body,11)
        left = frame(pair,stretch=1)
        line = row(left)
        label(line,"Patirtis pagal dieną","bold",1)
        self.record = label(line)
        self.calendar = Calendar(left)
        self.calendar.picked.connect(self.choose)
        self.calendar.about = lambda day:self.about(day,"" if day==self.shown else "Spustelėk ir pamatysi visą dieną")
        left.addStretch()
        right = frame(pair,stretch=1)
        line = row(right)
        label(line,"Iš kur atėjo doleriai","bold",1)
        self.since = label(line)
        self.sources = Bars(right,"gold")
        right.addStretch()
        shelf = frame(body)
        line = row(shelf)
        label(line,"Ženkliukai","bold",1)
        self.count = label(line)
        button(line,"Visi ženkliukai",all_badges,"small","medal")
        self.shelf = Shelf(shelf,6)

    def about(self, day, foot=""):
        return info.day(H.frozen(self.app.ap.stats),day,self.app.ap.game_day(),foot)

    def choose(self, day):
        self.day = day
        self.refresh()

    def refresh(self):
        ap = self.app.ap
        s = H.frozen(ap.stats)
        days,today = s["days"],ap.game_day()
        yesterday = (date.fromisoformat(today)-timedelta(days=1)).isoformat()
        if self.day not in days:
            self.day = None
        # diena ką tik prasidėjo – įdomiau vakarykštė
        day = self.day or (yesterday if days.get(yesterday) and len(H.duels(s,today))<40 else today)
        self.shown = day
        head,detail,tone,sign = H.story(s,day,today)
        self.head.setText(head)
        self.detail.setText(detail)
        self.sign.name = sign
        self.sign.set_tone(tone)
        self.sign.update()
        self.back.setVisible(self.day is not None)
        rows = H.duels(s,day)
        self.ribbon.put(rows)
        self.ribbon.setVisible(bool(rows))
        self.run.setVisible(bool(rows))
        fought = bool((days.get(day) or {}).get("arena"))
        self.legend.setText("Aukštas brūkšnys – pergalė, žemas – pralaimėjimas, auksas – ilgiausia serija" if rows else
                            "Šios dienos dvikovų eiga neišsaugota" if fought else "Tą dieną dvikovų dar nebuvo")
        if rows:
            n,start = H.best_run(rows)
            text = f"{H.wins(n)} iš eilės, {rows[start][0]}–{rows[start+n-1][0]}" if n>1 else f"Dvikovų: {len(rows)}"
            if n>=10 and "01:00"<rows[start][0]<"05:00":
                text += ". Robotas nemiegojo"
            self.run.setText(text)
        best = (s["records"].get("earn_exp") or {}).get("day","")
        live = (days.get(today) or {}).get("earn_exp",0) or 0
        top = (s["records"].get("earn_exp") or {}).get("v",0)
        if live>top>0:
            best,top = today,live
        self.record.setText(f"★ {best[5:]}, {full(top)}" if best else "")
        self.calendar.show_days(days,today,day,best)
        sources = sorted(((ap.EARN_SOURCES.get(k,k),v.get("earn_dollars",0) or 0) for k,v in s["by_source"].items()),
                         key=lambda r:-r[1])
        sources = [r for r in sources if r[1]>0]
        self.sources.days = sum(bool(d) for d in days.values())
        self.sources.other = sources[4:]
        if len(sources)>5:
            sources = sources[:4]+[("Kita",sum(v for _,v in sources[4:]))]
        self.sources.put(sources)
        self.since.setText("Nuo "+str(s.get("since",""))[5:] if sources else "Dar nėra")
        shelf = H.badges(s)
        self.shelf.put(H.highlights(shelf))
        self.count.setText(f"{sum(b['earned'] for b in shelf)} iš {len(shelf)}")


class Away(QFrame):
    """„Kol tavęs nebuvo“: ką robotas uždirbo, kol langas nematytas."""
    def __init__(self, layout):
        super().__init__()
        self.setObjectName("card")
        layout.addWidget(self)
        body = box(self,gap=8,pad=(14,10,10,12))
        line = row(body)
        self.title = label(line,"","bold",1)
        self.close_button = button(line,"Supratau",self.hide,"small","check")
        self.cells = row(body,18)
        self.anims, self.values, self.parts = [], [], []
        self.hide()

    def tell(self, news):
        for a in self.anims:
            a.stop()
        self.anims, self.values, self.parts = [], [], []
        while self.cells.count():
            w = self.cells.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.title.setText("Kol tavęs nebuvo ("+news["time"]+")")
        self.show()
        items = [(v,text,sign,tone) for _,v,text,sign,tone in news["items"][:5]]
        if news["run"]>=5:
            items.append((news["run"],"pergalių serija","bolt","gold"))
        for v,text,sign,tone in items:
            cell = QWidget()
            self.cells.addWidget(cell)
            self.parts.append(cell)
            line = box(cell,True,8)
            explain(cell,lambda v=v,text=text,sign=sign:{"title":H.wins(v)+" iš eilės","sub":"Ilgiausia serija, kol langas buvo nematomas"}
                    if sign=="bolt" else info.gained(v,text,news["hours"]))
            Symbol(line,sign,tone,30)
            words = box(gap=0)
            line.addLayout(words)
            number = label(words,"","value")
            label(words,text)
            show = lambda x,w=number,v=v:w.setText(("+" if w.property("plus") else "")+compact(v*x if x<1 else v))
            number.setProperty("plus",sign!="bolt")
            show(1.0)
            number.setMinimumWidth(number.sizeHint().width())
            self.values.append(number)
            if MOTION["on"]:
                self.anims.append(animate(number,1100,show))
        self.cells.addStretch()
        self.fit()

    def fit(self):
        """Siaurame lange rodoma tiek skaičių, kiek telpa nenukirptų (serija lieka, ji įdomiausia)."""
        room = self.width()-24
        order = self.parts[:1]+self.parts[-1:]+self.parts[1:-1] if len(self.parts)>1 else self.parts
        for cell in order:
            room -= cell.sizeHint().width()+self.cells.spacing()
            cell.setVisible(room>=-self.cells.spacing())

    def minimumSizeHint(self):
        return QSize(0,super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()


class Chase(QFrame):
    """Kai iki rekordo visai nedaug – kiek dar trūksta."""
    def __init__(self, layout):
        super().__init__()
        self.setObjectName("card")
        layout.addWidget(self)
        line = box(self,True,10,(12,7,14,7))
        self.sign = Symbol(line,"trophy","gold",26)
        self.text = label(line,"","bold")
        self.bar = Graph(line,"gold",9)
        line.setStretch(2,1)
        self.about = lambda:None
        explain(self,lambda:self.about())
        self.hide()

    def put(self, c):
        self.setVisible(bool(c))
        if c:
            self.text.setText(c["text"])
            self.bar.setVisible(not c["done"])
            self.bar.series([("Rekordas",c["frac"],"")])


# ---------------------------------------------------------------- savaitės kortelė
def week_facts(ap, monday):
    s = H.frozen(ap.stats)
    names = [(monday+timedelta(days=i)).isoformat() for i in range(7)]
    days = [s["days"].get(n) or {} for n in names]
    before = [s["days"].get((monday+timedelta(days=i-7)).isoformat()) or {} for i in range(7)]
    def total(key,rows=days):
        return sum(d.get(key,0) or 0 for d in rows)
    won,lost = total("arena_wins"),total("arena_losses")
    old = total("earn_dollars",before)
    whole = all(before) and all(days)
    fights = []
    for n,d in zip(names,days):      # diena be išsaugotos eigos nutraukia seriją – kitaip dvi serijos susilietų
        fights += H.duels(s,n) or ([("",False)] if d.get("arena") else [])
    exp = [d.get("earn_exp",0) or 0 for d in days]
    return {"monday":monday,"days":sum(bool(d) for d in days),"dollars":total("earn_dollars"),"exp":exp,
            "emeralds":total("earn_emerald"),"wins":won,"rate":won/(won+lost) if won+lost else None,
            "run":H.best_run(fights)[0],"saved":sum(H.saved(d) for d in days),
            "up":round(100*(total("earn_dollars")-old)/old) if old and whole else None}


def week_range(monday):
    end = monday+timedelta(days=6)
    a = f"{H.MONTHS[monday.month-1]} {monday.day}"
    b = str(end.day) if end.month==monday.month else f"{H.MONTHS[end.month-1]} {end.day}"
    return a[0].upper()+a[1:]+" – "+b+" d."


def week_image(facts, portrait):
    """1080 × 1080 paveikslėlis draugams: visada tamsus, be vardo ir jokių paskyros duomenų."""
    C = THEMES["dark"]
    image = QImage(1080,1080,QImage.Format_ARGB32_Premultiplied)
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform|QPainter.TextAntialiasing)

    def text(x,y,w,h,value,size,tone="text",bold=False,align=Qt.AlignLeft):
        font = QFont(DISPLAY)
        font.setBold(bold)
        while size>18:
            font.setPixelSize(size)
            if QFontMetrics(font).horizontalAdvance(value)<=w:
                break
            size -= 2
        p.setFont(font)
        p.setPen(QColor(C[tone]))
        p.drawText(QRectF(x,y,w,h),align|Qt.AlignVCenter|Qt.TextDontClip,value)

    back = QLinearGradient(0,0,0,1080)
    back.setColorAt(0,QColor(C["surface_top"]))
    back.setColorAt(1,QColor(C["bg"]))
    p.fillRect(image.rect(),back)
    stripe = QLinearGradient(0,0,1080,0)
    for at,tone in ((0,"primary"),(.6,"gold"),(1,"violet")):
        stripe.setColorAt(at,QColor(C[tone]))
    p.fillRect(QRectF(0,0,1080,12),stripe)
    p.drawPixmap(QRectF(64,64,120,120),portrait,QRectF(portrait.rect()))
    p.setPen(QPen(QColor(C["primary"]),4))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(60,60,128,128))
    text(214,68,800,60,"Mano savaitė",48,bold=True)
    text(214,126,800,48,week_range(facts["monday"]),32,"muted")
    text(64,232,952,120,compact(facts["dollars"])+" dolerių",104,"gold",True)
    note = "uždirbta per savaitę" if facts["days"]==7 else f"uždirbta per {facts['days']} d."
    if (facts["up"] or 0)>0:
        note += f", {facts['up']} % daugiau nei prieš tai"
    text(64,350,952,44,note,32,"muted")
    rate = f"arenos pergalės ({facts['rate']:.0%})" if facts["rate"] is not None else "arenos pergalės"
    cells = [("star","violet",full(sum(facts["exp"])),"patirties taškai"),("swords","primary",full(facts["wins"]),rate),
             ("gem","ok",full(round(facts["emeralds"])),"smaragdai"),
             ("bolt","gold",full(facts["run"]) if facts["run"] else "–","ilgiausia pergalių serija")]
    for i,(sign,tone,value,name) in enumerate(cells):
        x,y = 64+i%2*486,432+i//2*142
        p.setPen(QPen(QColor(C["border"]),2))
        p.setBrush(QColor(C["surface"]))
        p.drawRoundedRect(QRectF(x,y,466,122),24,24)
        icon(sign,C[tone]).paint(p,x+26,y+37,48,48)
        text(x+98,y+14,350,54,value,44,bold=True)
        text(x+98,y+68,350,36,name,26,"muted")
    peak = max(facts["exp"]+[1])
    for i,v in enumerate(facts["exp"]):
        x = 64+i*139
        size = 150*v/peak
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["gold" if v==peak else "primary" if v else "track"]))
        p.drawRoundedRect(QRectF(x+22,900-max(6,size),74,max(6,size)),10,10)
        text(x,906,118,34,WEEKDAYS[i],24,"muted",align=Qt.AlignHCenter)
    n = facts["saved"]
    text(64,962,952,44,f"Pirštai pailsėjo: {full(n)} "+
         H.lt_plural(n,"sutaupytas paspaudimas","sutaupyti paspaudimai","sutaupytų paspaudimų"),30)
    text(64,1010,952,36,"AutoPanelė",24,"muted")
    p.end()
    return image


class WeekDialog(QDialog):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.setWindowTitle("Savaitės kortelė")
        this = date.fromisoformat(app.ap.game_day())
        this -= timedelta(days=this.weekday())
        self.mondays = this-timedelta(days=7),this
        body = box(self,gap=12,pad=16)
        line = row(body)
        self.tabs = [button(line,t,lambda i=i:self.choose(i),"small",check=True) for i,t in enumerate(("Praėjusi savaitė","Ši savaitė"))]
        line.addStretch()
        self.picture = QLabel()
        self.picture.setFixedSize(480,480)
        body.addWidget(self.picture)
        line = row(body)
        self.note = label(line,"","sub",1)
        button(line,"Išsaugoti…",self.save)
        button(line," Kopijuoti",self.copy,"primary","table")
        self.choose(0 if week_facts(app.ap,self.mondays[0])["days"] else 1)

    def choose(self, i):
        for k,b in enumerate(self.tabs):
            check(b,k==i)
        self.monday = self.mondays[i]
        facts = week_facts(self.app.ap,self.monday)
        self.image = week_image(facts,pixmap(logo_image(256)))
        scale = self.devicePixelRatioF()
        small = QPixmap.fromImage(self.image).scaled(round(480*scale),round(480*scale),Qt.KeepAspectRatio,Qt.SmoothTransformation)
        small.setDevicePixelRatio(scale)
        self.picture.setPixmap(small)
        self.picture.setAccessibleName(f"Savaitės kortelė, {week_range(self.monday)}")
        self.note.setText("" if facts["days"] else "Šios savaitės įrašų dar nėra")

    def copy(self):
        QGuiApplication.clipboard().setImage(self.image)
        self.note.setText("Nukopijuota, gali įklijuoti į pokalbį")

    def save(self):
        path,_ = QFileDialog.getSaveFileName(self,"Išsaugoti kortelę",f"savaite-{self.monday}.png","Paveikslėlis (*.png)")
        if path:
            self.note.setText("Išsaugota" if self.image.save(path,"PNG") else "Nepavyko išsaugoti, pabandyk kitą aplanką")
