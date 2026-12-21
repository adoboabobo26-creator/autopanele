"""AutoPanelės puslapiai ir duomenų atvaizdavimas Qt lange."""
import time
from datetime import date, timedelta
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QGridLayout, QSpinBox, QComboBox,
                              QPlainTextEdit, QTableWidget, QTableWidgetItem, QStackedWidget,
                              QAbstractItemView, QSizePolicy, QLineEdit)
import autopanele_moduliai as M
from autopanele_qt_ui import (P, IGNORE, Scroll, Graph, Switch, box, row, frame,
                               label, button, check, compact, full)


def history(ap, n):
    days = dict(ap.stats.get("days") or {})
    try:
        last = date.fromisoformat(ap.stats.get("last_day") or "")
    except (ValueError,TypeError):
        last = date.today()
    dates = [(last-timedelta(days=i)).isoformat() for i in reversed(range(n))]
    return [(d,days.get(d)) for d in dates]


def group(layout, title, scroll, menu, short):
    w = label(layout,title.upper(),"section")
    button(menu,short,lambda:scroll.jump(w),"small")


def presets(parent, app, details=False):
    items = row(parent)
    for preset in M.PRESETS:
        layout = frame(items, stretch=1) if details else items
        b = button(layout,preset["icon"]+"  "+preset["name"],lambda p=preset:app.use_preset(p),"small",check=True)
        b.setToolTip(preset["desc"])
        app.presets.append((preset["id"],b))
        if details:
            label(layout,preset["desc"],wrap=True)
    if not details:
        items.addStretch()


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


class Dashboard(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        outer = box(self)
        header = row(outer,9)
        self.cards = {}
        for key,title,metric,tint in [
                ("level","Lygis","earn_exp","violet"),("dollars","Doleriai","earn_dollars","gold"),
                ("emeralds","Smaragdai","earn_emerald","ok"),("diamonds","Deimantai","earn_diamonds","sky"),
                ("arena","⚡ Arena",None,"primary"),("bp","⚡ Konkursas",None,"violet")]:
            card = frame(header,pad=10,stretch=1,gap=5)
            name = label(card,title.upper())
            value = label(card,"–","value")
            value.setSizePolicy(IGNORE,QSizePolicy.Preferred)
            if not metric:
                card.addSpacing(23)
            chart = Graph(card,tint,32 if metric else 9)
            cap = label(card)
            cap.setSizePolicy(IGNORE,QSizePolicy.Preferred)
            self.cards[key] = name,value,chart,cap,metric
        main = row(outer,11)
        outer.setStretch(1,1)
        left = box()
        main.addLayout(left,1)
        menu = row(left,5)
        self.scroller = scroll = Scroll(left)
        content = scroll.content
        group(content,"Greiti rinkiniai",scroll,menu,"Rinkiniai")
        presets(content,app)
        self.tiles,self.grids,self.cols = {},[],0
        for short,(title,keys) in zip(["Arena","Diena","Pažanga","Žaidimai"],M.GROUPS):
            group(content,title,scroll,menu,short)
            grid = QGridLayout()
            grid.setSpacing(10)
            content.addLayout(grid)
            widgets = []
            for key in keys:
                icon,name,desc = M.MODULES[key]
                tile = frame(grid,pad=12)
                widget = tile.parentWidget()
                widgets.append(widget)
                head = row(tile)
                label(head,icon+"  "+name,"bold",1)
                toggle(head,app,key)
                label(tile,desc,wrap=True)
                foot = row(tile,4)
                info = label(foot,"",stretch=1)
                if key in M.FIELDS:
                    button(foot,"",lambda m=key:app.navigate("settings",m),"action","gear").setToolTip("Nustatymai ir ribos")
                button(foot,"",lambda m=key:app.run_module_now(m),"action","play").setToolTip("Paleisti dabar")
                self.tiles[key] = info
            self.grids.append((grid,widgets))
        menu.addStretch()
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
        right.setFixedWidth(280)
        main.addWidget(right)
        aside = box(right)
        up = frame(aside,stretch=1)
        label(up,"Toliau","bold")
        self.upcoming = []
        for i in range(5):
            item = row(up)
            self.upcoming.append((label(item,stretch=1),label(item)))
        up.addStretch()
        live = frame(aside,stretch=1)
        head = row(live)
        label(head,"Veikla","bold",1)
        button(head,"Žurnalas  →",lambda:app.navigate("log"),"small")
        self.feed = plain(live,"feed",60)

    def remember_position(self,value):
        self.preferred_offset = value

    def restore_position(self,low,high):
        self.scroller.verticalScrollBar().setValue(min(self.preferred_offset,high))

    def reflow(self,width):
        cols = min(4,max(1,width//295))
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
        days = history(ap,14)
        for key,(title,value,graph,cap,metric) in self.cards.items():
            v = ap.header.get(key)
            style = "color:"+P[graph.color]+";font-size:11px;font-weight:600"
            if title.styleSheet()!=style:
                title.setStyleSheet(style)
            if metric:
                text = str(v) if v is not None else "–"
                data = [(d,(r or {}).get(metric,0) or 0,"") for d,r in days]
                graph.series(data)
                total = sum(v for _,v,_ in data)
                cap.setText(f"+{compact(total)} per 14 d." if total else "Per 14 d. –")
            elif isinstance(v,dict) and v.get("max"):
                frac = (v.get("now") or 0)/v["max"]
                text = f'{v.get("now")} / {v["max"]}'
                graph.series([("Energija",frac,"")])
                cap.setText("Pilna" if frac>=1 else "Kaupiasi")
            else:
                text = "–"
                graph.series([])
                cap.clear()
            value.setText(text)
            value.setToolTip(text)
            font = "font-size:16px" if len(text)>8 else ""
            if value.styleSheet()!=font:
                value.setStyleSheet(font)
        now = time.time()
        ctl = ap.ctl
        enabled = set(self.app.cfg["enabled"])
        for key,info in self.tiles.items():
            ts = ap.schedule.get(key) or 0
            if key not in enabled:
                text = "Išjungtas"
            elif key in str(ctl.status) and "vykdoma" in str(ctl.status):
                text = "Vyksta dabar"
            elif ctl.takeover or ctl.paused:
                text = "Laukia, kol baigsi" if ctl.takeover else "Pristabdyta"
            elif ts <= now+30:
                text = "Netrukus"
            else:
                lt = time.localtime(ts)
                prefix = "Kitas – " if lt.tm_yday==time.localtime().tm_yday else "Rytoj " if ts-now<172800 else "%m-%d "
                text = time.strftime(prefix+"%H:%M",lt)
            keys,unit = M.TODAY[key]
            n = sum((days[-1][1] or {}).get(k,0) or 0 for k in keys)
            if n and key in enabled:
                text += f"   ·   Šiandien {compact(n)} {unit}"
            info.setText("●  "+text)
            info.setToolTip(text)
        tasks = sorted((ts,k) for k,ts in ap.schedule.copy().items() if ts and k in enabled)
        for i,(name,when) in enumerate(self.upcoming):
            if i>=len(tasks):
                name.setText("Laukiama grafiko…" if not i else "")
                when.clear()
            else:
                ts,key = tasks[i]
                icon,title,_ = M.MODULES[key]
                name.setText(icon+"  "+title)
                when.setText("dabar" if ts<=now+30 else time.strftime("%H:%M" if ts-now<72000 else "%m-%d %H:%M",time.localtime(ts)))


class Limit(QSpinBox):
    def wheelEvent(self,event):
        event.ignore()


class Choice(QComboBox):
    def wheelEvent(self,event):
        event.ignore()


class Settings(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app = app
        self.fields,self.groups,self.cards = {},{},{}
        layout = box(self)
        menu = row(layout)
        self.scroller = scroll = Scroll(layout)
        body = scroll.content
        group(body,"Greiti rinkiniai",scroll,menu,"Rinkiniai")
        presets(body,app,True)
        group(body,"Bendros ribos",scroll,menu,"Bendros ribos")
        general = frame(body)
        self.make_fields(general,M.GLOBAL_FIELDS)
        label(general,"Deimantų robotas niekada neleidžia – nei su ribomis, nei be jų.")
        group(body,"Modulių parinktys",scroll,menu,"Modulių parinktys")
        for _,keys in M.GROUPS:
            for m in keys:
                if m not in M.FIELDS:
                    continue
                icon,title,desc = M.MODULES[m]
                card = frame(body)
                self.cards[m] = card.parentWidget()
                head = row(card)
                label(head,icon+"  "+title,"bold",1)
                toggle(head,app,m)
                label(card,desc,wrap=True)
                groupbox = QWidget()
                card.addWidget(groupbox)
                self.groups[m] = groupbox
                fields = box(groupbox)
                self.make_fields(fields,M.FIELDS[m])
                if m=="renginys":
                    self.events = label(fields,wrap=True)
        group(body,"Programa",scroll,menu,"Programa")
        menu.addStretch()
        program = frame(body)
        actions = row(program)
        self.theme = button(actions,"Šviesi tema",app.toggle_theme,"small",check=True)
        self.browser = button(actions,"Slėpti naršyklę",app.toggle_browser,"small")
        self.auto = button(actions,"Paleisti kartu su Windows",lambda:app.set_autostart(self.auto.isChecked()),"small",check=True)
        actions.addStretch()
        version = row(program)
        label(version,f"AutoPanelė v{app.ap.VERSION}","bold",1)
        button(version,"Tikrinti atnaujinimus",lambda:app.check_updates(True))
        label(program,"Perėmus kontrolę robotas sustoja ir atidaro žaidimą. Grąžinus kontrolę darbas tęsiamas.",wrap=True)

    def make_fields(self,parent,fields):
        for kind,key,title,options in fields:
            holder = QWidget()
            parent.addWidget(holder)
            line = box(holder,True,7)
            if kind in ("decks","stats"):
                label(line,title)
                choices = M.FP_STATS if kind=="stats" else [(i,str(i)) for i in range(1,21)]
                grid = QGridLayout()
                line.addLayout(grid)
                control = {}
                for i,(n,text) in enumerate(choices):
                    b = button(grid,text,lambda k=key:self.edit(k),"small",check=True)
                    columns = 10 if kind=="decks" else 3
                    grid.addWidget(b,i//columns,i%columns)
                    control[n] = b
            else:
                label(line,title,"",1).setMinimumWidth(178)
                if kind=="int":
                    control = Limit()
                    control.setRange(0,2147483647)
                    control.setGroupSeparatorShown(True)
                    control.setFixedWidth(126)
                    control.setButtonSymbols(QSpinBox.NoButtons)
                    control.editingFinished.connect(lambda k=key:self.edit(k))
                    line.addWidget(control)
                    label(line,options,stretch=2,wrap=True)
                elif kind=="bool":
                    control = Switch(line,title,lambda on,k=key:self.edit(k))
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
        head = row(layout)
        self.ranges = {n:button(head,f"{n} d.",lambda d=n:self.select(days=d),"small",check=True) for n in (7,30,90)}
        head.addStretch()
        self.views = [button(head,t,lambda v=i:self.select(view=v),"small",check=True)
                      for i,t in enumerate(("Apžvalga","Grafikai","Lentelė","Renginiai"))]
        self.stack = QStackedWidget()
        layout.addWidget(self.stack,1)
        overview = QWidget()
        self.stack.addWidget(overview)
        body = Scroll(box(overview)).content
        cards = row(body)
        self.values = []
        for i,(_,name,_,_) in enumerate(self.metrics):
            card = frame(cards,pad=10,stretch=1)
            b = button(card,name,lambda k=i:self.select(metric=k),"small",check=True)
            self.values.append((b,label(card,"–","value"),label(card,wrap=True)))
        feature = frame(body)
        line = row(feature)
        self.title = label(line,"","bold",1)
        self.record = label(line)
        self.trend = Graph(feature,"gold",194,True)
        self.hint = label(feature)
        awards = row(body)
        self.awards = []
        for name in ("Ilgiausia veiklos serija","Įvykdyta užduočių","Surinkta patirties"):
            card = frame(awards,stretch=1)
            label(card,name,wrap=True)
            self.awards.append(label(card,"–","bold"))
        charts = QWidget()
        self.stack.addWidget(charts)
        grid = QGridLayout()
        Scroll(box(charts)).content.addLayout(grid)
        self.charts = []
        for i,(_,title,_,_) in enumerate(M.CHARTS):
            card = frame(grid)
            grid.addWidget(card.parentWidget(),i//2,i%2)
            label(card,title,"bold")
            self.charts.append((label(card),Graph(card,self.colors[i],120)))
        self.table = QTableWidget(0,len(M.CHARTS)+1)
        self.table.setHorizontalHeaderLabels(["Diena"]+[v[1] for v in M.CHARTS])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().hide()
        self.table.setSortingEnabled(True)
        self.table.sortItems(0,Qt.DescendingOrder)
        self.stack.addWidget(self.table)
        self.events = QTableWidget(0,6)
        self.events.setHorizontalHeaderLabels(["Renginys","Išleista smaragdų","Per 30 d.","Gauta","Smaragdų už vieną","Papildomai gauta"])
        self.events.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.events.setAlternatingRowColors(True)
        self.events.verticalHeader().hide()
        self.stack.addWidget(self.events)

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
        for i,b in enumerate(self.views):
            check(b,i==view)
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
        if view==1:
            for (key,_,_,extra),(caption,graph) in zip(M.CHARTS,self.charts):
                graph.series(series(key,extra))
                day,val,_ = max(graph.data,key=lambda v:v[1] or 0)
                caption.setText("Iš viso "+compact(total(key))+(f"   ·   ★ {day}   {compact(val)}" if val else ""))
            return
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
        self.trend.series(series(key,extra))
        self.trend.update()
        day,value,_ = max(self.trend.data,key=lambda v:v[1] or 0)
        self.record.setText(f"★  Rekordas  ·  {day}    {full(value)}" if value else "")
        self.record.setStyleSheet("color:"+P[color])
        self.hint.setText(f"Dienų su įrašais {count} iš {self.days}    ·    Pasirink kortelę viršuje")
        longest = streak = 0
        for _,r in rows:
            streak = streak+1 if r and r.get("clicks") else 0
            longest = max(longest,streak)
        for w,v in zip(self.awards,[f"{longest} d.",full(total("quests")),full(total("earn_exp"))]):
            w.setText(v if count else "–")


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

