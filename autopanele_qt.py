"""AutoPanelės Qt langas. Roboto gija su langu bendrauja per autopanele_gui.ui."""
import sys
import os
import queue
import getpass
import threading
import time
import traceback
from datetime import date, timedelta
from PySide6.QtCore import Qt, QTimer, QByteArray
from PySide6.QtGui import QIcon, QTextCursor, QTextCharFormat, QColor
from PySide6.QtWidgets import (QApplication, QWidget, QStackedWidget, QLineEdit,
                               QMessageBox, QInputDialog, QSizePolicy)
import autopanele_gui as G
import autopanele_moduliai as M
from autopanele_qt_ui import P, THEMES, theme, box, frame, row, label, button, check, pixmap
from autopanele_qt_pages import Dashboard, Settings, Stats, Log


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
        event.ignore()
        self.owner.hide()


class App(G.App):
    titles = {"dashboard":"Veikla ir artimiausi darbai","stats":"Uždarbis, pergalės ir dienos rekordai",
              "settings":"Pakeitimai įsigalioja iš karto","log":"Roboto pranešimai ir komandos"}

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
        self.page = self.tray = self.update_info = self.update_dismissed = None
        self.quitting = self.updating = self.bot_done = self.just_updated = False
        self.history,self.hist_pos = [],0
        self.switches,self.presets = [],[]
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

    def build(self):
        outer = box(self.root,True,0)
        side = frame(outer,"side",(16,16,16,14),gap=5)
        side.parentWidget().setFixedWidth(216)
        portrait = label(side)
        portrait.setAlignment(Qt.AlignCenter)
        portrait.setPixmap(pixmap(G.logo_image(196)).scaled(84,84,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        label(side,G.APP_NAME,"brand").setAlignment(Qt.AlignCenter)
        label(side,"SuperPanelės robotas · v"+str(self.ap.VERSION)).setAlignment(Qt.AlignCenter)
        side.addSpacing(15)
        self.nav = {}
        for key,text,sym in self.PAGES:
            self.nav[key] = button(side,"  "+text,lambda k=key:self.navigate(k),"nav",sym,True)
        side.addStretch()
        self.lady = label(side)
        self.theme_btn = button(side,"",self.toggle_theme,"nav","sun")
        self.browser_btn = button(side,"",self.toggle_browser,"nav","eye")
        button(side,"  Išeiti",self.request_quit,"nav","power")
        main = box(gap=0)
        outer.addLayout(main,1)
        frame(main,"stripe",0).parentWidget().setFixedHeight(3)
        area = box(pad=(21,16,13,10),gap=13)
        main.addLayout(area,1)
        head = row(area)
        titles = box(gap=3)
        head.addLayout(titles,1)
        self.title = label(titles,"","title")
        self.sub = label(titles)
        self.sub.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.pill = label(head,"","pill")
        self.pause = button(head,"Pauzė",lambda:self.send("p"),symbol="pause")
        button(head,"Patikrinti viską",lambda:self.send("n"),symbol="bolt")
        self.take = button(head,"Perimti kontrolę",self.toggle_takeover,"primary","gamepad")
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
        self.pages = {"dashboard":Dashboard(self),"stats":Stats(self),"settings":Settings(self),"log":Log(self)}
        for w in self.pages.values():
            self.stack.addWidget(w)
        self.status = label(main,"","status")
        self.status.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.notice = QTimer(self.root)
        self.notice.setSingleShot(True)
        self.notice.timeout.connect(self.refresh_status)

    def navigate(self,key,focus=None):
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
        self.status.setText(text)
        self.status.setToolTip(text)
        self.notice.start(3700)

    def toggle_theme(self):
        self.gui["theme"] = "light" if self.gui["theme"]=="dark" else "dark"
        theme(self.root,self.gui["theme"])
        self.refresh_status()
        if self.page=="stats":
            self.pages["stats"].refresh()
        self.save_window()

    def after_change(self):
        self.refresh_status()

    def set_autostart(self,on):
        if not self.test:
            super().set_autostart(on)
        self.refresh_status()

    def toggle_browser(self):
        if not self.test:
            super().toggle_browser()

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
        active = ctl.takeover=="active"
        requested = ctl.takeover=="request"
        state = ("Sustojo" if self.bot_done else "Valdai tu" if active else "Perimama…" if requested
                 else "Pristabdyta" if ctl.paused else "Baigiama" if ctl.closing or ctl.quit else
                 "Jungiamasi" if ctl.status in ("paleidžiama","jungiamasi","tikrinamas prisijungimas") else "Veikia")
        self.pill.setText("●  "+state)
        self.root.setWindowTitle(f"{G.APP_NAME} v{ap.VERSION} · Qt"+(" – "+state if active or ctl.paused else ""))
        self.lady.setText("  ♥  "+str(ap.state.get("lady_name") or "") if ap.state.get("lady_name") else "")
        self.pause.setText("Tęsti" if ctl.paused else "Pauzė")
        self.take.setText("Grąžinti robotui" if active else "Atšaukti" if requested else "Perimti kontrolę")
        self.banner.setVisible(bool(ctl.takeover))
        self.banner.setText("Tu valdai žaidimą. Baigusi spausk „Grąžinti robotui“." if active else "Robotas baigia veiksmą ir atidarys žaidimą…")
        self.theme_btn.setText("  Šviesi tema" if self.gui["theme"]=="dark" else "  Tamsi tema")
        self.browser_btn.setText("  Rodyti naršyklę" if ctl.headless else "  Slėpti naršyklę")
        if not self.notice.isActive():
            text = self.status_text(ap) if not self.bot_done else "Robotas sustojo. Uždaryk langą, kad išeitum."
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
        for line in s.splitlines(keepends=True):
            stamp = G.TIME_PREFIX.match(line)
            body = line[stamp.end():] if stamp else line
            color = "primary" if tag else "warn" if G.WARN_WORDS.search(body) else "gold" if G.GOLD_WORDS.search(body) else "text"
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(P[color]))
            cursor.insertText(line,fmt)
            if stamp and not tag and not body.startswith("Kitas veiksmas"):
                feed = self.pages["dashboard"].feed
                feed.appendPlainText(line[1:6]+"   "+body.strip())
        if follow:
            bar.setValue(bar.maximum())

    def pump(self):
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
            self.gui["qt_geometry"] = bytes(self.root.saveGeometry().toHex()).decode()
            G.save_gui_settings(self.gui)

    def show(self):
        if self.root.isMinimized():
            self.root.showNormal()
        self.root.show()
        self.root.raise_()
        self.root.activateWindow()

    def hide(self):
        self.save_window()
        if self.test or self.bot_done:
            self.exit_now()
        elif self.tray is None:
            self.request_quit()
        else:
            self.root.hide()

    def request_quit(self,now=False):
        if self.test:
            self.exit_now()
        else:
            super().request_quit(now)

    def on_bot_done(self,code):
        self.bot_done = True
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
                self.upd_text.setText(info["notes"][:260])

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


if __name__=="__main__":
    qt = QApplication([sys.argv[0]])
    qt.setQuitOnLastWindowClosed(False)
    qt.setStyle("Fusion")
    if "--ui-test" in sys.argv:
        demo = preview()
        qt.exec()
    else:
        G.main(App)

