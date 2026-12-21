"""
AutoPanelė su langu ir piktograma pranešimų srityje (prie laikrodžio).

Vietoj terminalo – vienas langas: moduliai su jungikliais ir būsena, statistikos diagramos, nustatymai
(rinkiniai ir išlaidų ribos), žurnalas su komandomis, „Perimti kontrolę“ ir šviesi arba tamsi tema.
Uždarius langą (X) robotas veikia toliau, o jį vėl atidaryti galima paspaudus piktogramą prie laikrodžio.

Paleidimas iš Python:   pyw autopanele_gui.py      (be terminalo lango)
.exe surinkimas:        py build_exe.py            (sukuria AutoPanele.exe šiame aplanke)
"""

import ctypes
import getpass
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
MAX_LINES = 5000          # kiek daugiausiai eilučių laikyti lange (visas žurnalas – autopanele.log)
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
    return f'"{pyw if pyw.exists() else exe}" "{Path(__file__).resolve()}" --tray'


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
        print(f"Naršyklė Chromium dar neįdiegta – parsiunčiama (~150 MB, vieną kartą, kelios minutės)...")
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


class App:
    PAGES = [("dashboard", "Moduliai", "grid"), ("stats", "Statistika", "chart"),
             ("settings", "Nustatymai", "sliders"), ("log", "Žurnalas", "terminal")]

    def __init__(self):
        import tkinter as tk

        self.tk = tk
        self.out = GuiOutput()
        self.inp = GuiInput(self.out)
        sys.stdout = sys.stderr = self.out
        sys.stdin = self.inp
        getpass.getpass = gui_getpass

        self.ap = None
        self.bot_thread = None
        self.bot_done = False
        self.quitting = False
        self.tray = None
        self.told_about_tray = False
        self.history, self.hist_pos = [], 0
        self.gui = load_gui_settings()
        self.page = None
        self.toast_job = None
        self._preset = None
        self.update_info = None        # rastas naujesnis išleidimas
        self.update_dismissed = None   # „Vėliau“ – šios versijos nebesiūlyti iki kito paleidimo
        self.updating = False
        self.just_updated = False      # paleista po atnaujinimo – parodomas pranešimas

        self.root = root = tk.Tk()
        root.withdraw()
        try:
            import autopanele as ap   # įkeliama iš karto, kad nustatymai veiktų dar robotui jungiantis
            self.ap = ap
            ap.ctl.ask_dialog = self.ask_dialog
        except Exception:
            traceback.print_exc()

        import autopanele_ui as U
        import autopanele_puslapiai as P
        self.U, self.P = U, P
        self.th = th = U.Theme(self.gui.get("theme", "dark"), root)
        px = th.px
        root.title(APP_NAME)
        geo = self.fit_geometry(self.gui.get("geometry"))
        root.geometry(geo)
        root.minsize(px(1000), px(640))
        th.paint(root, bg="bg")
        root.protocol("WM_DELETE_WINDOW", self.hide)

        try:
            from PIL import ImageTk
            self.icon_img = logo_image(64)
            self._tk_icon = ImageTk.PhotoImage(self.icon_img)
            self._tk_logo = ImageTk.PhotoImage(logo_image(px(82)))
            root.iconphoto(True, self._tk_icon)
        except Exception:
            self.icon_img = self._tk_logo = None

        self.build()
        if self.gui.get("page") != "settings":
            self.pages["settings"].load()
        self.navigate(self.gui.get("page") if self.gui.get("page") in dict((k, 0) for k, *_ in self.PAGES)
                      else "dashboard")
        root.deiconify()
        root.after(50, self.pump)
        root.after(300, self.refresh_status)

    def fit_geometry(self, geo):
        """Išsaugotas lango dydis, bet ne didesnis už ekraną ir ne už jo ribų."""
        px = self.th.px
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        m = re.match(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$", geo or "")
        w, h = (int(m.group(1)), int(m.group(2))) if m else (px(1260), px(800))
        w, h = max(min(w, sw - px(40)), min(px(1000), sw)), max(min(h, sh - px(90)), min(px(640), sh))
        if not m:
            return f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h - px(48)) // 2)}"
        x = max(0, min(int(m.group(3)), sw - w))
        y = max(0, min(int(m.group(4)), sh - h - px(50)))
        return f"{w}x{h}+{x}+{y}"

    # ----- išdėstymas -----
    def build(self):
        tk, th, U, P, px = self.tk, self.th, self.U, self.P, self.th.px
        root = self.root

        viewport = th.paint(tk.Frame(root), bg="bg")
        viewport.pack(fill="both", expand=True)
        shell = self.shell = th.paint(tk.Frame(viewport), bg="bg")
        self.resize_job = self.repaint_job = None
        if os.name == "nt":
            viewport.bind("<Map>", self.enable_compositing)
        viewport.bind("<Configure>", self.resize_shell)

        # kairė juosta: logotipas, puslapiai, apačioje – tema, naršyklė, išeiti
        side = th.paint(tk.Frame(shell, width=px(216)), bg="sidebar")
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        th.paint(tk.Frame(shell, width=1), bg="border").pack(side="left", fill="y")
        brand = th.paint(tk.Frame(side), bg="sidebar")
        brand.pack(fill="x", padx=px(8), pady=(px(16), px(18)))
        if self._tk_logo:
            portrait = th.paint(tk.Canvas(brand, width=px(184), height=px(96), highlightthickness=0),
                                bg="sidebar")
            portrait.pack()
            portrait.create_image(px(92), px(48), image=self._tk_logo)
            self.portrait = portrait
            self.decorate_logo()
        th.paint(tk.Label(brand, text=APP_NAME, font=th.f["title"]), bg="sidebar", fg="text").pack()
        self.version_lbl = th.paint(tk.Label(brand, text="SuperPanelės robotas", font=th.f["tiny"]),
                                    bg="sidebar", fg="muted")
        self.version_lbl.pack()

        self.nav = {}
        for key, text, icon in self.PAGES:
            b = U.RoundButton(side, th, text, lambda k=key: self.navigate(k), kind="nav", bg="sidebar", icon=icon,
                              width=px(184), anchor="w", padx=14, pady=12)
            b.pack(padx=px(16), pady=px(2), anchor="w")
            self.nav[key] = b

        bottom = th.paint(tk.Frame(side), bg="sidebar")
        bottom.pack(side="bottom", fill="x", pady=(0, px(16)))
        th.paint(tk.Frame(bottom, height=1), bg="border").pack(fill="x", padx=px(24), pady=px(10))
        self.lady_lbl = th.paint(tk.Label(bottom, text="", font=th.f["small"], anchor="w"), bg="sidebar", fg="muted")
        self.lady_lbl.pack(fill="x", padx=px(30), pady=(0, px(8)))
        self.theme_btn = U.RoundButton(bottom, th, "", self.toggle_theme, kind="nav", bg="sidebar",
                                       width=px(184), anchor="w", padx=14, pady=9)
        self.theme_btn.pack(padx=px(16), anchor="w")
        self.browser_btn = U.RoundButton(bottom, th, "", self.toggle_browser, kind="nav", bg="sidebar",
                                         width=px(184), anchor="w", padx=14, pady=9)
        self.browser_btn.pack(padx=px(16), anchor="w")
        U.RoundButton(bottom, th, "Išeiti", self.request_quit, kind="danger", bg="sidebar", icon="power",
                      width=px(184), anchor="w", padx=14, pady=9).pack(padx=px(16), anchor="w")
        self.set_theme_label()

        # turinys
        main = self.main = th.paint(tk.Frame(shell), bg="bg")
        main.pack(side="left", fill="both", expand=True)
        U.GradientBar(main, th).pack(side="top", fill="x")

        top = self.topbar = th.paint(tk.Frame(main), bg="bg")
        top.pack(side="top", fill="x", padx=px(24), pady=(px(16), px(6)))
        titles = th.paint(tk.Frame(top), bg="bg")
        titles.pack(side="left", fill="x", expand=True)
        self.page_title = th.paint(tk.Label(titles, text="", font=th.f["h1"], anchor="w"), bg="bg", fg="text")
        self.page_title.pack(anchor="w")
        self.page_sub = th.paint(tk.Label(titles, text="", font=th.f["small"], anchor="w"), bg="bg", fg="muted")
        self.page_sub.pack(anchor="w")
        titles.bind("<Configure>", lambda e: self.page_sub.configure(wraplength=max(px(140), e.width - 4)))
        self.btn_take = U.RoundButton(top, th, "Perimti kontrolę", self.toggle_takeover, kind="primary",
                                      icon="gamepad")
        self.btn_take.pack(side="right")
        self.btn_all = U.RoundButton(top, th, "Patikrinti viską", lambda: self.send("n"), icon="bolt")
        self.btn_all.pack(side="right", padx=(0, px(8)))
        self.btn_pause = U.RoundButton(top, th, "Pauzė", lambda: self.send("p"), icon="pause")
        self.btn_pause.pack(side="right", padx=(0, px(8)))
        self.pill = U.Pill(top, th, bg="bg")
        self.pill.pack(side="right", padx=(px(6), px(12)))

        # „valdai tu“ juosta (rodoma, kai kontrolė perimta)
        self.banner = U.Card(main, th, fill="banner", border="primary", padx=16, pady=10)
        b = self.banner.inner
        U.RoundButton(b, th, "Grąžinti robotui", self.give_back, kind="primary", bg="banner",
                      icon="play").pack(side="right")
        th.paint(tk.Label(b, text="🎮", font=th.f["icon"]), bg="banner", fg="text").pack(side="left")
        bt = th.paint(tk.Frame(b), bg="banner")
        bt.pack(side="left", padx=(px(10), 0))
        self.banner_title = th.paint(tk.Label(bt, text="", font=th.f["h2"], anchor="w"), bg="banner", fg="text")
        self.banner_title.pack(anchor="w")
        self.banner_text = th.paint(tk.Label(bt, text="", font=th.f["small"], anchor="w"), bg="banner", fg="muted")
        self.banner_text.pack(anchor="w")
        self.banner_shown = False

        # „yra nauja versija“ juosta
        self.upd_banner = U.Card(main, th, fill="banner", border="gold", padx=16, pady=10)
        b = self.upd_banner.inner
        self.upd_later = U.RoundButton(b, th, "Vėliau", self.dismiss_update, bg="banner")
        self.upd_later.pack(side="right")
        self.upd_btn = U.RoundButton(b, th, "Atnaujinti", self.start_update, kind="primary", bg="banner",
                                     icon="bolt")
        self.upd_btn.pack(side="right", padx=(0, px(8)))
        th.paint(tk.Label(b, text="✨", font=th.f["icon"]), bg="banner", fg="text").pack(side="left")
        bt = th.paint(tk.Frame(b), bg="banner")
        bt.pack(side="left", padx=(px(10), 0), fill="x", expand=True)
        self.upd_title = th.paint(tk.Label(bt, text="", font=th.f["h2"], anchor="w"), bg="banner", fg="text")
        self.upd_title.pack(anchor="w")
        self.upd_text = th.paint(tk.Label(bt, text="", font=th.f["small"], anchor="w", justify="left",
                                          wraplength=px(620)), bg="banner", fg="muted")
        self.upd_text.pack(anchor="w", fill="x")
        self.upd_shown = False

        # žaidimo rodikliai su mažomis diagramomis
        self.container = th.paint(tk.Frame(main), bg="bg")
        self.layers = {k: th.paint(tk.Frame(self.container), bg="bg") for k, *_ in self.PAGES}
        self.cards = th.paint(tk.Frame(self.layers["dashboard"]), bg="bg")
        self.cards.pack(fill="x", padx=px(19), pady=(px(6), px(4)))
        self.stat = {}
        specs = [("level", "Lygis", "earn_exp", "patirties"), ("dollars", "Doleriai", "earn_dollars", "dol."),
                 ("emeralds", "Smaragdai", "earn_emerald", "smaragd."),
                 ("diamonds", "Deimantai", "earn_diamonds", "deim."),
                 ("arena", "⚡ Arena", None, None), ("bp", "⚡ Konkursas", None, None)]
        for i, (key, label, skey, unit) in enumerate(specs):
            self.cards.columnconfigure(i, weight=1, uniform="cards")
            card = U.Card(self.cards, th, padx=10, pady=11)
            card.grid(row=0, column=i, sticky="nsew", padx=px(5))
            c = card.inner
            accent = ("violet", "gold", "ok", "sky", "primary", "violet")[i]
            th.paint(tk.Label(c, text=label.upper(), font=th.f["caps"], anchor="w"), bg="surface",
                     fg=accent).pack(fill="x")
            val = th.paint(tk.Label(c, text="–", font=th.f["value"], anchor="w"), bg="surface", fg="text")
            val.pack(fill="x")
            if skey:
                chart = U.BarChart(c, th, height=30, mini=True, unit=unit, color=accent)
                chart.pack(fill="x", pady=(px(4), 0))
                cap = th.paint(tk.Label(c, text="", font=th.f["tiny"], anchor="w"), bg="surface", fg="muted")
                cap.pack(fill="x", pady=(px(3), 0))
                chart.on_hover = lambda i, chart=chart, cap=cap, unit=unit: cap.configure(
                    text=self.chart_caption(chart, i, unit))
                self.stat[key] = {"val": val, "chart": chart, "cap": cap, "skey": skey, "unit": unit}
            else:
                bar = U.Progress(c, th, height=8)
                bar.pack(fill="x", pady=(px(14), 0))
                cap = th.paint(tk.Label(c, text="", font=th.f["tiny"], anchor="w"), bg="surface", fg="muted")
                cap.pack(fill="x", pady=(px(7), 0))
                self.stat[key] = {"val": val, "bar": bar, "cap": cap}

        # būsenos eilutė apačioje
        foot = th.paint(tk.Frame(main), bg="bg")
        foot.pack(side="bottom", fill="x")
        th.paint(tk.Frame(foot, height=1), bg="border").pack(side="top", fill="x")
        self.status = th.paint(tk.Label(foot, text="Paleidžiama...", anchor="w", font=th.f["small"],
                                        padx=px(24), pady=px(7)), bg="bg", fg="muted")
        self.status.pack(fill="x")

        self.container.pack(side="top", fill="both", expand=True)
        self.pages = {
            "dashboard": P.DashboardPage(self.layers["dashboard"], self),
            "stats": P.StatsPage(self.layers["stats"], self),
            "settings": P.SettingsPage(self.layers["settings"], self),
            "log": P.LogPage(self.layers["log"], self),
        }
        for page in self.pages.values():
            page.pack(fill="both", expand=True, pady=(px(4), 0))
        self.container.bind("<Configure>", self.layout_pages)
        for event, step in (("<Tab>", 1), ("<Shift-Tab>", -1)):
            root.bind(event, lambda e, d=step: self.skip_hidden(e.widget, d), add="+")
        self.logp = self.pages["log"]
        self.text, self.entry = self.logp.text, self.logp.entry
        self.entry.bind("<Return>", self.on_enter)
        self.entry.bind("<KP_Enter>", self.on_enter)
        self.entry.bind("<Up>", lambda e: self.browse_history(-1))
        self.entry.bind("<Down>", lambda e: self.browse_history(1))

        self.toast_lbl = th.paint(tk.Label(main, text="", font=th.f["semi_small"], padx=px(14), pady=px(8)),
                                  bg="surface2", fg="ok")
        th.register(self)

    def chart_caption(self, chart, i, unit):
        if i is None or i >= len(chart.data):
            return chart.caption_default if hasattr(chart, "caption_default") else ""
        day, v, _ = chart.data[i]
        return f"{chart.label(day)} · {self.U.compact(v)}"

    # ----- puslapiai -----
    def enable_compositing(self, event=None):
        # Atskiri nepermatomi Windows paviršiai lango turiniui ir kiekvieno
        # slenkamo puslapio vidui. Slenkant Windows gali perkelti visą sritį
        # nekopijuodama gretimų valdiklių pikselių į jos foną.
        user = ctypes.windll.user32
        layered, alpha = 0x00080000, 0x02  # WS_EX_LAYERED, LWA_ALPHA
        bodies = [page.scroll.body for page in self.pages.values() if hasattr(page, "scroll")]
        for widget in [self.shell, *bodies]:
            hwnd = ctypes.c_void_p(widget.winfo_id())
            style = user.GetWindowLongW(hwnd, -20)
            if not style & layered:
                user.SetWindowLongW(hwnd, -20, style | layered)
                if not user.SetLayeredWindowAttributes(hwnd, 0, 255, alpha):
                    user.SetWindowLongW(hwnd, -20, style)
        self.schedule_repaint()

    def schedule_repaint(self):
        if os.name == "nt":
            if self.repaint_job:
                self.root.after_cancel(self.repaint_job)
            self.repaint_job = self.root.after(40, self.finish_resize)

    def resize_shell(self, event):
        # Kol tempiamas kraštas, paliekame paskutinį vientisą išdėstymą.
        def apply():
            self.resize_job = None
            self.shell.place(width=event.width, height=event.height)
            if os.name == "nt":
                self.finish_resize()

        if self.repaint_job:
            self.root.after_cancel(self.repaint_job)
            self.repaint_job = None

        if self.resize_job:
            self.root.after_cancel(self.resize_job)
        if self.shell.winfo_manager():
            self.resize_job = self.root.after(70, apply)
        else:
            apply()

    def finish_resize(self):
        # Palaukiame, kol Tk užbaigs vidinių rėmelių išdėstymą. Atkūrus langą
        # Windows kartais palieka ankstesnio dydžio pikselius net šoninėje juostoje.
        self.root.update_idletasks()
        if self.repaint_job:
            self.root.after_cancel(self.repaint_job)
            self.repaint_job = None
        if self.resize_job or not self.root.winfo_viewable():
            return
        # Vien Windows WM_PAINT nepakanka. Tk turi iš naujo nupiešti ir
        # rėmelių foną tarpuose tarp perkeltų kortelių.
        self.repaint_tree(self.root)
        self.root.update_idletasks()

    def repaint_tree(self, widget):
        if not widget.winfo_viewable():
            return
        if isinstance(widget, self.tk.Frame):
            widget.configure(bg=widget.cget("bg"))
        widget.event_generate("<Expose>", x=0, y=0,
                              width=widget.winfo_width(), height=widget.winfo_height())
        if widget is self.container:
            self.repaint_tree(self.layers[self.page])
        else:
            for child in widget.winfo_children():
                if not isinstance(child, self.tk.Toplevel):
                    self.repaint_tree(child)

    def layout_pages(self, event):
        # Pirmą kartą paruošiame visus puslapius. Toliau dydį keičia tik matomas.
        for key, layer in self.layers.items():
            if key == self.page or not layer.winfo_manager():
                layer.place(width=event.width, height=event.height)
        self.layers[self.page].tkraise()
        self.schedule_repaint()

    def skip_hidden(self, widget, step):
        # Tk laiko ir uždengtus puslapius matomais klaviatūros navigacijai.
        move = "tk_focusNext" if step > 0 else "tk_focusPrev"
        hidden = tuple(str(layer) + "." for key, layer in self.layers.items() if key != self.page)
        target = self.root.tk.call(move, widget)
        if not str(target).startswith(hidden):
            return
        while str(target).startswith(hidden) and str(target) != str(widget):
            target = self.root.tk.call(move, target)
        self.root.tk.call("tk::TabToWindow", target)
        return "break"

    def navigate(self, key, focus=None):
        if key not in self.pages:
            return
        if self.page != key:
            self.page = key
            page = self.pages[key]
            self.page_title.configure(text=page.title)
            self.page_sub.configure(text=page.subtitle)
            for k, b in self.nav.items():
                b.set_kind("nav_active" if k == key else "nav")
            layer = self.layers[key]
            if layer.winfo_manager():
                size = self.container.winfo_width(), self.container.winfo_height()
                if (layer.winfo_width(), layer.winfo_height()) != size:
                    layer.place(width=size[0], height=size[1])
                    self.schedule_repaint()
            layer.tkraise()
            self.gui["page"] = key
            if key == "settings" and not page.apply_job:
                page.load()
            if key in ("stats", "dashboard"):
                page.refresh()
            if key == "log":
                self.text.see("end")
                self.entry.focus_set()
            else:
                self.root.focus_set()
        if focus and key == "settings":
            self.root.after_idle(lambda: self.page == key and self.pages[key].focus_module(focus))

    def open_modules(self):
        self.show()
        self.navigate("settings")

    def toast(self, text, color="ok"):
        th = self.th
        self.toast_lbl.configure(text=("✓  " if color == "ok" else "!  ") + text, fg=th.p[color])
        self.toast_lbl.place(in_=self.main, relx=1.0, rely=1.0, x=-th.px(24), y=-th.px(44), anchor="se")
        self.toast_lbl.lift()
        if self.toast_job:
            self.root.after_cancel(self.toast_job)
        self.toast_job = self.root.after(4500, self.toast_lbl.place_forget)

    # ----- tema -----
    def decorate_logo(self):
        if not self._tk_logo:
            return
        c, px, p = self.portrait, self.th.px, self.th.p
        c.delete("trim")
        for start, color in [(20, "gold"), (200, "primary")]:
            c.create_arc(px(47), px(3), px(137), px(93), start=start, extent=174, style="arc",
                         outline=p[color], width=px(2), tags="trim")
        for x, y, r, color in [(25, 55, 7, "primary"), (36, 41, 3, "gold"),
                               (151, 24, 8, "gold"), (165, 37, 4, "primary")]:
            c.create_polygon(*[px(v) for dx, dy in [(0,-1),(.24,-.24),(1,0),(.24,.24),
                                                     (0,1),(-.24,.24),(-1,0),(-.24,-.24)]
                               for v in (x+r*dx, y+r*dy)], fill=p[color], tags="trim")

    def retheme(self):   # kviečia Theme.switch
        self.decorate_logo()
        self.set_theme_label()
        self._header_sig = None

    def set_theme_label(self):
        dark = self.th.name == "dark"
        self.theme_btn.set(text="Šviesi tema" if dark else "Tamsi tema", icon="sun" if dark else "moon")

    def set_theme(self, name):
        if name != self.th.name:
            self.th.switch(name)
            self.gui["theme"] = self.th.name
            save_gui_settings(self.gui)

    def toggle_theme(self):
        self.set_theme("light" if self.th.name == "dark" else "dark")
        self.pages["settings"].theme_var.set(self.th.name)

    # ----- moduliai -----
    def current_preset(self):
        return self._preset

    def use_preset(self, p):
        from tkinter import messagebox
        import autopanele_moduliai as M
        if self.ap is None:
            return
        if p.get("confirm") and not messagebox.askyesno(p["name"], p["confirm"], parent=self.root, icon="warning"):
            return
        notes = M.apply(self.ap, M.with_preset(M.read_current(self.ap), p))
        if notes:
            self.ap.log.info("Rinkinys „%s“:\n%s", p["name"], "\n".join("    • " + n for n in notes))
        self.toast(f"Pritaikyta: {p['icon']} {p['name']}")
        self.after_change()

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

    def after_change(self):
        self.update_preset()
        for key in ("dashboard", "settings"):
            try:
                self.pages[key].refresh()
            except Exception:
                pass

    def update_preset(self):
        import autopanele_moduliai as M
        try:
            self._preset = M.matching_preset(M.read_current(self.ap)) if self.ap else None
        except Exception:
            self._preset = None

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
            self.toast("Atšaukta – robotas dirba toliau")
        else:
            ctl.takeover = "request"
            self.toast("Robotas baigia veiksmą ir atidarys žaidimą naršyklėje…")
        self.refresh_status(reschedule=False)

    def toggle_browser(self):
        """Rodyti / slėpti roboto naršyklę. Pasirinkimas įsimenamas – kitą kartą paleidus bus taip pat."""
        ap = self.ap
        if ap is None or self.bot_done:
            return
        if ap.ctl.takeover:
            self.toast("Kol valdai tu, naršyklė rodoma – grąžinus robotui ji vėl pasislėps", "warn")
            return
        if ap.ctl.headless is False and not ap.ctl.has_credentials:
            self.toast("Be išsaugoto slaptažodžio naršyklės slėpti negalima", "warn")
            return
        self.gui["browser_hidden"] = not ap.ctl.headless
        save_gui_settings(self.gui)
        self.send("h")

    def give_back(self):
        ap = self.ap
        if ap is None:
            return
        if ap.ctl.takeover == "active":
            ap.ctl.takeover_end = True
            self.toast("Grąžinama robotui…")
        elif ap.ctl.takeover == "request":
            ap.ctl.takeover = None

    def ask_dialog(self, kind, message, default):
        """Naršyklės langelis, kai žaidžia pati žaidėja: kviečiama iš roboto gijos, atsakymo laukia čia."""
        done = threading.Event()
        box = {"r": False}

        def show():
            from tkinter import messagebox, simpledialog
            self.show()
            title = "Žaidimas klausia"
            # Langelis turi atsirasti virš žaidimo naršyklės, ne už jos
            try:
                self.root.attributes("-topmost", True)
                self.root.lift()
                self.root.focus_force()
            except Exception:
                pass
            try:
                if kind == "prompt":
                    r = simpledialog.askstring(title, message, initialvalue=default or "", parent=self.root)
                    box["r"] = r if r is not None else False
                elif kind == "alert":
                    messagebox.showinfo(title, message, parent=self.root)
                    box["r"] = True
                elif kind == "beforeunload":
                    box["r"] = messagebox.askyesno(title, "Išeiti iš šio puslapio? Neišsaugoti pakeitimai dings.",
                                                   parent=self.root)
                else:
                    box["r"] = messagebox.askyesno(title, message, parent=self.root)
            finally:
                try:
                    self.root.attributes("-topmost", False)
                except Exception:
                    pass
                done.set()
        ui.put(("call", show))
        done.wait(15 * 60)
        return box["r"]

    # ----- išvestis -----
    def append(self, s, tag=None):
        t = self.text
        at_bottom = t.yview()[1] >= 0.999
        t.configure(state="normal")
        if tag:
            t.insert("end", s, tag)
        else:
            feed = self.pages["dashboard"]
            for line in s.splitlines(keepends=True):
                start = t.index("end-1c").endswith(".0")
                m = TIME_PREFIX.match(line) if start else None
                body = line[m.end():] if m else line
                if m:
                    t.insert("end", m.group(0), "time")
                kind = "warn" if WARN_WORDS.search(body) else "gold" if GOLD_WORDS.search(body) else None
                t.insert("end", body, kind) if kind else t.insert("end", body)
                if m:
                    feed.add_feed(m.group(0)[1:6], body, kind)
        lines = int(t.index("end-1c").split(".")[0])
        if lines > MAX_LINES:
            t.delete("1.0", f"{lines - MAX_LINES}.0")
        t.configure(state="disabled")
        if at_bottom:
            t.see("end")

    def pump(self):
        try:
            for _ in range(500):
                kind, data = ui.get_nowait()
                if kind == "out":
                    self.append(data)
                elif kind == "show":   # robotas kažko klausia (pvz. el. pašto) – parodomas žurnalas
                    self.show()
                    self.navigate("log")
                    self.entry.focus_set()
                elif kind == "secret":
                    self.entry.configure(show="•" if data else "")
                    self.logp.update_hint()
                elif kind == "bot_done":
                    self.on_bot_done(data)
                elif kind == "call":
                    data()
        except queue.Empty:
            pass
        self.root.after(50, self.pump)

    # ----- įvestis -----
    def on_enter(self, event=None):
        line = self.entry.get()
        self.entry.delete(0, "end")
        secret = self.entry.cget("show") != ""
        if line.strip() and not secret:
            self.history.append(line)
        self.hist_pos = len(self.history)
        self.send(line, echo="•" * min(len(line), 12) if secret else line)
        self.logp.update_hint()
        return "break"

    def browse_history(self, step):
        if not self.history:
            return "break"
        self.hist_pos = max(0, min(len(self.history), self.hist_pos + step))
        self.entry.delete(0, "end")
        if self.hist_pos < len(self.history):
            self.entry.insert(0, self.history[self.hist_pos])
        self.logp.update_hint()
        return "break"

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
    def refresh_status(self, reschedule=True):
        ap = self.ap
        try:
            if ap is not None:
                self.update_status(ap)
        except Exception:
            traceback.print_exc()
        if reschedule:
            self.root.after(1000, self.refresh_status)

    def update_status(self, ap):
        ctl = ap.ctl
        self.update_preset()
        if self.bot_done:
            pill = ("Sustojo", "muted")
        elif ctl.takeover == "active":
            pill = ("Valdai tu", "gold")
        elif ctl.takeover == "request":
            pill = ("Perimama…", "gold")
        elif ctl.paused:
            pill = ("Pristabdyta", "primary")
        elif ctl.closing or ctl.quit:
            pill = ("Baigiama", "warn")
        elif ctl.status in ("paleidžiama", "jungiamasi", "tikrinamas prisijungimas"):
            pill = ("Jungiamasi", "gold")
        else:
            pill = ("Veikia", "ok")
        self.pill.set(*pill)
        name = ap.state.get("lady_name")
        self.version_lbl.configure(text=f"SuperPanelės robotas · v{ap.VERSION}")
        self.lady_lbl.configure(text=f"♥  {name}" if name else "")
        title = f"{APP_NAME} v{ap.VERSION}"
        if ctl.takeover == "active":
            title += " – valdai tu"
        elif ctl.paused:
            title += " – pristabdyta"
        if self.root.title() != title:
            self.root.title(title)
        self.btn_pause.set(text="Tęsti" if ctl.paused else "Pauzė", icon="play" if ctl.paused else "pause",
                           kind="primary" if ctl.paused else "secondary")
        if ctl.takeover == "active":
            self.btn_take.set(text="Grąžinti robotui", icon="play", kind="primary")
        elif ctl.takeover == "request":
            self.btn_take.set(text="Atšaukti", icon="close", kind="secondary")
        else:
            self.btn_take.set(text="Perimti kontrolę", icon="gamepad", kind="primary")
        self.browser_btn.set(text="Rodyti naršyklę" if ctl.headless else "Slėpti naršyklę",
                             icon="eye" if ctl.headless else "eye_off")

        # „valdai tu“ juosta
        want = ctl.takeover in ("request", "active") and not self.bot_done
        if want:
            if ctl.takeover == "active":
                left = int(ctl.takeover_left // 60) + 1
                self.banner_title.configure(text="Valdai tu – robotas sustojęs")
                self.banner_text.configure(text=f"Žaisk naršyklėje. Kai baigsi – uždaryk kortelę arba spausk "
                                                f"„Grąžinti robotui“. Jei nieko nedarysi, robotas tęs pats po "
                                                f"{left} min.")
            else:
                self.banner_title.configure(text="Perimama kontrolė…")
                self.banner_text.configure(text="Robotas baigia dabartinį veiksmą ir atidarys žaidimą naršyklėje.")
        if want != self.banner_shown:
            self.banner_shown = want
            if want:
                self.banner.pack(side="top", fill="x", padx=self.th.px(24), pady=(self.th.px(4), self.th.px(8)),
                                 after=self.topbar)
            else:
                self.banner.pack_forget()

        self.show_header(ap)
        if not self.bot_done:
            self.status.configure(text=self.status_text(ap))
        page = self.pages.get(self.page)
        if self.page == "dashboard":
            page.refresh()
        elif self.page == "stats" and int(time.time()) % 30 == 0:
            page.refresh()
        elif self.page == "settings":
            page.refresh()
        if self.tray is not None:
            tip = f"{APP_NAME} – {pill[0].lower()}"
            if self.tray.title != tip:
                self.tray.title = tip

    def show_header(self, ap):
        P = self.P
        h = ap.header

        def energy(e):
            if isinstance(e, dict) and e.get("max"):
                return f"{e.get('now')} / {e.get('max')}", (e.get("now") or 0) / max(1, e.get("max") or 1)
            return "–", 0
        values = {"level": str(h["level"]) if h.get("level") else "–", "dollars": h.get("dollars") or "–",
                  "emeralds": h.get("emeralds") or "–", "diamonds": h.get("diamonds") or "–"}
        for k, v in values.items():
            s = self.stat[k]
            if s["val"].cget("text") != str(v):
                font = "value" if self.th.f["value"].measure(str(v)) < self.th.px(94) else "h2"
                s["val"].configure(text=str(v), font=self.th.f[font])
        # kas 30 s – mažos diagramos (uždirbta per 14 d.)
        if int(time.time()) % 30 == 0 or not getattr(self, "_charts_done", False):
            self._charts_done = True
            for k in ("level", "dollars", "emeralds", "diamonds"):
                s = self.stat[k]
                data = P.series(ap, s["skey"], 14)
                s["chart"].set_data(data)
                tot = sum(float(v or 0) for _, v, _ in data)
                s["chart"].caption_default = f"+{self.U.compact(tot)} per 14 d." if tot else "per 14 d. – dar nėra"
                if s["chart"].hover is None:
                    s["cap"].configure(text=s["chart"].caption_default)
        for k in ("arena", "bp"):
            txt, frac = energy(h.get(k))
            s = self.stat[k]
            if s["val"].cget("text") != txt:
                s["val"].configure(text=txt)
            s["bar"].set(frac)
            cap = "Pilna" if frac >= 1 else "Kaupiasi" if txt != "–" else ""
            if s["cap"].cget("text") != cap:
                s["cap"].configure(text=cap)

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
        parts.append("naršyklė paslėpta" if ctl.headless else "naršyklė matoma")
        return "   ·   ".join(parts)

    # ----- langas ir piktograma -----
    def show(self):
        self.root.deiconify()
        if self.root.state() == "iconic":
            self.root.state("normal")
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(200, lambda: self.root.attributes("-topmost", False))
        self.root.focus_force()

    def hide(self):
        if self.root.state() == "normal":
            self.gui["geometry"] = self.root.geometry()
        save_gui_settings(self.gui)
        if self.bot_done or self.tray is None:
            self.exit_now()
            return
        self.root.withdraw()
        if not self.told_about_tray:
            self.told_about_tray = True
            try:
                self.tray.notify("Robotas veikia toliau. Langą atidarysi paspaudusi piktogramą prie laikrodžio.",
                                 APP_NAME)
            except Exception:
                pass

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
        hidden = lambda item: bool(self.ap and self.ap.ctl.headless)
        taken = lambda item: bool(self.ap and self.ap.ctl.takeover)

        def page(k):
            return lambda: (self.show(), self.navigate(k))
        menu = pystray.Menu(
            pystray.MenuItem("Rodyti langą", call(self.show), default=True),
            pystray.MenuItem("Moduliai", call(page("dashboard"))),
            pystray.MenuItem("Statistika", call(page("stats"))),
            pystray.MenuItem("Nustatymai", call(page("settings"))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Perimti kontrolę", call(self.toggle_takeover), checked=taken),
            pystray.MenuItem("Pauzė", call(lambda: self.send("p")), checked=paused),
            pystray.MenuItem("Patikrinti viską dabar", call(lambda: self.send("n"))),
            pystray.MenuItem("Slėpti naršyklę", call(self.toggle_browser), checked=hidden),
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
        try:
            self.pages["settings"].autostart_var.set(bool(autostart_get()))
        except Exception:
            pass
        if self.tray is not None:
            self.tray.update_menu()

    # ----- robotas -----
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

    def show_update_banner(self):
        info = self.update_info
        want = bool(info) and (self.updating or self.update_dismissed != info["version"])
        if want:
            self.upd_title.configure(text=f"Yra nauja versija v{info['version']}"
                                          f" (dabar v{getattr(self.ap, 'VERSION', '?')})")
            notes = [ln.strip(" -*•") for ln in info["notes"].splitlines() if ln.strip(" -*•#")]
            text = " · ".join(notes[:4]) if notes else "Atnaujinimas užtruks apie minutę – nustatymai ir statistika lieka."
            if len(text) > 260:
                text = text[:257] + "…"
            if not self.updating:
                self.upd_text.configure(text=text)
        if want != self.upd_shown:
            self.upd_shown = want
            if want:
                self.upd_banner.pack(side="top", fill="x", padx=self.th.px(24), pady=(self.th.px(4), self.th.px(8)),
                                     after=self.topbar)
            else:
                self.upd_banner.pack_forget()

    def dismiss_update(self):
        if self.updating or not self.update_info:
            return
        self.update_dismissed = self.update_info["version"]
        self.show_update_banner()
        self.toast("Gerai – priminsiu kitą kartą paleidus programą (arba Nustatymai → Tikrinti atnaujinimus)", "muted")

    def update_progress(self,button,description=None):
        self.upd_btn.set(text=button)
        if description is not None:
            self.upd_text.configure(text=description)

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
            try:
                path = upd.download(info, progress)
                ui.put(("call", lambda: self.finish_update(path)))
            except Exception as e:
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
            # Naršyklė pagal nutylėjimą paslėpta (be lango); „Rodyti naršyklę“ įsimenama
            if self.gui.get("browser_hidden", True) and "--headless" not in sys.argv:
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

    def on_bot_done(self, code):
        self.bot_done = True
        self.inp.feed(None)
        ctl = self.ap.ctl if self.ap else None
        if code == 0 and (ctl is None or ctl.quit):
            self.exit_now()
            return
        # robotas sustojo pats (klaida ar --once) – langas lieka, kad būtų galima perskaityti kodėl
        self.status.configure(text="Robotas sustojo. Uždaryk langą, kad išeitum (visas žurnalas – autopanele.log).",
                              fg=self.th.p["primary"])
        self.show()
        self.navigate("log")

    def exit_now(self):
        if self.quitting:
            return
        self.quitting = True
        try:
            if self.root.state() == "normal":
                self.gui["geometry"] = self.root.geometry()
            save_gui_settings(self.gui)
        except Exception:
            pass
        try:
            if self.ap is not None and not self.bot_done:
                self.ap.save_stats()
                self.ap.save_state()
        except Exception:
            pass
        try:
            if self.tray is not None:
                self.tray.stop()
        except Exception:
            pass
        try:
            self.root.destroy()
        finally:
            os._exit(0)

    def run(self, start_hidden=False):
        self.start_tray()
        if self.just_updated:
            self.root.after(1500, lambda: self.toast(f"Atnaujinta į v{getattr(self.ap, 'VERSION', '?')} ✨"))
        self.schedule_update_check(20)
        self.bot_thread = threading.Thread(target=self.run_bot, name="robotas", daemon=True)
        self.bot_thread.start()
        if start_hidden and self.tray is not None:
            self.told_about_tray = True
            self.root.withdraw()
        self.root.mainloop()


def main(app_class=App):
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
            if app_class is App:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)  # ryškus tekstas didelės raiškos ekranuose
        except Exception:
            pass
    if "--ui-test" in sys.argv:
        # Izoliuotas lango testas be roboto, naršyklės ir automatinio paleidimo.
        from datetime import date, timedelta
        app = App()
        root = app.root
        app.ap.header.update(level=40, dollars="10.22m", emeralds="1,914", diamonds="838",
                             arena=dict(now=2, max=10), bp=dict(now=5, max=10))
        app.ap.stats["days"] = {
            (date.today() - timedelta(days=i)).isoformat():
            dict(earn_dollars=10000 + (i*1371) % 9000, earn_exp=100+i*10, earn_emerald=i, earn_diamonds=i*2)
            for i in range(30)
        }
        app.ap.ctl.enabled = list(app.ap.TASKS)
        app.navigate("settings" if "--settings" in sys.argv else "dashboard")
        app.refresh_status(False)
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.after(60000, root.destroy)
        root.mainloop()
        return
    after_update = upd.AFTER_UPDATE_FLAG in sys.argv
    if after_update:
        sys.argv.remove(upd.AFTER_UPDATE_FLAG)
        for _ in range(90):   # senoji versija dar užsidaro – palaukiama
            if not already_running():
                break
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(already_running.handle))
            time.sleep(1)
        else:
            message_box("Senoji versija vis dar veikia – uždaryk ją ir paleisk AutoPanele.exe dar kartą.")
            return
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


if __name__ == "__main__":
    main()
