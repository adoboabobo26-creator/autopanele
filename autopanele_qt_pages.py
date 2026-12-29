"""AutoPanelės puslapiai ir duomenų atvaizdavimas Qt lange."""
import math
import re
import time
from datetime import date, timedelta
from PySide6.QtCore import QLocale, Qt, QRect, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (QWidget, QLabel, QGridLayout, QSpinBox, QComboBox,
                              QPlainTextEdit, QTableWidget, QTableWidgetItem, QStackedWidget,
                              QAbstractItemView, QSizePolicy, QLineEdit, QStyledItemDelegate)
import autopanele_info as info
import autopanele_istorija as H
import autopanele_moduliai as M
from autopanele_qt_ui import (DISPLAY, MOTION, P, IGNORE, Scroll, Graph, Switch, Elided, Symbol, Tile, Option, HOVER, animate, box, row, frame, explain,
                               explain_text, label, button, check, pick, compact, full, icon as symbol_icon)

from autopanele_qt_istorija import Away, Chase, Collection, Overview, WeekDialog
from autopanele_qt_puosyba import Jewel
from autopanele_qt_zaidimai import Energy, EventShelf, Feed

# Modulių piktogramos (vieno stiliaus, piešiamos pačios programos) ir jų spalvos pagal grupę
SIGNS = {"dvikovos":"swords","konkursas":"crown","prizai":"trophy","dienos_prizai":"gift","dienos_uzduotys":"quest",
         "ladygram":"camera","butas":"house","klubo_sou":"mask","vaikinas":"heart","augintiniai":"paw","masina":"car",
         "mados_taskai":"sparkle","priedai":"bolt","sezonas":"star","renginys":"tent","kortos":"cards","kortu_renginys":"gem",
         "mados_masina":"slot"}
TONES = {key:tone for tone,(_,keys) in zip(("primary","gold","violet","sky"),M.GROUPS) for key in keys}
PRESET_SIGNS = {"taupus":"flower","subalansuotas":"heart","be_ribu":"crown"}
NOISE = re.compile(r"\s*\|\s*šią sesiją.*$|\s*\[[^\]]*\]")


def brief(line):
    """Veiklos sąrašui: be sesijos ir bendrų sumų (jos lieka žurnale)."""
    return NOISE.sub("",line.strip())


def pretty(value):
    """Žaidimo skaičius lietuviškai: 1,914 → 1 914; 10.22m → 10,22 mln."""
    text = str(value).strip()
    m = re.fullmatch(r"(\d[\d.,\s]*)([kmb]?)",text,re.I)
    if not m:
        return text
    number,unit = m[1].strip(),m[2].lower()
    if unit:
        return number.replace(",","").replace(".",",")+{"k":" tūkst.","m":" mln.","b":" mlrd."}[unit]
    digits = re.sub(r"\D","",number)
    return full(int(digits))


def greeting(ap):
    hour = time.localtime().tm_hour
    hello = "Labas rytas" if 5<=hour<11 else "Laba diena" if hour<18 and hour>=11 else "Labas vakaras"
    today = history(ap,1)[-1][1] or {}
    done = []
    for key,forms in (("arena_wins",("pergalė arenoje","pergalės arenoje","pergalių arenoje")),
                      ("quests",("užduotis","užduotys","užduočių"))):
        n = int(today.get(key,0) or 0)
        if n:
            done.append(f"{full(n)} {ap.lt_plural(n,*forms)}")
    return hello+"!","Šiandien jau "+" ir ".join(done) if done else "Robotas pasirūpins, kad diena būtų gera"


def history(ap, n):
    days = dict(ap.stats.get("days") or {})
    try:
        last = date.fromisoformat(ap.stats.get("last_day") or "")
    except (ValueError,TypeError):
        last = date.today()
    dates = [(last-timedelta(days=i)).isoformat() for i in reversed(range(n))]
    return [(d,days.get(d)) for d in dates]


def saving(ap, short=False):
    """„Taupo energiją priedams iki 11:03“, jei arena dabar tyčia nekovoja, kitaip – tuščia."""
    now = (ap.header.get("arena") or {}).get("now")
    targets = ap.arena_targets() if "dvikovos" in ap.ctl.enabled else []
    if now is None or not targets or now>ap.arena_keep():
        return ""
    at,whom = min(targets)
    until = " iki "+time.strftime("%H:%M",time.localtime(at)) if at>time.time() else ""
    if short:
        return "Taupoma"+until
    return "Taupo energiją "+("mašinai" if whom.startswith("mašin") else "priedams")+until


def solid(text):
    """Skaičių tarpai tarp tūkstančių nebeskyla į dvi eilutes."""
    return re.sub(r"(?<=\d) (?=\d{3}\b)","\u00a0",text)


def group(layout, title, scroll, menu, short):
    w = label(layout,title,"section")
    button(menu,short,lambda:scroll.jump(w),"link")


def presets(parent, app, details=False):
    items = row(parent,9 if details else 5)
    for preset in M.PRESETS:
        use,sign = lambda p=preset:app.use_preset(p),PRESET_SIGNS.get(preset["id"],"sparkle")
        if details:
            b = Option(items,preset["name"],solid(preset["desc"]),use,sign)
        else:
            b = button(items," "+preset["name"],use,"small",sign,True)
        explain_text(b,"Rinkinys „"+preset["name"]+"“",preset["desc"])
        app.presets.append((preset["id"],b))


def toggle(layout, app, key):
    switch = Switch(layout,M.MODULES[key][1],lambda on:app.set_module(key,on))
    app.switches.append((key,switch))


def plain(layout, role, count):
    w = QPlainTextEdit()
    w.setObjectName(role)
    w.setReadOnly(True)
    w.setMaximumBlockCount(count)
    w.setMinimumSize(0,0)
    layout.addWidget(w,1)
    return w


def fitting(text, width):
    """Didžiausias šrifto dydis, kuriuo skaičius telpa kortelėje."""
    for size in (21,19,17,15):
        font = QFont(DISPLAY)
        font.setPixelSize(size)
        font.setBold(True)
        if QFontMetrics(font).horizontalAdvance(text)<=width-2:
            break
    return size


class Number(QLabel):
    """Kortelės skaičius: keičiant lango plotį šriftas iškart prisitaiko, o eilutės aukštis lieka toks pat."""
    def __init__(self, layout, tint):
        super().__init__("–")
        self.tint, self.amount = tint, None
        self.flash, self.glow = None, 0.0
        self.setObjectName("value")
        self.setSizePolicy(IGNORE,QSizePolicy.Fixed)
        self.setFixedHeight(30)
        self.size_now = 0
        layout.addWidget(self)

    def fit(self):
        size = fitting(self.text(),self.width())
        if size!=self.size_now:
            self.size_now = size
            self.setStyleSheet(f"font-size:{size}px")

    def show_amount(self, text, amount):
        if self.text()==text and self.amount==amount:
            return
        old, self.amount = self.amount, amount
        self.setText(text)
        self.fit()
        if self.flash:
            self.flash.stop()
            self.flash.deleteLater()
            self.flash = None
            self.light(0.0)
        gained = old is not None and amount is not None and amount>old
        if gained and MOTION["on"] and self.isVisible() and not self.window().isMinimized():
            self.light(1.0)
            self.flash = animate(self,950,self.light,1.0,0.0)

    def light(self, strength):
        self.glow = strength
        self.update()

    def paintEvent(self, event):
        if self.glow>0:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            shade = QColor(P[self.tint])
            shade.setAlpha(round(50*self.glow))
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawRoundedRect(self.rect(),6,6)
            p.end()
        super().paintEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.fit()


class Upcoming(QWidget):
    """Artimiausi darbai laiko juostoje. Pirmasis – su žiedu, kuris tuštėja: pilnas reiškia valandą ar daugiau."""
    FIRST, ROW = 62, 31

    def __init__(self, layout):
        super().__init__()
        self.rows, self.share, self.marker = [], 1.0, None
        self.empty = ""
        self.setMinimumHeight(self.FIRST+2*self.ROW)
        self.setSizePolicy(IGNORE,IGNORE)
        self.setMouseTracking(True)
        self.hover, self.about = None, lambda i:None
        layout.addWidget(self,1)

    def place(self, i):
        """Kur nupiešta i-oji eilutė."""
        return QRect(0,0,self.width(),self.FIRST-6) if i==0 else QRect(0,self.FIRST+(i-1)*self.ROW,self.width(),self.ROW-3)

    def fitting_rows(self):
        return min(len(self.rows),1+max(0,(self.height()-self.FIRST)//self.ROW))

    def mouseMoveEvent(self, e):
        spot = e.position().toPoint()
        i = next((i for i in range(self.fitting_rows()) if self.place(i).contains(spot)),None)
        if i!=self.hover:
            self.hover = i
            if i is None:
                HOVER.unpeek()
            else:
                HOVER.peek(self,self.place(i),self.about(i))
            self.update()

    def leaveEvent(self, e):
        self.hover = None
        HOVER.unpeek()
        self.update()

    def show_rows(self, rows, share=1.0, marker=None, empty="Laukiama grafiko…"):
        """Vykstant darbui ar pauzei vietoj laikmačio rodoma būsenos piktograma."""
        if (rows,share,marker,empty)!=(self.rows,self.share,self.marker,self.empty):
            self.rows,self.share,self.marker,self.empty = rows,share,marker,empty
            self.setAccessibleDescription("; ".join(f"{title} {when}" for _,title,when,_ in rows) or empty)
            if self.hover is not None:
                if self.hover<self.fitting_rows() and self.underMouse():
                    HOVER.peek(self,self.place(self.hover),self.about(self.hover))
                else:
                    self.hover = None
                    HOVER.unpeek()
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        w = self.width()
        if not self.rows:
            p.setPen(QColor(P["muted"]))
            p.drawText(0,0,w,self.ROW,Qt.AlignVCenter,self.empty)
        for i in range(self.fitting_rows()):
            sign,title,when,tone = self.rows[i]
            spot = self.place(i)
            if i==0 or i==self.hover:
                shade = QColor(P[tone])
                shade.setAlpha(30 if i==0 else 18)
                p.setPen(Qt.NoPen)
                p.setBrush(shade)
                p.drawRoundedRect(QRectF(spot),12 if i==0 else 9,12 if i==0 else 9)
            if i==0:
                self.draw_first(p,sign,title,when,tone,spot)
                continue
            top,middle = spot.y(),28
            p.setPen(QPen(QColor(P["faint"]),1.4))                 # laiko juosta tarp piktogramų
            p.drawLine(middle,(self.FIRST-5 if i==1 else top-6),middle,top+3)
            symbol_icon(sign,P[tone]).paint(p,middle-8,top+6,16,16)
            room = p.fontMetrics().horizontalAdvance(when)+10
            p.setPen(QColor(P["muted"]))
            p.drawText(48,top,w-56,spot.height(),Qt.AlignRight|Qt.AlignVCenter,when)
            p.setPen(QColor(P["text"]))
            p.drawText(48,top,w-56-room,spot.height(),Qt.AlignLeft|Qt.AlignVCenter,
                       p.fontMetrics().elidedText(title,Qt.ElideRight,w-56-room))
        p.end()

    def draw_first(self, p, sign, title, when, tone, spot):
        ring = QRectF(9,spot.center().y()-18,38,38)
        if self.marker:
            shade = QColor(P[tone])
            shade.setAlpha(44)
            p.setPen(Qt.NoPen)
            p.setBrush(shade)
            p.drawEllipse(ring)
        else:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(P["track"]),3.4))
            p.drawEllipse(ring)
            p.setPen(QPen(QColor(P[tone]),3.4,Qt.SolidLine,Qt.RoundCap))
            p.drawArc(ring,90*16,round(360*16*max(.02,self.share)))
        symbol_icon(self.marker or sign,P[tone]).paint(p,19,round(ring.center().y())-9,18,18)
        room = spot.width()-68
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(P["text"]))
        p.drawText(58,spot.y()+7,room,21,Qt.AlignLeft|Qt.AlignVCenter,p.fontMetrics().elidedText(title,Qt.ElideRight,room))
        font = QFont(DISPLAY)
        font.setPixelSize(14)
        p.setFont(font)
        p.setPen(QColor(P[tone]))
        p.drawText(58,spot.y()+28,room,20,Qt.AlignLeft|Qt.AlignVCenter,when)
        p.setFont(self.font())


class Dashboard(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        outer = box(self)
        self.away = Away(outer)
        self.chase = Chase(outer)
        header = frame(outer,pad=(0,11,0,10)).parentWidget()
        band = row(header.layout(),0)
        self.cards = {}
        for key,title,metric,tint,sign in [
                ("level","Lygis","earn_exp","violet","star"),("dollars","Doleriai","earn_dollars","gold","coin"),
                ("emeralds","Smaragdai","earn_emerald","ok","gem"),
                ("diamonds","Deimantai","earn_diamonds","sky","diamond"),
                ("arena","Arena",None,"primary","swords"),("bp","Konkursas",None,"violet","crown")]:
            card = frame(band,"cell" if self.cards else "first",pad=(13,0,11,0),stretch=1,gap=3)
            explain(card.parentWidget(),lambda k=key:info.stat(app.ap,k))
            top = row(card,6)
            Jewel(top,sign,tint)
            name = label(top,title,stretch=1)
            value = Number(card,tint)
            cap = Elided(card)
            cap.quiet = True
            card.addSpacing(3)
            chart = Graph(card,tint,32,name="Patirtis" if key=="level" else title) if metric else Energy(card,tint)
            self.cards[key] = name,value,chart,cap,metric
        main = row(outer,11)
        outer.setStretchFactor(main,1)
        left = box()
        main.addLayout(left,1)
        self.scroller = scroll = Scroll(left)
        content = scroll.content
        self.events = EventShelf(content,lambda key:app.navigate("settings",key))
        head = row(content,8)
        label(head," Moduliai","bold",1)
        presets(head,app)
        self.tiles,self.times,self.states,self.rows,self.grids,self.cols = {},{},{},{},[],0
        self.run_buttons = {}
        for title,keys in M.GROUPS:
            card = frame(content,pad=(6,9,6,6),gap=0)
            label(card,title,"group")
            grid = QGridLayout()
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(0)
            card.addLayout(grid)
            widgets = []
            for key in keys:
                icon,name,desc = M.MODULES[key]
                tile = frame(grid,pad=(7,3,8,3),kind=Tile,name="tile")
                widget = tile.parentWidget()
                widget.setFixedHeight(35)
                explain(widget,lambda k=key:self.module_about(k),450)
                widgets.append(widget)
                line = row(tile,5)
                sign = Symbol(line,SIGNS.get(key,"sparkle"),TONES[key],24)
                line.addSpacing(3)
                label(line,name,"module").setFixedWidth(143)
                status = Elided(line)
                status.quiet = True
                when = label(line,"","when")
                when.setFixedWidth(38)
                when.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
                line.addSpacing(2)
                if key in M.FIELDS:
                    gear = button(line,"",lambda m=key:app.navigate("settings",m),"action","gear")
                    gear.setFixedWidth(29)
                    gear.setToolTip("Nustatymai ir ribos")
                else:
                    line.addSpacing(29+line.spacing())   # visų modulių laikai viename stulpelyje
                self.run_buttons[key] = button(line,"",lambda m=key:app.run_module_now(m),"action","play")
                line.addSpacing(2)
                toggle(line,app,key)
                self.tiles[key],self.times[key],self.states[key] = status,when,""
                self.rows[key] = widget,sign
            self.grids.append((grid,widgets))
        # Išplėtus langą sumažėja eilučių skaičius. Qt nukerpa tuometinę
        # slinkties reikšmę, tad išsaugome naudotojo pasirinktą poziciją.
        self.preferred_offset = 0
        bar = scroll.verticalScrollBar()
        bar.actionTriggered.connect(lambda _: self.remember_position(bar.sliderPosition()))
        bar.rangeChanged.connect(self.restore_position)
        bar.valueChanged.connect(lambda value: self.remember_position(value)
                                 if value<bar.maximum() or value>self.preferred_offset else None)
        scroll.resized.connect(self.reflow)
        self.reflow(510)
        right = QWidget()
        right.setFixedWidth(268)
        main.addWidget(right)
        aside = box(right)
        up = frame(aside,stretch=1)
        label(up,"Toliau","bold")
        self.upcoming = Upcoming(up)
        self.upcoming.about = self.upcoming_about
        live = frame(aside,stretch=1)
        self.live = live.parentWidget()
        head = row(live)
        label(head,"Veikla","bold",1)
        button(head,"Visas žurnalas",lambda:app.navigate("log"),"small")
        self.feed = Feed(live)
        self.preview = app.make_preview()
        aside.addWidget(self.preview,1)
        self.preview.hide()

    def module_about(self,key):
        facts = info.module(self.app.ap,key,self.states[key],SIGNS.get(key,""),TONES[key])
        if self.app.bot_done:
            facts.pop("foot",None)   # paleisti iš karto nebegalima
        return facts

    def upcoming_about(self,i):
        key = self.order[i]
        sign,_,when,tone = self.upcoming.rows[i]
        facts = info.upcoming(self.app.ap,key,sign,tone)
        if self.upcoming.marker and (i==0 or not when):
            facts["rows"] = [("Būsena",self.upcoming.rows[0][2])]
        return facts

    def remember_position(self,value):
        self.preferred_offset = value

    def restore_position(self,low,high):
        self.scroller.verticalScrollBar().setValue(min(self.preferred_offset,high))

    def reflow(self,width):
        cols = min(3,max(1,width//470))
        if self.cols == cols:
            return
        self.cols = cols
        for grid,widgets in self.grids:
            for w in widgets:
                grid.removeWidget(w)
            for i in range(4):
                grid.setColumnStretch(i,int(i<cols))
            for i,w in enumerate(widgets):
                grid.addWidget(w,i//cols,i%cols)

    def refresh(self):
        ap = self.app.ap
        stopped = self.app.bot_done
        stats,today = H.frozen(ap.stats),ap.game_day()
        goal = H.chase(stats,today,(ap.state.get("arena_streak") or {}).get("cur",0) or 0)
        self.chase.about = lambda:goal and info.chase(stats,today,goal)
        self.chase.put(goal)
        days = history(ap,14)
        for key,(title,value,graph,cap,metric) in self.cards.items():
            v = ap.header.get(key)
            if metric:
                text = pretty(v) if v is not None else "–"
                amount = ap.short_number(str(v))
                data = [(d,(r or {}).get(metric,0) or 0,"") for d,r in days]
                graph.series(data)
                total = sum(v for _,v,_ in data)
                earned = ("+"+compact(total) if total else "0")+(" XP" if key=="level" else "")
                cap.setText(earned+" per 14 d.",earned+" · 14 d.",earned)
            elif isinstance(v,dict) and v.get("max"):
                amount = v.get("now")
                frac = (amount or 0)/v["max"]
                text = f'{v.get("now")} / {v["max"]}'
                graph.put(amount or 0,v["max"])
                saved = saving(ap,True) if not stopped and key=="arena" and frac<1 else ""
                if saved:
                    cap.setText(saved,"Taupoma")
                else:
                    cap.setText("Pilna" if frac>=1 else "Kaupiasi")
            else:
                text = "–"
                amount = None
                graph.put(0,0)
                cap.setText("")
            value.show_amount(text,amount)
        now = time.time()
        ctl = ap.ctl
        enabled = set(self.app.cfg["enabled"])
        found = re.match(r"vykdoma užduotis „(.+)“",str(ctl.status))
        if ctl.takeover=="request":
            waiting = "Laukiama ryšio" if ap.offline["since"] else "Perimama kontrolė"
        else:
            waiting = "Kai grąžinsi kontrolę" if ctl.takeover else "Po pauzės" if ctl.paused else ""
        working = found[1] if found and found[1] in self.tiles and not waiting and not stopped else None
        for key,status in self.tiles.items():
            tile,sign = self.rows[key]
            tile.set_running(key==working and self.isVisible() and self.app.awake())
            sign.set_tone(TONES[key] if key in enabled else "faint")
            self.run_buttons[key].setEnabled(not stopped)
            self.run_buttons[key].setToolTip("Robotas sustojo" if stopped else "Paleisti dabar")
            if stopped:
                self.states[key] = "Sustojo" if key in enabled else "Išjungtas"
                status.setText(self.states[key])
                self.times[key].clear()
                continue
            ts = ap.schedule.get(key) or 0
            state,short,when = "","",""
            if key not in enabled:
                state = "Išjungtas"
            elif key==working:
                state = "Vyksta dabar"
            elif waiting:
                state = "Laukia, kol baigsi" if ctl.takeover=="active" else "Laukia" if ctl.takeover else "Pristabdyta"
                short = "Laukia" if ctl.takeover else "Pauzė"
            elif key=="dvikovos" and saving(ap):
                state,short = saving(ap),saving(ap,True)
            elif ts<=now+30:
                when = "tuoj"
            else:
                when = time.strftime("%H:%M" if ts-now<72000 else "%m-%d",time.localtime(ts))
            n = sum((days[-1][1] or {}).get(k,0) or 0 for k in M.TODAY[key][0])
            done = f"{full(n)} {M.today_unit(key,n)}" if n and key in enabled else ""
            self.states[key] = state or ("Kitas – "+(info.clock(ts) if ts>now+30 else "tuoj pat"))
            self.times[key].setText(when)
            if state:
                status.setText(state+(", šiandien "+done if done else ""),state,short or state)
            else:
                status.setText("Šiandien "+done if done else "",done,f"{compact(n)} {M.today_unit(key,n)}" if done else "")
        if stopped:
            self.events.put([])      # pasenusios kortelės žadėtų, kad robotas tuoj žais
            self.order = []
            self.upcoming.show_rows([],None,empty="Robotas sustojo")
            return
        self.events.put(M.event_cards(ap))
        schedule = ap.schedule.copy()
        if working:
            schedule[working] = now
        tasks = sorted(((ts,k) for k,ts in schedule.items() if k==working or k in enabled),
                       key=lambda t:(t[1]!=working,t[0]))
        marker = "play" if working else "gamepad" if ctl.takeover else "pause" if ctl.paused else None
        rows,share = [],None
        self.order = [key for _,key in tasks[:12]]
        for i,(ts,key) in enumerate(tasks[:12]):
            left = ts-now
            tone = TONES[key]
            if i==0 and not marker:
                share = min(1.0,max(0.0,math.ceil(left/60)/60))
            if waiting:
                when = waiting if i==0 else ""
                tone = "sky" if ctl.takeover else "gold"
                if i:
                    tone = "muted"
            elif key==working:
                when = "Vyksta dabar"
            elif left<=30:
                when = "tuoj"
            elif i==0 and left<3600:
                clock = time.strftime("%H:%M",time.localtime(ts))
                when = f"{clock} · po {math.ceil(left/60)} min."
            else:
                when = time.strftime("%H:%M" if left<72000 else "%m-%d %H:%M",time.localtime(ts))
            rows.append((SIGNS.get(key,"sparkle"),M.MODULES[key][1],when,tone))
        self.upcoming.show_rows(rows,share,marker)


class Grouped(QStyledItemDelegate):
    """Lentelės skaičiai su tarpais tarp tūkstančių (rikiuojama vis tiek pagal skaičių)."""
    def displayText(self,value,locale):
        return full(value) if isinstance(value,(int,float)) else super().displayText(value,locale)


class Limit(QSpinBox):
    def wheelEvent(self,event):
        event.ignore()


class Choice(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p = QPainter(self)
        symbol_icon("chevron",P["muted"]).paint(p,self.width()-23,(self.height()-14)//2,14,14)
        p.end()

    def wheelEvent(self,event):
        event.ignore()


class Settings(QWidget):
    ABOUT,NAMES = 244,166        # kairėje – kas tai per modulis, dešinėje – jo nustatymų pavadinimai ir valdikliai

    def __init__(self,app):
        super().__init__()
        self.app = app
        self.fields,self.groups,self.cards = {},{},{}
        layout = box(self)
        menu = row(layout,6)
        self.scroller = scroll = Scroll(layout)
        body = scroll.content
        group(body,"Greiti rinkiniai",scroll,menu,"Rinkiniai")
        presets(body,app,True)
        group(body,"Bendra riba",scroll,menu,"Bendra riba")
        fields = self.split(frame(body),"Visiems moduliams","Deimantų robotas niekada neleidžia – nei su ribomis, nei be jų.")[1]
        self.make_fields(fields,M.GLOBAL_FIELDS)
        group(body,"Modulių parinktys",scroll,menu,"Modulių parinktys")
        for _,keys in M.GROUPS:
            for m in keys:
                if m not in M.FIELDS:
                    continue
                icon,title,desc = M.MODULES[m]
                card = frame(body)
                self.cards[m] = card.parentWidget()
                head,right = self.split(card,title,desc,m)
                toggle(head,app,m)
                groupbox = QWidget()
                right.addWidget(groupbox)
                right.addStretch()
                self.groups[m] = groupbox
                fields = box(groupbox)
                self.make_fields(fields,M.FIELDS[m])
                if m=="renginys":
                    self.events = label(fields,wrap=True)
        group(body,"Programa",scroll,menu,"Programa")
        menu.addStretch()
        program = row(frame(body))
        self.theme = button(program,"Šviesi tema",app.toggle_theme,"small",check=True)
        self.browser = button(program,"Slėpti naršyklę",app.toggle_browser,"small")
        self.auto = button(program,"Paleisti kartu su Windows",lambda:app.set_autostart(self.auto.isChecked()),"small",check=True)
        program.addStretch()
        label(program,f"Versija {app.ap.VERSION}")
        button(program,"Tikrinti atnaujinimus",lambda:app.check_updates(True),"small")

    def split(self,card,title,desc,sign=None):
        """Kortelė iš dviejų dalių: kairėje – pavadinimas ir paaiškinimas, dešinėje – valdikliai."""
        line = row(card,18)
        about = QWidget()
        about.setFixedWidth(self.ABOUT)
        line.addWidget(about)
        words = box(about,gap=5)
        head = row(words)
        if sign:
            Symbol(head,SIGNS.get(sign,"sparkle"),TONES[sign])
        label(head,title,"bold",1)
        label(words,desc,wrap=True)
        words.addStretch()
        right = box()
        line.addLayout(right,1)
        return head,right

    def make_fields(self,parent,fields):
        for kind,key,title,options in fields:
            holder = QWidget()
            parent.addWidget(holder)
            line = box(holder,True,8)
            name = label(line,title,"",wrap=True)   # visi valdikliai prasideda viename stulpelyje
            name.setFixedWidth(self.NAMES)
            if kind in ("decks","stats"):
                choices = M.FP_STATS if kind=="stats" else [(i,str(i)) for i in range(1,21)]
                grid = QGridLayout()
                line.addLayout(grid)
                control = {}
                for i,(n,text) in enumerate(choices):
                    b = button(grid,text,lambda k=key:self.edit(k),"small",check=True)
                    columns = 5 if kind=="decks" else 2
                    grid.addWidget(b,i//columns,i%columns)
                    control[n] = b
                line.addStretch()
            else:
                if kind=="int":
                    control = Limit()
                    control.setLocale(QLocale(QLocale.Lithuanian))     # 30 000, ne 30,000
                    control.setRange(0,2147483647)
                    control.setGroupSeparatorShown(True)
                    control.setFixedWidth(108)
                    control.setButtonSymbols(QSpinBox.NoButtons)
                    control.editingFinished.connect(lambda k=key:self.edit(k))
                    line.addWidget(control)
                    label(line,options,stretch=1,wrap=True)
                elif kind=="bool":
                    control = Switch(line,title,lambda on,k=key:self.edit(k))
                    line.addStretch()
                else:
                    control = Choice()
                    for value,name in options:
                        control.addItem(name,value)
                    control.activated.connect(lambda _,k=key:self.edit(k))
                    line.addWidget(control)
                    line.addStretch()
                control.setAccessibleName(title)
            self.fields[key] = kind,holder,control

    def edit(self,key):
        kind,_,w = self.fields[key]
        if kind=="int":
            value = w.value()
        elif kind=="bool":
            value = w.isChecked()
        elif kind=="choice":
            value = w.currentData()
        else:
            value = [n for n,b in w.items() if b.isChecked()]
        cfg = M.read_current(self.app.ap)
        if cfg[key]==value:
            return
        cfg[key] = value
        if key in ("fp_mode","fp_stats") and cfg["fp_mode"]=="asim" and not cfg["fp_stats"]:
            self.app.toast("Pasirink bent vieną mados taškų statą")
        else:
            notes = M.apply(self.app.ap,cfg)
            if notes:
                self.app.ap.log.info("Nustatymai pakeisti: %s",", ".join(notes))
                self.app.toast("Išsaugota: "+notes[0])
        self.app.after_change()

    def refresh(self):
        cfg = self.app.cfg
        active = M.active_events(self.app.ap)
        for m,widget in self.groups.items():
            widget.setVisible(m in cfg["enabled"])
        for key,(kind,holder,w) in self.fields.items():
            visible = True
            if key in M.SHOW_IF:
                other,want = M.SHOW_IF[key]
                visible = cfg[other]==want
            if active is not None and key in M.EVENT_FIELDS:
                visible = visible and M.EVENT_FIELDS[key] in active
            holder.setVisible(visible)
            val = cfg[key]
            if kind=="int":
                if not w.hasFocus() and w.value()!=val:
                    w.setValue(val)
            elif kind=="choice":
                w.setCurrentIndex(w.findData(val))
            elif kind=="bool":
                check(w,val)
            else:
                for n,b in w.items():
                    check(b,n in val)
        self.events.setText(M.event_catalog_text(self.app.ap) or "")
        check(self.theme,self.app.gui.get("theme")=="light")
        check(self.auto,self.app.autostart_on())
        self.browser.setText(self.app.browser_btn.text())


class Stats(QWidget):
    colors = ["gold","ok","sky","primary","violet","primary","gold","ok","sky"]
    metrics = [("earn_dollars","Doleriai","gold",None),("earn_emerald","Smaragdai","ok",None),
               ("arena_wins","Arena","primary","arena"),("bp_wins","Konkursas","violet","bp_compete")]

    def __init__(self,app):
        super().__init__()
        self.app,self.days,self.metric_index = app,30,0
        layout = box(self)
        head = row(layout,6)
        self.views = []
        for i,name,text in ((0,"Apžvalga","Kas įdomiausio nutiko: dienos istorija, dvikovos ir kalendorius"),
                            (4,"Ženkliukai","Visi pelnyti ir dar laukiantys ženkliukai"),
                            (1,"Grafikai","Kiekvienas skaičius diena po dienos"),
                            (2,"Lentelė","Visos dienos lentelėje, galima rikiuoti pagal stulpelį"),
                            (3,"Renginiai","Kiek smaragdų išleista kiekvienam renginiui ir kas gauta")):
            b = button(head,name,lambda v=i:self.select(view=v),"tab",check=True)
            explain_text(b,name,text)
            self.views.append((i,b))
        head.addStretch()
        self.ranges = {n:button(head,f"{n} d.",lambda d=n:self.select(days=d),"small",check=True) for n in (7,30,90)}
        self.week = button(head," Savaitės kortelė",lambda:WeekDialog(app).exec(),"small","gift")
        explain_text(self.week,"Savaitės kortelė","Paveikslėlis su svarbiausiais savaitės skaičiais. Galima nukopijuoti ir nusiųsti draugams")
        self.stack = QStackedWidget()
        layout.addWidget(self.stack,1)
        story = QWidget()
        self.stack.addWidget(story)
        self.overview = Overview(Scroll(box(story)).content,app,lambda:self.select(view=4))
        charts = QWidget()
        self.stack.addWidget(charts)
        body = Scroll(box(charts)).content
        cards = row(body)
        self.values = []
        for i,(_,name,tone,_) in enumerate(self.metrics):
            b,card = pick(cards,name,lambda k=i:self.select(metric=k),("coin","gem","swords","crown")[i],tone)
            explain(b,lambda k=("dollars","emeralds","arena","bp")[i]:info.stat(app.ap,k))
            self.values.append((b,label(card,"–","value"),label(card,wrap=True)))
        feature = frame(body)
        line = row(feature)
        self.title = label(line,"","bold",1)
        self.record = label(line)
        self.trend = Graph(feature,"gold",194,True)
        self.hint = label(feature)
        grid = QGridLayout()
        body.addLayout(grid)
        self.charts = []
        for i,(_,title,_,_) in enumerate(M.CHARTS):
            card = frame(grid)
            grid.addWidget(card.parentWidget(),i//2,i%2)
            label(card,title,"bold")
            self.charts.append((label(card),Graph(card,self.colors[i],120,name=title)))
        self.table = QTableWidget(0,len(M.CHARTS)+1)
        self.table.setHorizontalHeaderLabels(["Diena"]+[v[1] for v in M.CHARTS])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setItemDelegate(Grouped(self.table))
        self.table.verticalHeader().hide()
        self.table.setSortingEnabled(True)
        self.table.sortItems(0,Qt.DescendingOrder)
        self.stack.addWidget(self.table)
        self.events = QTableWidget(0,6)
        self.events.setHorizontalHeaderLabels(["Renginys","Išleista smaragdų","Per 30 d.","Gauta","Smaragdų už vieną","Papildomai gauta"])
        self.events.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.events.setAlternatingRowColors(True)
        self.events.setShowGrid(False)
        self.events.verticalHeader().hide()
        self.events.horizontalHeader().setStretchLastSection(True)
        self.stack.addWidget(self.events)
        badges = QWidget()
        self.stack.addWidget(badges)
        self.collection = Collection(Scroll(box(badges)).content,app)

    def show_events(self):
        rows = self.app.ap.event_profit()
        self.events.setRowCount(len(rows))
        for i,e in enumerate(rows):
            each = "–" if e["each"] is None else f"{e['each']:.1f}".replace(".",",")
            for j,text in enumerate([e["name"],full(e["spent"]),full(e["spent30"]),f"{full(e['got'])} ({e['unit']})",
                                     each,self.app.ap.event_extra_text(e["extra"])]):
                self.events.setItem(i,j,QTableWidgetItem(text))
        self.events.resizeColumnsToContents()

    def select(self,days=None,metric=None,view=None):
        if days:
            self.days = days
        if metric is not None:
            self.metric_index = metric
        if view is not None:
            self.stack.setCurrentIndex(view)
        self.refresh()

    def refresh(self):
        view = self.stack.currentIndex()
        for d,b in self.ranges.items():
            check(b,d==self.days)
        for i,b in self.views:
            check(b,i==view)
        for b in self.ranges.values():      # laikotarpis svarbus tik grafikams ir lentelei
            b.setVisible(view in (1,2))
        self.week.setVisible(view==0)
        if view==0:
            self.overview.refresh()
            return
        if view==4:
            self.collection.refresh()
            return
        if view==3:
            self.show_events()
            return
        rows = history(self.app.ap,self.days)
        if view==2:
            t = self.table
            t.setSortingEnabled(False)
            t.setRowCount(len(rows))
            for i,(day,r) in enumerate(rows):
                t.setItem(i,0,QTableWidgetItem(day))
                for j,(k,*_) in enumerate(M.CHARTS):
                    item = QTableWidgetItem()
                    item.setTextAlignment(Qt.AlignRight|Qt.AlignVCenter)
                    if r is not None:
                        item.setData(Qt.DisplayRole,r.get(k,0) or 0)
                    t.setItem(i,j+1,item)
            t.setSortingEnabled(True)
            t.resizeColumnsToContents()
            return
        def total(k):
            return sum((r or {}).get(k,0) or 0 for _,r in rows)
        def series(k,extra):
            return [(d,(r.get(k,0) or 0) if r is not None else None,
                     "iš "+full(r.get(extra,0)) if r and extra else "") for d,r in rows]
        count = sum(r is not None for _,r in rows)
        for i,((key,_,color,games),(b,value,note)) in enumerate(zip(self.metrics,self.values)):
            check(b,i==self.metric_index)
            amount = total(key)
            played = total(games) if games else 0
            value.setStyleSheet("color:"+P[color])
            if games:
                value.setText(f"{amount/played:.0%}" if played else "–")
                note.setText(f"Pergalių {full(amount)} iš {full(played)}" if played else "Nedalyvauta")
            else:
                value.setText(compact(amount) if count else "–")
                note.setText(f"Vid. {compact(amount/count)} per dieną" if count else "Nėra įrašų")
        key,_,color,extra = self.metrics[self.metric_index]
        self.title.setText(next(name for k,name,*_ in M.CHARTS if k==key)+" per dieną")
        self.trend.color = color
        self.trend.name = self.metrics[self.metric_index][1]
        self.trend.series(series(key,extra))
        self.trend.update()
        day,value,_ = max(self.trend.data,key=lambda v:v[1] or 0)
        self.record.setText(f"★  Rekordas  ·  {day}    {full(value)}" if value else "")
        self.record.setStyleSheet("color:"+P[color])
        self.hint.setText(f"Dienų su įrašais {count} iš {self.days}    ·    Pasirink kortelę viršuje")
        for (key,_,_,extra),(caption,graph) in zip(M.CHARTS,self.charts):
            graph.series(series(key,extra))
            day,val,_ = max(graph.data,key=lambda v:v[1] or 0)
            caption.setText("Iš viso "+compact(total(key))+(f"   ·   ★ {day}   {compact(val)}" if val else ""))


class CommandLine(QLineEdit):
    def __init__(self,app):
        super().__init__()
        self.app = app
        self.returnPressed.connect(app.on_enter)

    def keyPressEvent(self,e):
        if e.key() in (Qt.Key_Up,Qt.Key_Down) and self.echoMode()==QLineEdit.Normal:
            self.app.browse_history(1 if e.key()==Qt.Key_Down else -1)
        else:
            super().keyPressEvent(e)


class Log(QWidget):
    def __init__(self,app):
        super().__init__()
        layout = box(self)
        quick = row(layout,5)
        for text,cmd in [("Būsena","b"),("Statistika","s"),("Ekonomika","e"),
                         ("Dienos","dienos"),("Savaitės","savaite"),("Visos komandos","?")]:
            button(quick,text,lambda c=cmd:app.send(c),"small")
        quick.addStretch()
        app.text = plain(layout,"log",5000)
        cmd = row(layout)
        app.entry = CommandLine(app)
        app.entry.setPlaceholderText("Komanda, pvz. b – būsena, ? – visos")
        cmd.addWidget(app.entry,1)
        button(cmd,"Siųsti",app.on_enter,"primary")

