"""AutoPanelės Qt langas. Roboto gija su langu bendrauja per autopanele_gui.ui."""
import sys
import queue
import getpass
import threading
import time
import traceback
from datetime import date, timedelta
from PySide6.QtCore import Qt, QTimer, QByteArray
from PySide6.QtGui import QIcon, QTextCursor, QTextCharFormat, QTextFormat, QColor
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import (QApplication, QWidget, QStackedWidget, QLineEdit,
                               QMessageBox, QInputDialog, QSizePolicy)
import autopanele_gui as G
import autopanele_info as info
import autopanele_istorija as H
import autopanele_moduliai as M
from autopanele_qt_ui import (P, MOTION, THEMES, theme, box, frame, row, label, button, check, pixmap, refresh_icon,
                              Toast, Celebration, Elided, Graph, HOVER, explain,
                              explain_text)
from autopanele_qt_puosyba import EYE_AT, FACETS, SIDE, TALL, Heroine, draw_jewel  # noqa: F401 (matmenys – ir patikroms)
from autopanele_qt_pages import Dashboard, Settings, Stats, Log, saving, greeting, brief, solid
from autopanele_qt_narsykle import BrowserPage, MiniPreview, IDLE

TONE = QTextFormat.UserProperty   # žurnalo teksto spalvos pavadinimas – pakeitus temą perdažoma pagal jį


AWAY_IDLE = 300   # tiek sekundžių nejudinus pelės ir klaviatūros laikoma, kad prie kompiuterio nieko nėra


def idle_seconds():
    """Kiek laiko nejudinta pelė ir klaviatūra (Windows)."""
    try:
        import ctypes
        class Info(ctypes.Structure):
            _fields_ = [("size",ctypes.c_uint),("tick",ctypes.c_uint)]
        info = Info(ctypes.sizeof(Info),0)
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return (ctypes.windll.kernel32.GetTickCount()-info.tick & 0xFFFFFFFF)/1000
    except Exception:
        pass
    return 0


class Window(QWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner = owner
        self.setObjectName("window")
        self.setMinimumSize(1000,640)

    # Bendra atnaujinimų ir stabdymo logika naudoja šiuos du lango metodus.
    def after(self,ms,callback):
        QTimer.singleShot(ms,callback)

    def state(self):
        return "normal" if self.isVisible() else "withdrawn"

    def closeEvent(self,event):
        if self.owner.quitting:   # programa baigiama – kitaip Qt išėjimą atšauktų ir tektų laukti 20 s
            event.accept()
            return
        event.ignore()
        self.owner.hide()


class App(G.App):
    titles = {"dashboard":"Veikla ir artimiausi darbai","stats":"Uždarbis, pergalės ir dienos rekordai",
              "settings":"Pakeitimai įsigalioja iš karto","log":"Roboto pranešimai ir komandos",
              "browser":"Stebėk robotą arba perimk žaidimą"}

    def __init__(self,test=False):
        self.test = test
        self.out = G.GuiOutput()
        self.inp = G.GuiInput(self.out)
        if not test:
            sys.stdout = sys.stderr = self.out
            sys.stdin = self.inp
            getpass.getpass = G.gui_getpass
        import autopanele as ap
        self.ap = ap
        ap.ctl.ask_dialog = self.ask_dialog
        self.gui = {} if test else G.load_gui_settings()
        self.focus_mode = False
        ap.ctl.embedded = True
        ap.ctl.idle_minutes = self.gui.get("idle_minutes",20)
        if ap.ctl.idle_minutes not in IDLE:
            ap.ctl.idle_minutes = 20
        # Ankstesnė „Slėpti“ komanda slėpė atskirą langą. Nauja peržiūra valdoma nepriklausomai.
        self.gui.setdefault("browser_visible",True)
        self.page = self.tray = self.update_info = self.update_dismissed = None
        self.quitting = self.updating = self.bot_done = self.just_updated = False
        self.history,self.hist_pos = [],0
        self.switches,self.presets = [],[]
        self.last_level = None
        self.seen,self.was_present = self.gui.get("seen"),False      # ką rodė skaičiai, kai langas paskutinį kartą matytas
        self.party,self.party_day = None,None                         # jau atšvęsti dienos rekordai ir ženkliukai
        self.icon_img = G.logo_image(64)
        self.root = root = Window(self)
        root.setWindowIcon(QIcon(pixmap(self.icon_img)))
        root.resize(1120,710)
        if self.gui.get("qt_geometry"):
            root.restoreGeometry(QByteArray.fromHex(self.gui["qt_geometry"].encode()))
        elif self.gui.get("geometry"):
            import re
            match = re.match(r"(\d+)x(\d+)",self.gui["geometry"])
            if match:
                scale = root.devicePixelRatioF()
                root.resize(*(round(int(v)/scale) for v in match.groups()))
        self.gui.setdefault("theme","dark")
        if self.gui["theme"] not in THEMES:
            self.gui["theme"] = "dark"
        P.update(THEMES[self.gui["theme"]])
        self.build()
        theme(root,self.gui["theme"])
        self.navigate(self.gui.get("page") if self.gui.get("page") in self.pages else "dashboard")
        self.timers = []
        for ms,fn in [(40,self.pump),(1000,self.refresh_status)]:
            timer = QTimer(root)
            timer.timeout.connect(fn)
            timer.start(ms)
            self.timers.append(timer)

    def make_preview(self):
        return MiniPreview(self)

    def build(self):
        outer = box(self.root,True,0)
        whole = frame(outer,"side",0,gap=0)
        self.side = whole.parentWidget()
        whole.parentWidget().setFixedWidth(216)
        self.portrait = Heroine(whole,G.APP_NAME)
        self.pill = self.portrait.pill
        side = box(gap=5,pad=(16,13,16,14))
        whole.addLayout(side,1)
        explain(self.portrait,lambda:info.robot(self.ap,self.bot_state()[0],self.bot_state()[2]))
        self.nav = {}
        for key,text,sym in self.PAGES:
            self.nav[key] = button(side,"  "+text,lambda k=key:self.navigate(k),"nav",sym,True)
            explain_text(self.nav[key],text,self.titles[key])
        side.addStretch()
        self.lady = label(side)
        self.theme_btn = button(side,"",self.toggle_theme,"nav","sun")
        self.browser_btn = button(side,"",self.toggle_browser,"nav","eye")
        leave = button(side,"  Išeiti",self.request_quit,"nav","power")
        explain_text(self.theme_btn,"Spalvos","Perjungia šviesią ir tamsią temą")
        explain_text(self.browser_btn,"Žaidimo naršyklė","Atverk žaidimo vaizdą arba paslėpk jį. Perėmusi kontrolę galėsi žaisti pati")
        explain_text(leave,"Išeiti","Visiškai išjungia robotą. Lango kryžiukas jį tik paslepia prie laikrodžio, o darbas tęsiasi")
        main = box(gap=0)
        outer.addLayout(main,1)
        area = box(pad=(21,17,13,10),gap=13)
        main.addLayout(area,1)
        self.top = QWidget()
        area.addWidget(self.top)
        head = box(self.top,True,8)
        titles = box(gap=3)
        head.addLayout(titles,1)
        self.title = label(titles,"","title")
        self.sub = Elided(titles)
        self.pause = button(head," Pauzė",lambda:self.send("p"),symbol="pause")
        self.every = button(head," Patikrinti viską",lambda:self.send("n"),symbol="bolt")
        self.take = button(head," Perimti kontrolę",lambda: self.restart_bot() if self.bot_done else self.toggle_takeover(),
                           "primary","gamepad")
        explain(self.pill,lambda:info.robot(self.ap,self.bot_state()[0],self.bot_state()[2]))
        explain_text(self.pause,"Pauzė","Robotas sustoja ir laukia, kol paspausi „Tęsti“")
        explain_text(self.every,"Patikrinti viską","Iš karto paleidžia visus įjungtus modulius, nelaukiant jų laiko")
        explain(self.take,lambda: {"title":"Paleisti iš naujo","sub":"Iš naujo atvers programą ir prisijungs prie žaidimo."}
                if self.bot_done else {"title":"Perimti kontrolę","sub":"Robotas sustoja ir atidaro žaidimą, kad galėtum žaisti. Grąžinus kontrolę darbas tęsiamas"},500)
        self.banner = label(area,wrap=True)
        self.banner.hide()
        update = frame(area,pad=10)
        self.upd_banner = update.parentWidget()
        self.upd_banner.hide()
        up = row(update)
        self.upd_title = label(up,"","bold",1)
        button(up,"Vėliau",self.dismiss_update,"small")
        self.upd_btn = button(up,"Atnaujinti",self.start_update,"primary")
        self.upd_text = label(update,wrap=True)
        self.stack = QStackedWidget()
        area.addWidget(self.stack,1)
        self.pages = {"dashboard":Dashboard(self),"browser":BrowserPage(self),"stats":Stats(self),
                      "settings":Settings(self),"log":Log(self)}
        for w in self.pages.values():
            self.stack.addWidget(w)
        self.bottom = QWidget()
        main.addWidget(self.bottom)
        foot = box(self.bottom,True,0)
        self.status = label(foot,"","status",1)
        label(foot,"v"+str(self.ap.VERSION),"status")
        self.notice = QTimer(self.root)
        self.notice.setSingleShot(True)
        self.toaster = Toast(self.root)
        self.notice.timeout.connect(self.toaster.leave)
        self.escape = QShortcut("Escape",self.root)
        self.escape.activated.connect(lambda: self.focus_mode and self.toggle_focus())
        self.escape.setEnabled(False)

    def navigate(self,key,focus=None):
        if self.focus_mode and key!="browser":
            self.toggle_focus()
        self.page = self.gui["page"] = key
        self.title.setText(self.nav[key].text().strip())
        self.sub.setText(self.titles[key])
        self.stack.setCurrentWidget(self.pages[key])
        for k,b in self.nav.items():
            check(b,k==key)
        if key=="log":
            self.entry.setFocus()
            self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())
        else:
            self.root.setFocus()
        self.refresh_status()
        if key=="stats":
            self.pages[key].refresh()
        if key=="settings" and focus:
            w = self.pages[key]
            QTimer.singleShot(0,lambda:w.scroller.jump(w.cards[focus]))

    def toast(self,text,color="ok"):
        self.toaster.say(text,color if color in P else "warn")
        self.notice.start(3700)

    def set_symbol(self,b,name):
        if b.property("symbol")!=name:
            b.setProperty("symbol",name)
            refresh_icon(b)

    def awake(self):
        """Ar langas matomas (kitaip judesiai stabdomi)."""
        return self.root.isVisible() and not self.root.isMinimized()

    def celebrate_level(self):
        """Pasiekus naują lygį – konfeti (jei langas paslėptas, palaukiama, kol jį atidarysi)."""
        level = self.ap.header.get("level")
        if not isinstance(level,int) or not self.awake():
            return
        if self.last_level and level>self.last_level:
            self.toast(f"Sveikiname! Pasiektas {level} lygis","gold")
            self.portrait.celebrate()
            if MOTION["on"]:
                Celebration(self.root)
        self.last_level = level

    def present(self):
        """Ar kas nors tikrai žiūri į langą: jis priekyje, o pelė ar klaviatūra neseniai judinta."""
        return self.awake() and self.root.isActiveWindow() and idle_seconds()<AWAY_IDLE

    def look_around(self):
        """Grįžus po bent pusvalandžio – parodoma, ką robotas per tą laiką uždirbo."""
        here,now = self.present(),time.time()
        if here:
            stats = H.frozen(self.ap.stats)
            if not self.was_present:
                news = H.away(stats,self.seen,now)
                if news:
                    self.pages["dashboard"].away.tell(news)
            self.seen = H.snapshot(stats,now)
        elif self.was_present:
            self.save_window()
        self.was_present = here

    def celebrate_records(self):
        """Pagerintas dienos rekordas ar naujas ženkliukas – pranešimas ir (kartą per dieną) konfeti."""
        stats,today = H.frozen(self.ap.stats),self.ap.game_day()
        now = {(today,key):f"Naujas {H.RECORDS[key]} rekordas!" for key in H.broken_today(stats,today)}
        now.update({("badge",bid):"Naujas ženkliukas: "+next((b.name for b in H.BADGES if b.id==bid),bid)
                    for bid,day in stats.get("badges",{}).items() if day})
        if self.party is None:            # ką tik paleista – kas pasiekta anksčiau, nebešvenčiama
            self.party = set(now)
        fresh = [key for key in now if key not in self.party]
        if not fresh or not self.awake():
            return
        self.party.update(fresh)
        self.portrait.celebrate()
        self.toast(now[fresh[0]] if len(fresh)==1 else f"{now[fresh[0]]} Ir dar {len(fresh)-1}","gold")
        if MOTION["on"] and self.party_day!=today:
            self.party_day = today
            Celebration(self.root)

    def toggle_theme(self):
        self.gui["theme"] = "light" if self.gui["theme"]=="dark" else "dark"
        theme(self.root,self.gui["theme"])
        self.recolor_log()
        self.refresh_status()
        if self.page=="stats":
            self.pages["stats"].refresh()
        self.save_window()

    def recolor_log(self):
        """Žurnale jau esantis tekstas perdažomas naujos temos spalvomis."""
        doc = self.text.document()
        parts = []
        block = doc.begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                piece = it.fragment()
                tone = piece.charFormat().property(TONE)
                if tone:
                    parts.append((piece.position(),piece.length(),tone))
                it += 1
            block = block.next()
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        for start,length,tone in parts:
            cursor.setPosition(start)
            cursor.setPosition(start+length,QTextCursor.KeepAnchor)
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(P[tone]))
            cursor.mergeCharFormat(fmt)
        cursor.endEditBlock()

    def bot_state(self):
        """Ką robotas dabar daro: (trumpas tekstas, spalva, paaiškinimas)."""
        ap,ctl = self.ap,self.ap.ctl
        if self.bot_done:
            return "Sustojo","warn","Robotas sustojo – uždaryk programą ir paleisk iš naujo"
        if ctl.takeover=="active":
            return "Valdai tu","sky","Tu valdai žaidimą, robotas laukia"
        if ctl.takeover=="request" and not ap.offline["since"]:
            return "Perimama…","sky","Robotas baigia veiksmą"
        if ctl.closing or ctl.quit:
            return "Baigiama","gold","Robotas baigia darbą"
        if ctl.paused:
            return "Pristabdyta","gold","Paspausk „Tęsti“, kad robotas dirbtų toliau"
        quiet = ap.heartbeat["quiet"]
        if quiet>=90:   # one page may take 30 s to give up, so a shorter silence is normal
            return "Neatsako","warn",(f"Robotas {quiet//60} min. laukia naršyklės. Jei neatsigaus per "
                                      f"{ap.HANG_RESCUE_SEC//60} min., ji bus paleista iš naujo")
        if ap.offline["since"]:
            since = time.strftime("%H:%M",time.localtime(ap.offline["since"]))
            return "Nėra ryšio","warn",f"Nuo {since} nepavyksta prisijungti prie žaidimo, robotas bando toliau"
        if ctl.status in ("paleidžiama","jungiamasi","tikrinamas prisijungimas"):
            return "Jungiamasi","sky","Robotas jungiasi prie žaidimo"
        return "Veikia","ok",saving(ap) or "Robotas dirba pagal grafiką"

    def after_change(self):
        self.refresh_status()

    def set_autostart(self,on):
        if not self.test:
            super().set_autostart(on)
        self.refresh_status()

    def toggle_focus(self):
        if self.page!="browser":
            return
        self.focus_mode = not self.focus_mode
        for w in (self.side,self.top,self.bottom):
            w.setVisible(not self.focus_mode)
        self.escape.setEnabled(self.focus_mode)
        if self.focus_mode:
            self.before_focus = self.root.windowState()
            self.root.showFullScreen()
        else:
            self.root.setWindowState(self.before_focus)
        self.refresh_status()

    def toggle_takeover(self):
        ctl = self.ap.ctl
        if not ctl.takeover and not self.bot_done:
            ctl.external = self.gui.get("play_external",False) or (ctl.can_takeover and not ctl.headless)
            if ctl.external and self.focus_mode:
                self.toggle_focus()
            if not ctl.external and self.gui.get("auto_open",True):
                if not self.test:
                    self.show()
                self.navigate("browser")
        super().toggle_takeover()

    def toggle_browser(self):
        ctl = self.ap.ctl
        if ctl.takeover:
            self.show()
            self.navigate("browser")
            return
        if self.bot_done:
            return
        if self.focus_mode:
            self.toggle_focus()
        show = not self.gui["browser_visible"]
        if not show and ctl.can_takeover and not ctl.headless:
            if not ctl.has_credentials:
                self.toast("Be išsaugoto slaptažodžio naršyklės slėpti negalima","warn")
                return
            self.gui["browser_external"] = False
            self.send("h")
        self.gui["browser_visible"] = show
        if show:
            if not self.test and not self.awake():
                self.show()
            self.navigate("browser")
        self.save_window()
        self.refresh_status()

    def external_browser(self):
        ctl = self.ap.ctl
        if not ctl.can_takeover or self.bot_done or ctl.relaunch:
            return
        if not ctl.headless and not ctl.has_credentials:
            self.toast("Be išsaugoto slaptažodžio naršyklės slėpti negalima","warn")
            return
        if ctl.takeover=="active" and QMessageBox.question(self.root,"Atskirame lange",
                "Žaidimas bus atvertas iš naujo. Neišsaugoti pakeitimai gali dingti. Tęsti?",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        if self.focus_mode:
            self.toggle_focus()
        if ctl.takeover=="active":
            ctl.external = True
            self.toast("Žaidimas bus atvertas iš naujo atskirame lange")
        elif not ctl.takeover:
            self.gui.update(browser_external=ctl.headless,browser_visible=True)
            self.save_window()
            self.send("h")
        self.refresh_status()

    def check_updates(self,manual=False):
        if not self.test:
            super().check_updates(manual)

    def use_preset(self,p):
        if p.get("confirm") and QMessageBox.warning(self.root,p["name"],p["confirm"],
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            self.refresh_status()
            return
        notes = M.apply(self.ap,M.with_preset(M.read_current(self.ap),p))
        if notes:
            self.ap.log.info("Rinkinys %s: %s",p["name"],", ".join(notes))
        self.toast("Pritaikyta: "+p["name"])
        self.after_change()

    def refresh_status(self,reschedule=False):
        ap = self.ap
        ctl = ap.ctl
        self.cfg = M.read_current(ap)
        current = M.matching_preset(self.cfg)
        for key,w in self.switches:
            check(w,key in self.cfg["enabled"])
        for pid,w in self.presets:
            check(w,pid==current)
        active = not self.bot_done and ctl.takeover=="active"
        requested = not self.bot_done and ctl.takeover=="request"
        state,tone,why = self.bot_state()
        self.pill.setText(state)
        self.pill.setToolTip(why)
        style = "color:"+P[tone]
        if self.pill.styleSheet()!=style:
            self.pill.setStyleSheet(style)
        self.root.setWindowTitle(f"{G.APP_NAME} v{ap.VERSION} · Qt"+(" – "+state if active or ctl.paused else ""))
        self.lady.setText("  ♥  "+str(ap.state.get("lady_name") or "") if ap.state.get("lady_name") else "")
        self.pause.setText(" Tęsti" if ctl.paused else " Pauzė")
        self.pause.setVisible(not active and not self.bot_done)
        self.every.setVisible(not active and not self.bot_done)
        self.browser_btn.setVisible(not self.bot_done)
        self.pages["settings"].browser.setVisible(not self.bot_done)
        self.set_symbol(self.pause,"play" if ctl.paused else "pause")
        self.take.setText(" Paleisti iš naujo" if self.bot_done else " Grąžinti robotui" if active else
                          " Atšaukti" if requested else " Perimti kontrolę")
        self.set_symbol(self.take,"play" if self.bot_done else "hand_back" if active else "close" if requested else "gamepad")
        self.set_symbol(self.theme_btn,"sun" if self.gui["theme"]=="dark" else "moon")
        visible = self.gui["browser_visible"]
        self.set_symbol(self.browser_btn,"browser" if ctl.takeover else "eye_off" if visible else "eye")
        self.portrait.show_state(tone,tone=="ok" and "vykdoma" in str(ctl.status) and self.awake())
        if self.page=="dashboard":
            hello,facts = greeting(ap)
            self.title.setText(hello)
            self.sub.setText(facts,facts.removeprefix("Šiandien jau "))
        self.celebrate_level()
        self.celebrate_records()
        self.look_around()
        self.banner.setVisible((active or requested) and not self.focus_mode and not (self.page=="browser" and active))
        self.banner.setText(f"Tu valdai žaidimą. Robotas grįš po {ctl.idle_minutes} min. neveiklumo." if active else
                            "Nėra ryšio – žaidimas atsidarys, kai tik ryšys grįš" if ap.offline["since"] else
                            "Robotas baigia veiksmą ir atidarys žaidimą…")
        self.theme_btn.setText("  Šviesi tema" if self.gui["theme"]=="dark" else "  Tamsi tema")
        self.browser_btn.setText("  Į naršyklę" if ctl.takeover else "  Slėpti naršyklę" if visible else "  Rodyti naršyklę")
        if ctl.browser_note and not self.bot_done:
            if ctl.headless and self.gui.get("browser_external"):
                self.gui["browser_external"] = False
                self.save_window()
            self.toast(ctl.browser_note,"warn")
            ctl.browser_note = ""
        if self.page=="browser":
            if active:
                mins,secs = divmod(int(ctl.takeover_left or ctl.idle_minutes*60),60)
                self.sub.setText(f"Grąžinimas po neveiklumo · {mins}:{secs:02d}")
            else:
                self.sub.setText(self.titles["browser"])
        self.pages["browser"].sync()
        text = self.status_text(ap) if not self.bot_done else "Robotas sustojo. Spausk „Paleisti iš naujo“, kad vėl prisijungtum."
        if state=="Veikia" and saving(ap):
            text = saving(ap)+"   ·   "+text
        self.status.setText(text)
        self.status.setToolTip(text)
        if self.page in ("dashboard","settings") or (self.page=="stats" and int(time.time())%30==0):
            self.pages[self.page].refresh()
        if self.tray and self.tray.title!=state:
            self.tray.title=state

    def append(self,s,tag=None):
        t = self.text
        bar = t.verticalScrollBar()
        follow = bar.value()>=bar.maximum()-2
        cursor = QTextCursor(t.document())
        cursor.movePosition(QTextCursor.End)
        def write(text,tone):
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(P[tone]))
            fmt.setProperty(TONE,tone)
            cursor.insertText(solid(text),fmt)
        for line in s.splitlines(keepends=True):
            stamp = G.TIME_PREFIX.match(line)
            body = line[stamp.end():] if stamp else line
            color = "primary" if tag else "warn" if G.WARN_WORDS.search(body) else "gold" if G.GOLD_WORDS.search(body) else "text"
            if stamp:
                write(stamp[0],"muted")
            write(body,color)
            if stamp and not tag and not body.startswith("Kitas veiksmas"):
                self.pages["dashboard"].feed.add(line[1:6],brief(body),color)
        if follow:
            bar.setValue(bar.maximum())

    def pump(self):
        browser = self.pages["browser"]
        if self.page in ("dashboard","browser"):
            browser.sync(frame_only=True)
        # Žaidžiant vaizdas tikrinamas dažniau, kad mažiau vėluotų. Kitu metu kompiuteris neapkraunamas.
        pace = 15 if browser.view.playing else 40
        if self.timers[0].interval()!=pace:
            self.timers[0].setInterval(pace)
        for _ in range(500):
            try:
                kind,data = G.ui.get_nowait()
            except queue.Empty:
                break
            if kind=="out":
                self.append(data)
            elif kind=="show":
                self.show()
                self.navigate("log")
            elif kind=="secret":
                self.entry.clear()
                self.entry.setEchoMode(QLineEdit.Password if data else QLineEdit.Normal)
            elif kind=="bot_done":
                self.on_bot_done(data)
            elif kind=="call":
                data()

    def on_enter(self):
        line = self.entry.text()
        self.entry.clear()
        secret = self.entry.echoMode()==QLineEdit.Password
        if line.strip() and not secret:
            self.history.append(line)
        self.hist_pos = len(self.history)
        self.send(line,echo="•"*min(12,len(line)) if secret else line)

    def browse_history(self,step):
        self.hist_pos=max(0,min(len(self.history),self.hist_pos+step))
        self.entry.setText(self.history[self.hist_pos] if self.hist_pos<len(self.history) else "")

    def ask_dialog(self,kind,message,default):
        done = threading.Event()
        answer = [False]
        def ask(message=message):
            try:
                self.show()
                title = "Žaidimas klausia"
                if kind=="prompt":
                    text,ok = QInputDialog.getText(self.root,title,message,text=default or "")
                    answer[0] = text if ok else False
                elif kind=="alert":
                    QMessageBox.information(self.root,title,message)
                    answer[0] = True
                else:
                    if kind=="beforeunload":
                        message = "Išeiti iš šio puslapio? Neišsaugoti pakeitimai dings."
                    answer[0] = QMessageBox.question(self.root,title,message)==QMessageBox.Yes
            finally:
                done.set()
        G.ui.put(("call",ask))
        done.wait(900)
        return answer[0]


    def save_window(self):
        if not self.test:
            if self.seen:
                self.gui["seen"] = self.seen
            if not self.focus_mode:
                self.gui["qt_geometry"] = bytes(self.root.saveGeometry().toHex()).decode()
            G.save_gui_settings(self.gui)

    def show(self):
        if self.root.isMinimized():
            self.root.showNormal()
        self.root.show()
        self.root.raise_()
        self.root.activateWindow()

    def hide(self):
        if self.focus_mode:
            self.toggle_focus()
        self.save_window()
        if self.test or self.bot_done:
            self.exit_now()
        elif self.tray is None:
            self.request_quit()
        else:
            self.root.hide()
            if not self.gui.get("told_tray"):      # pirmą kartą paaiškinama, kad robotas neišjungtas
                self.gui["told_tray"] = True
                self.save_window()
                self.tray.notify("Robotas dirba toliau. Langą atidarysi paspaudus piktogramą prie laikrodžio.",G.APP_NAME)

    def request_quit(self,now=False):
        if self.test:
            self.exit_now()
        else:
            super().request_quit(now)

    def on_bot_done(self,code):
        self.bot_done = True
        self.ap.ctl.clear_takeover()
        self.ap.ctl.can_takeover = False
        self.ap.ctl.browser_note = ""
        self.ap.bridge.request("off")
        self.entry.setEnabled(False)
        self.toaster.hide()
        self.inp.feed(None)
        if code==0 and self.ap.ctl.quit:
            self.exit_now()
        else:
            self.show()
            self.navigate("log")

    def exit_now(self):
        if self.quitting:
            return
        self.quitting = True
        self.save_window()
        if not self.test and not self.bot_done:
            try:
                self.ap.save_stats()
                self.ap.save_state()
            except Exception:
                traceback.print_exc()
        if self.tray:
            self.tray.stop()
        QApplication.quit()

    def update_progress(self,button,description=None):
        self.upd_btn.setText(button)
        if description is not None:
            self.upd_text.setText(description)

    def show_update_banner(self):
        info = self.update_info
        visible = bool(info) and (self.updating or self.update_dismissed!=info["version"])
        self.upd_banner.setVisible(visible)
        if visible:
            self.upd_title.setText(f"Yra nauja versija v{info['version']}")
            if not self.updating:
                self.upd_text.setText(G.notes_text(info["notes"]))

    def run(self,hidden=False):
        self.start_tray()
        if not (hidden and self.tray):
            self.root.show()
        if self.just_updated:
            self.toast(f"Atnaujinta į v{self.ap.VERSION}")
        self.schedule_update_check(20)
        self.bot_thread = threading.Thread(target=self.run_bot,name="robotas",daemon=True)
        self.bot_thread.start()
        QApplication.instance().exec()


def preview():
    app = App(test=True)
    ap = app.ap
    ap.save_state = ap.save_stats = lambda:None
    ap.header.update(level=40,dollars="10.22m",emeralds="1,914",diamonds="838",
                     arena=dict(now=3,max=10),bp=dict(now=2,max=10))
    ap.stats["days"] = {(date.today()-timedelta(days=i)).isoformat():
        dict(earn_dollars=10000+(i*1371)%9000,earn_exp=100+i*10,earn_emerald=i,earn_diamonds=i*2,
             clicks=50,arena=50,arena_wins=38,quests=10) for i in range(30)}
    ap.ctl.enabled = list(ap.TASKS)
    ap.ctl.status = "laukiama"
    app.navigate("settings" if "--settings" in sys.argv else "dashboard")
    app.root.show()
    QTimer.singleShot(60000,app.exit_now)
    return app


def self_check():
    """„--patikra“ (žr. paleisti.py): įkeliama viskas, ko robotui ir langui reikia, ir nupiešiamas kiekvienas puslapis."""
    import subprocess
    import pystray._win32  # noqa: F401
    from playwright._impl._driver import compute_driver_executable
    subprocess.run([*compute_driver_executable(),"--version"],check=True,timeout=90,stdin=subprocess.DEVNULL,
                   capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    qt = QApplication.instance() or QApplication([sys.argv[0]])
    qt.setStyle("Fusion")
    app = App(test=True)
    app.ap.save_state = app.ap.save_stats = lambda:None
    for key in app.pages:
        app.navigate(key)
        qt.processEvents()
        if app.root.grab().isNull():
            raise RuntimeError("langas nenupiešiamas: "+key)


def start():
    qt = QApplication([sys.argv[0]])
    qt.setQuitOnLastWindowClosed(False)
    qt.setStyle("Fusion")
    if "--ui-test" in sys.argv:
        demo = preview()
        qt.exec()
    else:
        G.main(App)


if __name__=="__main__":
    start()

