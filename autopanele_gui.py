"""
AutoPanelės pagrindas be paties lango: ryšys tarp roboto gijos ir lango, piktograma prie laikrodžio, paleidimas kartu su
Windows, naršyklės parsiuntimas, atnaujinimai ir išėjimas. Patį langą piešia autopanele_qt.App – ji praplečia čia esančią App.

Paleidimas iš Python:   pyw paleisti.py            (be terminalo lango)
.exe surinkimas:        py build_exe.py            (sukuria AutoPanele.exe pagrindiniame aplanke)
"""

import ctypes
import io
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import traceback
import zlib
from pathlib import Path

APP_NAME = "AutoPanelė"
APP_ID = "AutoPanele.Robotas"
FROZEN = getattr(sys, "frozen", False)
from autopanele_keliai import DATA_DIR as APP_DIR, ROOT  # noqa: E402  (duomenys – aplanke „duomenys“)
from autopanele_logo import logo_image
import autopanele_atnaujinimas as upd  # noqa: E402
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
TIME_PREFIX = re.compile(r"^\[\d\d:\d\d:\d\d\] ")

# Su .exe Playwright pagal nutylėjimą ieško naršyklės .exe viduje – liepiam naudoti įprastą aplanką,
# kur ją įdeda „playwright install chromium“ (tas pats, kurį naudoja ir paleidimas per Python).
if os.name == "nt" and "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ms-playwright")

ui = queue.Queue()        # žinutės langui iš kitų gijų: (rūšis, duomenys)


# ----------------------------------------------------------------------------
# Terminalo pakaitalas: print() ir žurnalas – į langą, input() ir getpass() – iš komandų laukelio
# ----------------------------------------------------------------------------
class GuiOutput(io.TextIOBase):
    """sys.stdout / sys.stderr, kurių tekstas rodomas lange."""

    def __init__(self):
        super().__init__()
        self.ends_with_newline = True
        self._lock = threading.Lock()

    @property
    def encoding(self):
        return "utf-8"

    def writable(self):
        return True

    def isatty(self):
        return False

    def fileno(self):
        raise io.UnsupportedOperation("fileno")

    def write(self, s):
        if not s:
            return 0
        with self._lock:
            self.ends_with_newline = s.endswith("\n")
            ui.put(("out", ANSI.sub("", s)))
        return len(s)

    def flush(self):
        pass


class GuiInput(io.TextIOBase):
    """sys.stdin: eilutės, įvestos lango komandų laukelyje."""

    def __init__(self, out):
        super().__init__()
        self.lines = queue.Queue()
        self.out = out
        self.prompt_waiting = False   # robotas kažko klausia (ne įprastas komandų laukimas)

    @property
    def encoding(self):
        return "utf-8"

    def readable(self):
        return True

    def isatty(self):
        return False

    def fileno(self):
        raise io.UnsupportedOperation("fileno")

    def readline(self, size=-1):
        # Jei prieš tai parašytas klausimas be eilutės pabaigos (input("El. paštas: ")), langas parodomas,
        # kad klausimas nepasiliktų nematomas, kai programa sumažinta prie laikrodžio.
        asking = not self.out.ends_with_newline
        if asking:
            self.prompt_waiting = True
            ui.put(("show", None))
        try:
            line = self.lines.get()
        finally:
            self.prompt_waiting = False
        if line is None:
            self.lines.put(None)  # programa baigiama – kitiems skaitytojams irgi EOF
            return ""
        return line + "\n"

    def feed(self, line):
        self.lines.put(line)


def gui_getpass(prompt="Slaptažodis: ", stream=None):
    """getpass be terminalo: laukelis rodo taškelius, o įvestas tekstas į žurnalą nepatenka."""
    ui.put(("secret", True))
    try:
        sys.stdout.write(prompt)
        line = sys.stdin.readline()
    finally:
        ui.put(("secret", False))
    if not line:
        raise EOFError
    return line.rstrip("\n")


# ----------------------------------------------------------------------------
# Piktograma – iš AutoPanelės logotipo
# ----------------------------------------------------------------------------
def save_icon(path):
    logo_image(256).save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


# ----------------------------------------------------------------------------
# Viena programa vienu metu (du robotai su tuo pačiu naršyklės profiliu vienas kitam trukdytų)
# ----------------------------------------------------------------------------
def already_running():
    if os.name != "nt":
        return False
    name = "Local\\AutoPanele-" + format(zlib.crc32(str(ROOT).lower().encode()), "08x")
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    already_running.handle = kernel32.CreateMutexW(None, False, name)  # laikoma, kol programa veikia
    return kernel32.GetLastError() == 183  # ERROR_ALREADY_EXISTS


# ----------------------------------------------------------------------------
# Paleidimas kartu su Windows (įrašas HKCU\...\Run – administratoriaus teisių nereikia)
# ----------------------------------------------------------------------------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "AutoPanele"


def autostart_command():
    """Kaip paleisti šią programą prisijungus prie Windows: iš karto sumažintą prie laikrodžio."""
    if FROZEN:
        return f'"{sys.executable}" --tray'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")   # be terminalo lango
    return f'"{pyw if pyw.exists() else exe}" "{Path(__file__).resolve().with_name("paleisti.py")}" --tray'


def autostart_get():
    if os.name != "nt":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, RUN_VALUE)[0]
    except OSError:
        return None


def autostart_set(on):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, autostart_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_VALUE)
            except FileNotFoundError:
                pass


def autostart_refresh():
    """Jei programa perkelta į kitą aplanką, įjungtas paleidimas nukreipiamas į naują vietą."""
    try:
        current = autostart_get()
        if current and current != autostart_command():
            autostart_set(True)
    except OSError:
        pass


def message_box(text, error=False):
    if os.name == "nt":
        ctypes.windll.user32.MessageBoxW(None, text, APP_NAME, 0x10 if error else 0x40)
    else:
        print(text, file=sys.stderr)


# ----------------------------------------------------------------------------
# Naršyklė: jei Chromium dar neįdiegta (pvz. kitame kompiuteryje), parsiunčiama pačios programos
# ----------------------------------------------------------------------------
def ensure_chromium():
    try:
        from playwright._impl._driver import compute_driver_executable, get_driver_env
        node, cli = compute_driver_executable()
        browsers = json.loads((Path(cli).parent / "browsers.json").read_text(encoding="utf-8"))["browsers"]
        need = {b["name"]: b["revision"] for b in browsers if b["name"] in ("chromium", "chromium-headless-shell")}
        root = Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"])
        missing = [n for n, rev in need.items() if not (root / f"{n.replace('-', '_')}-{rev}").is_dir()]
        if not missing:
            return
        print("Naršyklė Chromium dar neįdiegta – parsiunčiama (~150 MB, vieną kartą, kelios minutės)...")
        env = get_driver_env()
        proc = subprocess.Popen([node, cli, "install", "chromium"], env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True,
                                encoding="utf-8", errors="replace",
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        last = ""
        for line in proc.stdout:
            line = line.strip()
            # progreso juostą rodom tik kas 10 %, kad žurnalas neužsikimštų
            m = re.search(r"(\d+)%", line)
            if m and int(m.group(1)) % 10:
                continue
            if line and line != last:
                print("  " + line)
                last = line
        if proc.wait():
            print("Chromium parsisiųsti nepavyko – patikrink interneto ryšį ir paleisk programą iš naujo.")
        else:
            print("Chromium įdiegta.")
    except Exception as e:
        print(f"Nepavyko patikrinti naršyklės: {e}")


# ----------------------------------------------------------------------------
# Langas
# ----------------------------------------------------------------------------
GUI_FILE = APP_DIR / "autopanele-langas.json"   # lango nustatymai (tema, dydis)
WARN_WORDS = re.compile(r"nepavyko|klaida|negerai|nepasiekiama|sustojo", re.I)
GOLD_WORDS = re.compile(r"\*\*\*|pasiektas|pergal|laimėj", re.I)


def load_gui_settings():
    try:
        data = json.loads(GUI_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_gui_settings(data):
    try:
        GUI_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def notes_text(notes, limit=260):
    """Naujienos atnaujinimo juostai: pirmosios eilutės vienoje eilutėje, nenukertant žodžio."""
    lines = [ln.strip(" -*•") for ln in notes.splitlines() if ln.strip(" -*•#")]
    if not lines:
        return "Atnaujinimas užtruks apie minutę – nustatymai ir statistika lieka."
    text = " · ".join(lines[:4])
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:–·") + "…"


class App:
    """Lango logika, nepriklausanti nuo to, kaip langas nupieštas. Visa kita – autopanele_qt.App."""
    PAGES = [("dashboard", "Pradžia", "grid"), ("browser", "Naršyklė", "browser"), ("stats", "Statistika", "chart"),
             ("settings", "Nustatymai", "sliders"), ("log", "Žurnalas", "terminal")]

    # ----- moduliai -----
    def set_module(self, m, on):
        import autopanele_moduliai as M
        if self.ap is None:
            return
        cfg = M.read_current(self.ap)
        en = set(cfg["enabled"])
        (en.add if on else en.discard)(m)
        cfg["enabled"] = [x for x in M.ALL if x in en]
        notes = M.apply(self.ap, cfg)
        if notes:
            self.ap.log.info("%s", "; ".join(notes).capitalize())
        name = M.MODULES[m][1]
        self.toast(f"{name} – įjungta" if on else f"{name} – išjungta")
        self.after_change()

    def run_module_now(self, m):
        import autopanele_moduliai as M
        ap = self.ap
        if ap is None:
            return
        name = M.MODULES[m][1]
        if m not in (ap.ctl.enabled or []):
            self.toast(f"Pirma įjunk „{name}“", "warn")
            return
        ap.schedule[m] = 0
        self.toast(f"{name} – bus atlikta dabar" + (" (kai baigsi pauzę)" if ap.ctl.paused else ""))
        self.after_change()

    # ----- kontrolės perėmimas -----
    def toggle_takeover(self):
        ap = self.ap
        if ap is None or self.bot_done:
            return
        ctl = ap.ctl
        if ctl.takeover == "active":
            self.give_back()
        elif ctl.takeover == "request":
            ctl.takeover = None
            ctl.external = False
            self.toast("Kontrolės perėmimas atšauktas")
        else:
            ctl.takeover = "request"
            if ap.offline["since"]:
                self.toast("Nėra ryšio – žaidimas atsidarys, kai tik ryšys grįš")
            elif self.page!="browser":
                self.toast("Robotas baigia veiksmą ir atidarys žaidimą naršyklėje…")
        self.refresh_status(reschedule=False)

    def give_back(self):
        ap = self.ap
        if ap is None:
            return
        if ap.ctl.takeover == "active":
            ap.ctl.takeover_end = True
            self.toast("Grąžinama robotui…")
        elif ap.ctl.takeover == "request":
            ap.ctl.takeover = None

    # ----- įvestis -----

    def send(self, line, echo=None):
        if self.bot_done:
            return
        if not self.out.ends_with_newline:   # atsakymas į klausimą – toje pačioje eilutėje
            self.append((echo if echo is not None else line) + "\n", "echo")
            self.out.ends_with_newline = True
        else:
            self.append(f"› {echo if echo is not None else line}\n", "echo")
        self.inp.feed(line)

    # ----- būsena -----

    def status_text(self, ap):
        import autopanele_moduliai as M
        ctl = ap.ctl
        st = str(ctl.status)
        m = re.match(r"vykdoma užduotis „(.+)“", st)
        parts = [f"Dabar: {M.MODULES.get(m.group(1), ('', m.group(1)))[1]}" if m else st.capitalize()]
        enabled = ctl.enabled or ap.state.get("enabled") or []
        upcoming = [(ts, n) for n, ts in ap.schedule.items() if n in enabled and ts]
        if upcoming and not ctl.paused and not ctl.takeover:
            ts, n = min(upcoming)
            when = "dabar" if ts <= time.time() else time.strftime("%H:%M", time.localtime(ts))
            parts.append(f"Kitas: {M.MODULES.get(n, ('', n))[1]} – {when}")
        parts.append(f"Įjungta {len([n for n in enabled if n in ap.TASKS])} iš {len(ap.TASKS)} modulių")
        parts.append("atskiras langas" if not ctl.headless and ctl.can_takeover else
                     "naršyklė programoje" if ap.bridge.mode != "off" else "naršyklė paslėpta")
        return "   ·   ".join(parts)

    # ----- langas ir piktograma -----

    def alert(self, text):
        """Windows pranešimas prie laikrodžio – kai robotui reikia dėmesio (veikia ir be Discord)."""
        try:
            if self.tray is not None:
                self.tray.notify(text[:250], f"{APP_NAME} – reikia dėmesio")
        except Exception:
            traceback.print_exc()

    def start_tray(self):
        try:
            import pystray
        except ImportError:
            print("Piktogramai prie laikrodžio reikia: pip install pystray pillow  (kol kas X uždarys programą)")
            return
        if self.icon_img is None:
            return
        call = lambda f: (lambda icon, item: ui.put(("call", f)))
        paused = lambda item: bool(self.ap and self.ap.ctl.paused)
        hidden = lambda item: not self.gui.get("browser_visible", True)
        taken = lambda item: bool(self.ap and self.ap.ctl.takeover)

        def page(k):
            return lambda: (self.show(), self.navigate(k))
        menu = pystray.Menu(
            pystray.MenuItem("Rodyti langą", call(self.show), default=True),
            pystray.MenuItem("Pradžia", call(page("dashboard"))),
            pystray.MenuItem("Naršyklė", call(page("browser"))),
            pystray.MenuItem("Statistika", call(page("stats"))),
            pystray.MenuItem("Nustatymai", call(page("settings"))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Perimti kontrolę", call(self.toggle_takeover), checked=taken, enabled=lambda _:not self.bot_done),
            pystray.MenuItem("Pauzė", call(lambda: self.send("p")), checked=paused, enabled=lambda _:not self.bot_done),
            pystray.MenuItem("Patikrinti viską dabar", call(lambda: self.send("n")), enabled=lambda _:not self.bot_done),
            pystray.MenuItem("Slėpti naršyklę", call(self.toggle_browser), checked=hidden, enabled=lambda _:not self.bot_done),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda item: f"Atnaujinti į v{self.update_info['version']}" if self.update_info
                             else "Atnaujinti", call(lambda: (self.show(), self.start_update())),
                             visible=lambda item: bool(self.update_info) and not self.updating),
            pystray.MenuItem("Paleisti kartu su Windows", call(lambda: self.set_autostart(not autostart_get())),
                             checked=lambda item: bool(autostart_get())),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Išeiti", call(self.request_quit)),
            pystray.MenuItem("Išeiti iš karto", call(lambda: self.request_quit(now=True))),
        )
        self.tray = pystray.Icon("AutoPanele", self.icon_img, APP_NAME, menu)
        threading.Thread(target=self.tray.run, name="tray", daemon=True).start()

    def autostart_on(self):
        return bool(autostart_get())

    def set_autostart(self, on):
        try:
            autostart_set(on)
        except OSError as e:
            self.toast(f"Nepavyko: {e}", "warn")
            return
        self.toast("AutoPanelė pasileis kartu su Windows" if on else "Nebesileis kartu su Windows")
        if self.tray is not None:
            self.tray.update_menu()

    # ----- atnaujinimai -----
    def schedule_update_check(self, delay_s):
        if upd.enabled():
            self.root.after(int(delay_s * 1000), lambda: self.check_updates(manual=False))

    def check_updates(self, manual=False):
        """Tikrina GitHub foniniame sraute. manual – paspausta „Tikrinti dabar“ (rodomas atsakymas)."""
        if not manual:
            self.schedule_update_check(upd.CHECK_EVERY_H * 3600)
        if not upd.enabled():
            if manual:
                self.toast("Atnaujinimai neįjungti šioje versijoje", "muted")
            return
        version = getattr(self.ap, "VERSION", "0")

        def work():
            try:
                info = upd.check(version)
                err = None
            except Exception as e:
                info, err = None, e
            ui.put(("call", lambda: self.update_checked(info, err, manual)))
        threading.Thread(target=work, name="atnaujinimai", daemon=True).start()

    def update_checked(self, info, err, manual):
        if err is not None:
            if manual:
                self.toast("Nepavyko patikrinti atnaujinimų – gal nėra interneto?", "danger")
            return
        if info is None:
            if manual:
                self.toast(f"Tavo versija naujausia (v{getattr(self.ap, 'VERSION', '?')})")
            return
        first = self.update_info is None or self.update_info["version"] != info["version"]
        self.update_info = info
        if manual:
            self.update_dismissed = None
        self.show_update_banner()
        if first and self.root.state() == "withdrawn" and self.tray is not None:
            try:
                self.tray.notify(f"Yra nauja versija v{info['version']} – atidaryk programą ir spausk "
                                 "„Atnaujinti“.", APP_NAME)
            except Exception:
                pass

    def dismiss_update(self):
        if self.updating or not self.update_info:
            return
        self.update_dismissed = self.update_info["version"]
        self.show_update_banner()
        self.toast("Gerai – priminsiu kitą kartą paleidus programą (arba Nustatymai → Tikrinti atnaujinimus)", "muted")

    def start_update(self):
        info = self.update_info
        if self.updating or not info:
            return
        if not FROZEN and not os.environ.get("AUTOPANELE_UPDATE_API"):
            self.toast("Atnaujinti galima tik .exe versiją", "danger")
            return
        self.updating = True
        self.update_progress("Atsisiunčiama…", "Robotas dirba toliau, kol atsisiunčiama.")

        def progress(frac):
            ui.put(("call", lambda: self.update_progress(f"Atsisiunčiama {int(frac * 100)}%")))

        def work():
            path = None
            try:
                path = upd.download(info, progress)
                ui.put(("call", lambda: self.update_progress("Tikrinama…", "Tikrinama, ar nauja versija šiame "
                                                             "kompiuteryje pasileidžia. Robotas dirba toliau.")))
                upd.self_test(path)
                ui.put(("call", lambda: self.finish_update(path)))
            except Exception as e:
                if path:
                    path.unlink(missing_ok=True)
                msg = str(e) or e.__class__.__name__
                ui.put(("call", lambda: self.update_failed(msg)))
        threading.Thread(target=work, name="atsisiuntimas", daemon=True).start()

    def update_failed(self, msg):
        self.updating = False
        self.update_progress("Bandyti dar kartą", f"Nepavyko atnaujinti: {msg}")
        print(f"Atnaujinimas nepavyko: {msg}")

    def finish_update(self, path):
        self.update_progress("Paleidžiama iš naujo…", "Robotas baigia dabartinį veiksmą ir programa pasileis iš naujo.")
        hidden = self.root.state() == "withdrawn"
        args = [a for a in sys.argv[1:] if a not in ("--headless", "--tray")] + (["--tray"] if hidden else [])
        try:
            upd.install_and_restart(path, args)
        except Exception as e:
            self.update_failed(f"nepavyko pakeisti failo ({e})")
            return
        print(f"Atnaujinama į v{self.update_info['version']} – programa pasileis iš naujo.")
        self.request_quit(now=True)
        self.root.after(30000, self.exit_now)   # jei robotas neužsidarytų – vis tiek išeinama

    def run_bot(self):
        code = 0
        try:
            import autopanele as ap
            self.ap = ap
            ap.ctl.ask_dialog = self.ask_dialog
            ap.ctl.alert = lambda text: ui.put(("call", lambda: self.alert(text)))
            if FROZEN:
                ensure_chromium()
            # Peržiūrai programoje nereikia antro Windows lango.
            if not self.gui.get("browser_external", False) and "--headless" not in sys.argv:
                sys.argv.append("--headless")
            ap.main()
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
            if e.code not in (None, 0) and not isinstance(e.code, int):
                print(e.code)
        except BaseException:
            code = 1
            traceback.print_exc()
        ui.put(("bot_done", code))

    def restart_bot(self):
        """Paleisti visą programą iš naujo, kad neliktų senų gijų ir Playwright objektų."""
        if not self.bot_done or self.quitting:
            return
        args = [sys.executable]
        if not FROZEN:
            args.append(str(Path(__file__).with_name("paleisti.py")))
        args += ["--restart", *(s for s in sys.argv[1:] if s not in ("--headless","--tray","--paused"))]
        if self.ap.ctl.paused:
            args.append("--paused")
        try:
            self.save_window()
            subprocess.Popen(args,env=upd._own_env(),creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        except OSError as e:
            self.toast(f"Nepavyko paleisti iš naujo – {e}","warn")
            return
        self.exit_now()

    def listener_running(self):
        return any("command_listener" in t.name and t.is_alive() for t in threading.enumerate())

    def request_quit(self, now=False):
        if self.bot_done:
            self.exit_now()
            return
        if self.ap is not None and self.ap.ctl.takeover:
            self.ap.ctl.takeover_end = True
            if self.ap.ctl.takeover == "request":
                self.ap.ctl.takeover = None
        if self.listener_running() and not self.inp.prompt_waiting:
            if not now and not (self.ap and self.ap.ctl.closing):
                self.show()   # kad matytųsi „prieš išeinant išnaudojama energija...“
                self.toast("Išeinama – robotas dar išnaudos energiją (spausk „Išeiti“ dar kartą – iš karto)")
            self.send("q !" if now else "q")
            return
        # robotas dar jungiasi arba laukia atsakymo – komandų niekas neskaito
        self.append("Išeinama...\n", "echo")
        if self.ap is not None:
            self.ap.ctl.quit = True
        self.inp.feed(None)
        self.root.after(5000, self.exit_now)


def main(app_class):
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
    after_update = upd.AFTER_UPDATE_FLAG in sys.argv
    if after_update or "--restart" in sys.argv:
        sys.argv.remove(upd.AFTER_UPDATE_FLAG if after_update else "--restart")
        for _ in range(90):   # senoji versija dar užsidaro – palaukiama
            if not already_running():
                break
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(already_running.handle))
            time.sleep(1)
        else:
            message_box("Senoji versija vis dar veikia – uždaryk ją ir paleisk AutoPanele.exe dar kartą.")
            return
        if after_update:
            threading.Thread(target=upd.cleanup_after_update, daemon=True).start()
    elif already_running():
        message_box(f"{APP_NAME} jau veikia.\n\nJos piktograma – pranešimų srityje prie laikrodžio "
                    "(gali reikėti paspausti rodyklę ^).")
        return
    os.chdir(APP_DIR)
    autostart_refresh()
    start_hidden = "--tray" in sys.argv   # paleisti iš karto sumažintą prie laikrodžio
    if start_hidden:
        sys.argv.remove("--tray")
    try:
        app = app_class()
        app.just_updated = after_update
        app.run(start_hidden)
    except Exception:
        message_box("Nepavyko paleisti programos:\n\n" + traceback.format_exc(limit=3), error=True)
