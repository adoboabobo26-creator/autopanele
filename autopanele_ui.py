"""
AutoPanelės lango išvaizda: spalvų temos (tamsi / šviesi), piešti ženkliukai, apvalios kortelės,
mygtukai, jungikliai, juostos ir stulpelių diagramos.

Viskas, kas apvalu ar įstriža, piešiama per Pillow 4× didesniu dydžiu ir sumažinama – todėl kraštai glotnūs
(paprastos Tk drobės linijos būtų laiptuotos).
"""

import math
import re
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageTk

from autopanele_stilius import THEMES, SS, rgb, mix, draw_icon, compact, full, nice_max


class Theme:
    """Dabartinė tema, šriftai, piešinių talpykla ir visi valdikliai, kuriuos reikia perpiešti persijungus."""

    def __init__(self, name, root):
        self.root = root
        self.name = name if name in THEMES else "dark"
        self.p = dict(THEMES[self.name])
        self.items = []      # (valdiklis, {parinktis: spalvos raktas})
        self.custom = []     # valdikliai su retheme()
        self.cache = {}
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96)
        fams = set(tkfont.families(root))
        ui = "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"
        semi = "Segoe UI Semibold" if "Segoe UI Semibold" in fams else ui
        disp = "Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else semi
        mono = "Cascadia Mono" if "Cascadia Mono" in fams else "Consolas"
        self.f = {
            "body": tkfont.Font(root, family=ui, size=10),
            "small": tkfont.Font(root, family=ui, size=9),
            "tiny": tkfont.Font(root, family=ui, size=8),
            "semi": tkfont.Font(root, family=semi, size=10),
            "semi_small": tkfont.Font(root, family=semi, size=9),
            "h2": tkfont.Font(root, family=semi, size=11),
            "h1": tkfont.Font(root, family=disp, size=17, weight="bold"),
            "title": tkfont.Font(root, family=disp, size=15, weight="bold"),
            "value": tkfont.Font(root, family=disp, size=17, weight="bold"),
            "kpi": tkfont.Font(root, family=disp, size=20, weight="bold"),
            "mono": tkfont.Font(root, family=mono, size=10),
            "icon": tkfont.Font(root, family="Segoe UI Emoji", size=16),
            "icon_small": tkfont.Font(root, family="Segoe UI Emoji", size=12),
            "caps": tkfont.Font(root, family=semi, size=8),
        }

    def px(self, n):
        return int(round(n * self.scale))

    def paint(self, widget, **opts):
        self.items.append((widget, opts))
        widget.configure(**{o: self.p[k] for o, k in opts.items()})
        return widget

    def register(self, w):
        self.custom.append(w)
        return w

    def c(self, key):
        """Spalva pagal raktą arba pati spalva (#rrggbb)."""
        return key if key.startswith("#") else self.p[key]

    def cached(self, key, make):
        img = self.cache.get(key)
        if img is None:
            if len(self.cache) > 1500:
                # Tk drobė nesaugo Python nuorodos į naudojamą PhotoImage.
                def in_use(value):
                    images = value if isinstance(value, list) else (value,)
                    return any(self.root.tk.call("image", "inuse", str(im)) for im in images)
                self.cache = {k: v for k, v in self.cache.items() if in_use(v)}
            img = self.cache[key] = make()
        return img

    def switch(self, name):
        self.name = name
        self.p.clear()
        self.p.update(THEMES[name])
        alive = []
        for w, opts in self.items:
            try:
                if w.winfo_exists():
                    w.configure(**{o: self.p[k] for o, k in opts.items()})
                    alive.append((w, opts))
            except tk.TclError:
                pass
        self.items = alive
        alive = []
        for w in self.custom:
            try:
                if getattr(w, "winfo_exists", lambda: True)():
                    w.retheme()
                    alive.append(w)
            except tk.TclError:
                pass
        self.custom = alive

    # ----- piešiniai -----
    def rr_image(self, w, h, r, fill, outline=None, width=1):
        """Apvalių kampų stačiakampis su permatomu fonu."""
        w, h = max(int(w), 2), max(int(h), 2)
        fill, outline = self.c(fill), self.c(outline) if outline else None

        def make():
            im = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            rad = max(0, min(r, h / 2, w / 2)) * SS
            box = (0, 0, w * SS - 1, h * SS - 1)
            if outline:
                d.rounded_rectangle(box, rad, fill=outline)
                k = width * SS
                d.rounded_rectangle((k, k, w * SS - 1 - k, h * SS - 1 - k), max(0, rad - k), fill=fill)
            else:
                d.rounded_rectangle(box, rad, fill=fill)
            return ImageTk.PhotoImage(im.resize((w, h), Image.LANCZOS))
        return self.cached(("rr", w, h, r, fill, outline, width), make)

    def icon(self, name, size, color):
        size, color = int(size), self.c(color)
        return self.cached(("ic", name, size, color),
                           lambda: ImageTk.PhotoImage(draw_icon(name, size, color)))

    def corners(self, r, fill, border):
        """Keturi kortelės kampai (kairė viršus, dešinė viršus, kairė apačia, dešinė apačia)."""
        fill, border = self.c(fill), self.c(border)

        def make():
            n = 2 * r * SS
            im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.ellipse((0, 0, n - 1, n - 1), fill=border)
            d.ellipse((SS, SS, n - 1 - SS, n - 1 - SS), fill=fill)
            im = im.resize((2 * r, 2 * r), Image.LANCZOS)
            return [ImageTk.PhotoImage(im.crop(b)) for b in
                    ((0, 0, r, r), (r, 0, 2 * r, r), (0, r, r, 2 * r), (r, r, 2 * r, 2 * r))]
        return self.cached(("corners", r, fill, border), make)


# ----------------------------------------------------------------------------
# Ženkliukai (piešiami linijomis 24×24 tinklelyje, kaip įprasti programų ženkliukai)
# ----------------------------------------------------------------------------

# ----------------------------------------------------------------------------
# Valdikliai
# ----------------------------------------------------------------------------
class Card(tk.Frame):
    """Apvalių kampų kortelė. Turinį dėk į card.inner (Frame). Fonas – drobė už turinio."""

    def __init__(self, parent, th, bg="bg", fill="surface", border="border", radius=14, padx=16, pady=14):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.th, self.bgkey, self.fillkey, self.borderkey = th, bg, fill, border
        self.r = th.px(radius)
        self.bgc = tk.Canvas(self, highlightthickness=0, bd=0, width=1, height=1)
        self.bgc.place(x=0, y=0, relwidth=1, relheight=1)
        self.inner = th.paint(tk.Frame(self, bd=0, highlightthickness=0), bg=fill)
        self.inner.pack(fill="both", expand=True, padx=max(th.px(padx), self.r // 2 + 2),
                        pady=max(th.px(pady), self.r // 2 + 2))
        tk.Misc.lower(self.bgc, self.inner)   # drobė – po turiniu
        self.bgc.bind("<Configure>", lambda e: self.draw())
        self.retheme()
        th.register(self)

    def bind_click(self, func):
        for w in (self, self.bgc, self.inner):
            w.bind("<Button-1>", func)
            w.configure(cursor="hand2")

    def set_border(self, key):
        if key != self.borderkey:
            self.borderkey = key
            self.draw()

    def retheme(self):
        p = self.th.p
        self.configure(bg=p[self.bgkey])
        self.bgc.configure(bg=p[self.bgkey])
        self.draw()

    def draw(self):
        c = self.bgc
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        r = min(self.r, w // 2, h // 2)
        if w < 4 or h < 4 or r < 2:
            return
        p = self.th.p
        fill, border = p[self.fillkey], p[self.borderkey]
        tl, tr, bl, br = self.th.corners(r, fill, border)
        c.create_rectangle(r, 0, w - r, h, fill=fill, outline="")
        c.create_rectangle(0, r, w, h - r, fill=fill, outline="")
        c.create_line(r, 0, w - r, 0, fill=border)
        c.create_line(r, h - 1, w - r, h - 1, fill=border)
        c.create_line(0, r, 0, h - r, fill=border)
        c.create_line(w - 1, r, w - 1, h - r, fill=border)
        c.create_image(0, 0, image=tl, anchor="nw")
        c.create_image(w, 0, image=tr, anchor="ne")
        c.create_image(0, h, image=bl, anchor="sw")
        c.create_image(w, h, image=br, anchor="se")


class RoundButton(tk.Canvas):
    """Apvalių kampų mygtukas su ženkliuku. kind: primary | secondary | ghost | danger | nav | nav_active"""

    def __init__(self, parent, th, text, command=None, kind="secondary", bg="bg", font="semi", padx=14, pady=8,
                 icon=None, width=None, anchor="center"):
        super().__init__(parent, highlightthickness=0, bd=0, cursor="hand2")
        self.configure(takefocus=True)
        for event in ("<FocusIn>", "<FocusOut>"):
            self.bind(event, lambda e: self.draw())
        for event in ("<Return>", "<space>"):
            self.bind(event, self._invoke)
        self.th, self.text, self.command, self.kind, self.bgkey = th, text, command, kind, bg
        self.font, self.padx, self.pady = th.f[font], th.px(padx), th.px(pady)
        self.icon_name, self.fixed_width, self.anchor = icon, width, anchor
        self.hover = False
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        th.register(self)
        self.retheme()

    def _invoke(self, event):
        if self.command:
            self.command()
        return "break"

    def _hover(self, on):
        self.hover = on
        self.draw()

    def _click(self, e):
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height() and self.command:
            self.command()

    def set(self, text=None, kind=None, icon=None):
        changed = False
        for attr, val in (("text", text), ("kind", kind), ("icon_name", icon)):
            if val is not None and getattr(self, attr) != val:
                setattr(self, attr, val)
                changed = True
        if changed:
            self.draw()

    def set_text(self, text):
        self.set(text=text)

    def set_kind(self, kind):
        self.set(kind=kind)

    def retheme(self):
        self.configure(bg=self.th.p[self.bgkey])
        self.draw()

    def colors(self):
        p, k, hv = self.th.p, self.kind, self.hover
        if k == "primary":
            return p["primary_hover"] if hv else p["primary"], None, p["on_primary"]
        if k == "secondary":
            return p["secondary_hover"] if hv else p["surface2"], p["border"], p["text"]
        if k == "danger":
            return p["surface2"] if hv else p[self.bgkey], None, p["primary"]
        if k == "nav_active":
            return p["nav_active"], None, p["primary"]
        if k == "nav":
            return p["nav_active"] if hv else p[self.bgkey], None, p["muted"] if not hv else p["text"]
        return p["surface2"] if hv else p[self.bgkey], None, p["text"]   # ghost

    def draw(self):
        th = self.th
        fill, outline, fg = self.colors()
        if self.focus_get() == self:
            outline = th.p["gold"]
        isz = th.px(16)
        gap = th.px(8) if self.text and self.icon_name else 0
        tw = self.font.measure(self.text) if self.text else 0
        content = (isz if self.icon_name else 0) + gap + tw
        w = self.fixed_width or content + 2 * self.padx
        h = max(self.font.metrics("linespace"), isz) + 2 * self.pady
        self.configure(width=w, height=h)
        self.delete("all")
        if fill != self.th.p[self.bgkey] or outline:
            self.create_image(0, 0, image=th.rr_image(w, h, th.px(10), fill, outline), anchor="nw")
        x = self.padx if self.anchor == "w" else (w - content) // 2
        if self.icon_name:
            self.create_image(x, h // 2, image=th.icon(self.icon_name, isz, fg), anchor="w")
            x += isz + gap
        if self.text:
            self.create_text(x, h // 2, text=self.text, anchor="w", fill=fg, font=self.font)


class IconButton(tk.Canvas):
    """Mažas apvalus mygtukas tik su ženkliuku (pvz. krumpliaratis)."""

    def __init__(self, parent, th, icon, command=None, bg="surface", color="muted", size=28, tip=None):
        self.th, self.icon_name, self.command, self.bgkey, self.colorkey = th, icon, command, bg, color
        self.s = th.px(size)
        super().__init__(parent, width=self.s, height=self.s, highlightthickness=0, bd=0, cursor="hand2")
        self.hover = False
        self.bind("<Enter>", lambda e: self._hover(True))
        self.bind("<Leave>", lambda e: self._hover(False))
        self.configure(takefocus=True)
        for event in ("<FocusIn>", "<FocusOut>"):
            self.bind(event, lambda e: self.draw())
        for event in ("<ButtonRelease-1>", "<space>", "<Return>"):
            self.bind(event, lambda e: self.command and self.command())
        self.tip = Tooltip(self, th, tip) if tip else None
        th.register(self)
        self.retheme()

    def _hover(self, on):
        self.hover = on
        self.draw()

    def retheme(self):
        self.configure(bg=self.th.p[self.bgkey])
        self.draw()

    def draw(self):
        th, s = self.th, self.s
        self.delete("all")
        if self.hover or self.focus_get() == self:
            self.create_image(0, 0, image=th.rr_image(s, s, s // 2, "secondary_hover"), anchor="nw")
        col = "primary" if self.hover else self.colorkey
        self.create_image(s // 2, s // 2, image=th.icon(self.icon_name, int(s * 0.55), col))


class Tooltip:
    """Paaiškinimas, kai pelė užlaikoma ant valdiklio."""

    def __init__(self, widget, th, text, anchor=None):
        self.w, self.th, self.text, self.top, self.job = widget, th, text, None, None
        self.anchor = anchor   # kur rodyti: f() -> (x, y, plotis, aukštis) valdiklio viduje; None – visas valdiklis
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, e=None):
        self.job = self.w.after(450, self.show)

    def show(self):
        if self.top or not self.text:
            return
        self.top = tk.Toplevel(self.w)
        self.top.wm_overrideredirect(True)
        self.top.attributes("-topmost", True)
        lbl = tk.Label(self.top, text=self.text, font=self.th.f["small"], padx=self.th.px(8), pady=self.th.px(4),
                       bg=self.th.p["surface2"], fg=self.th.p["text"], highlightthickness=1,
                       highlightbackground=self.th.p["border"])
        lbl.pack()
        ax, ay, aw, ah = self.anchor() if self.anchor else (0, 0, self.w.winfo_width(), self.w.winfo_height())
        x = self.w.winfo_rootx() + ax + aw // 2 - lbl.winfo_reqwidth() // 2
        y = self.w.winfo_rooty() + ay + ah + self.th.px(4)
        self.top.geometry(f"+{max(0, x)}+{y}")

    def hide(self, e=None):
        if self.job:
            self.w.after_cancel(self.job)
            self.job = None
        if self.top:
            self.top.destroy()
            self.top = None


class Pill(tk.Canvas):
    """Būsenos ženkliukas: ● Veikia"""

    def __init__(self, parent, th, bg="surface"):
        super().__init__(parent, highlightthickness=0, bd=0)
        self.th, self.bgkey, self.text, self.colorkey = th, bg, "", "muted"
        th.register(self)
        self.retheme()

    def set(self, text, colorkey):
        if (text, colorkey) != (self.text, self.colorkey):
            self.text, self.colorkey = text, colorkey
            self.draw()

    def retheme(self):
        self.configure(bg=self.th.p[self.bgkey])
        self.draw()

    def draw(self):
        th, f = self.th, self.th.f["semi"]
        pad, dot = th.px(12), th.px(8)
        w = f.measure(self.text) + 2 * pad + dot + th.px(8)
        h = f.metrics("linespace") + th.px(12)
        self.configure(width=w, height=h)
        self.delete("all")
        self.create_image(0, 0, image=th.rr_image(w, h, h // 2, "surface2", "border"), anchor="nw")
        y = h // 2
        self.create_image(pad, y, image=th.rr_image(dot, dot, dot // 2, self.colorkey), anchor="w")
        self.create_text(pad + dot + th.px(8), y, text=self.text, anchor="w", fill=th.p["text"], font=f)


class Switch(tk.Canvas):
    """Jungiklis (įjungta / išjungta), susietas su BooleanVar."""

    def __init__(self, parent, th, var, bg="surface", command=None):
        self.th, self.var, self.bgkey, self.command = th, var, bg, command
        self.w, self.h = th.px(40), th.px(22)
        super().__init__(parent, width=self.w, height=self.h, highlightthickness=0, bd=0, cursor="hand2")
        self.configure(takefocus=True)
        for event in ("<FocusIn>", "<FocusOut>"):
            self.bind(event, lambda e: self.draw())
        for event in ("<Button-1>", "<space>", "<Return>"):
            self.bind(event, self.toggle)
        self.trace = var.trace_add("write", lambda *a: self.draw())
        self.bind("<Destroy>", lambda e: self._untrace(), add="+")
        th.register(self)
        self.retheme()

    def _untrace(self):
        try:
            self.var.trace_remove("write", self.trace)
        except (tk.TclError, ValueError):
            pass

    def toggle(self, e=None):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def retheme(self):
        self.configure(bg=self.th.p[self.bgkey])
        self.draw()

    def draw(self):
        if not self.winfo_exists():
            return
        th, on = self.th, bool(self.var.get())
        w, h = self.w, self.h
        self.delete("all")
        outline = "gold" if self.focus_get() == self else None
        self.create_image(0, 0, image=th.rr_image(w, h, h // 2, "primary" if on else "switch_off", outline),
                          anchor="nw")
        m = th.px(3)
        d = h - 2 * m
        x = w - m - d if on else m
        self.create_image(x, m, image=th.rr_image(d, d, d // 2, "#ffffff"), anchor="nw")


class ModuleTile(tk.Canvas):
    """Modulio kortelė, visa nupiešta vienoje drobėje: ženkliukas, pavadinimas, jungiklis, aprašymas,
    būsena, „šiandien“ ir mažų mygtukų eilė.

    Kodėl ne Frame su Label'ais: Windows'e kiekvienas Tk valdiklis – atskiras langas, ir perpiešti vieną kainuoja
    ~1 ms. Kai kortelė iš ~14 valdiklių, keičiant lango dydį ar slenkant turinys atsilikdavo visą sekundę ir
    matydavosi senų vaizdų nuotrupos. Viena drobė perpiešiama iškart.

    actions – [(raktas, ženkliukas, paaiškinimas, funkcija)], dešinėje, iš dešinės į kairę."""

    def __init__(self, parent, th, icon, name, desc, var, on_toggle, actions, bg="bg"):
        super().__init__(parent, highlightthickness=0, bd=0, width=th.px(260), height=th.px(140))
        self.th, self.bgkey = th, bg
        self.icon_text, self.name, self.desc = icon, name, desc
        self.var, self.on_toggle, self.actions = var, on_toggle, list(actions)
        self.border, self.dot = "border", "faint"
        self.status, self.status_key, self.today = "", "muted", ""
        self.zones = {}          # raktas -> (x1, y1, x2, y2) paspaudimams
        self.hot = None          # virš kurio mygtuko pelė
        self.pressed = None
        self.focus_part = None   # klaviatūra: "switch" arba veiksmo raktas
        self._req_h = 0
        self.configure(takefocus=True)
        self.tip = Tooltip(self, th, None, anchor=self._tip_anchor)
        self.trace = var.trace_add("write", lambda *a: self.draw())
        self.bind("<Destroy>", lambda e: self._untrace() if e.widget is self else None, add="+")
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hot(None), add="+")
        self.bind("<Button-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda e: self._focus(self._parts()[0]))
        self.bind("<FocusOut>", lambda e: self._focus(None))
        self.bind("<Tab>", lambda e: self._step(1))
        self.bind("<Shift-Tab>", lambda e: self._step(-1))
        for event in ("<space>", "<Return>"):
            self.bind(event, lambda e: self._activate(self.focus_part) or "break")
        th.register(self)
        self.retheme()

    def _untrace(self):
        try:
            self.var.trace_remove("write", self.trace)
        except (tk.TclError, ValueError):
            pass

    # ----- būsena -----
    def set_state(self, status, status_key, today, dot, border):
        new = (status, status_key, today, dot, border)
        if new != (self.status, self.status_key, self.today, self.dot, self.border):
            self.status, self.status_key, self.today, self.dot, self.border = new
            self.draw()

    def set_border(self, key):
        if key != self.border:
            self.border = key
            self.draw()

    def retheme(self):
        self.configure(bg=self.th.p[self.bgkey])
        self.draw()

    # ----- pelė ir klaviatūra -----
    def _hit(self, x, y):
        for key, (x1, y1, x2, y2) in self.zones.items():
            if x1 <= x < x2 and y1 <= y < y2:
                return key
        return None

    def _set_hot(self, key):
        if key == self.hot:
            return
        self.hot = key
        self.configure(cursor="hand2" if key else "")
        self.tip.hide()
        self.tip.text = next((a[2] for a in self.actions if a[0] == key), None)
        if self.tip.text:
            self.tip.schedule()
        self.draw()

    def _tip_anchor(self):
        x1, y1, x2, y2 = self.zones.get(self.hot, (0, 0, self.winfo_width(), self.winfo_height()))
        return x1, y1, x2 - x1, y2 - y1

    def _motion(self, e):
        self._set_hot(self._hit(e.x, e.y))

    def _press(self, e):
        self.tip.hide()
        self.pressed = self._hit(e.x, e.y)
        if self.pressed == "switch":   # jungiklis persijungia paspaudus, kaip anksčiau
            self._activate("switch")

    def _release(self, e):
        key, self.pressed = self.pressed, None
        if key and key != "switch" and self._hit(e.x, e.y) == key:
            self._activate(key)

    def _activate(self, key):
        if key == "switch":
            self.var.set(not self.var.get())
            if self.on_toggle:
                self.on_toggle()
        else:
            for a in self.actions:
                if a[0] == key and a[3]:
                    a[3]()

    def _parts(self):
        return ["switch"] + [a[0] for a in self.actions]

    def _focus(self, part):
        if part != self.focus_part:
            self.focus_part = part
            self.draw()

    def _step(self, d):
        """Tab juda tarp jungiklio ir mygtukų; už paskutinio – į kitą valdiklį."""
        parts = self._parts()
        i = parts.index(self.focus_part) + d if self.focus_part in parts else -1
        if 0 <= i < len(parts):
            self._focus(parts[i])
            return "break"
        return None

    # ----- piešimas -----
    def draw(self):
        if not self.winfo_exists():
            return
        th, p, px = self.th, self.th.p, self.th.px
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("all")
        self.zones = {}
        if w < 40 or h < 20:
            return
        f_icon, f_name, f_desc = th.f["icon"], th.f["h2"], th.f["small"]
        f_status, f_today = th.f["semi_small"], th.f["small"]
        on = bool(self.var.get())
        r, padx, pady = px(14), px(14), px(12)

        # fonas – kaip Card
        fill, border = p["surface"], p[self.border]
        tl, tr, bl, br = th.corners(r, "surface", self.border)
        self.create_rectangle(r, 0, w - r, h, fill=fill, outline="")
        self.create_rectangle(0, r, w, h - r, fill=fill, outline="")
        self.create_line(r, 0, w - r, 0, fill=border)
        self.create_line(r, h - 1, w - r, h - 1, fill=border)
        self.create_line(0, r, 0, h - r, fill=border)
        self.create_line(w - 1, r, w - 1, h - r, fill=border)
        self.create_image(0, 0, image=tl, anchor="nw")
        self.create_image(w, 0, image=tr, anchor="ne")
        self.create_image(0, h, image=bl, anchor="sw")
        self.create_image(w, h, image=br, anchor="se")

        x0, x1 = padx, w - padx
        # viršus: ženkliukas, pavadinimas, jungiklis
        sw, sh = px(40), px(22)
        row = max(f_icon.metrics("linespace"), f_name.metrics("linespace"), sh) + px(4)
        cy = pady + row // 2
        self.create_text(x0 + px(2), cy, text=self.icon_text, anchor="w", font=f_icon,
                         fill=p["primary"] if on else p["faint"])
        name_x = x0 + px(2) + f_icon.measure(self.icon_text) + px(10)
        self.create_text(name_x, cy, text=self.name, anchor="w", font=f_name, fill=p["text"] if on else p["muted"])
        sx, sy = x1 - sw, cy - sh // 2
        outline = "gold" if self.focus_part == "switch" else None
        self.create_image(sx, sy, image=th.rr_image(sw, sh, sh // 2, "primary" if on else "switch_off", outline),
                          anchor="nw")
        m = px(3)
        d = sh - 2 * m
        self.create_image(sx + (sw - m - d if on else m), sy + m, image=th.rr_image(d, d, d // 2, "#ffffff"),
                          anchor="nw")
        self.zones["switch"] = (sx - px(4), sy - px(4), sx + sw + px(4), sy + sh + px(4))

        # aprašymas (laužomas pagal plotį)
        dy = pady + row + px(6)
        desc = self.create_text(x0 + px(2), dy, text=self.desc, anchor="nw", font=f_desc, fill=p["muted"],
                                width=max(px(80), x1 - x0 - px(4)))
        desc_h = (self.bbox(desc)[3] - dy) if self.desc else 0

        # apačia (prispausta prie kortelės apačios): taškas, būsena ... šiandien, mygtukai
        s = px(28)
        need = dy + desc_h + px(8) + s + pady
        by = max(h, need) - pady - s
        cy2 = by + s // 2
        x = x1 + px(4)
        for key, icon, _tip, _cmd in self.actions:
            x -= s
            lit = self.hot == key or self.focus_part == key
            if lit:
                self.create_image(x, by, image=th.rr_image(s, s, s // 2, "secondary_hover"), anchor="nw")
            self.create_image(x + s // 2, cy2, image=th.icon(icon, int(s * 0.55), "primary" if self.hot == key
                                                             else "muted"))
            self.zones[key] = (x, by, x + s, by + s)
        if self.today:
            self.create_text(x - px(6), cy2, text=self.today, anchor="e", font=f_today, fill=p["gold"])
        dot = px(8)
        self.create_image(x0 + px(2), cy2 - dot // 2, image=th.rr_image(dot, dot, dot // 2, self.dot), anchor="nw")
        self.create_text(x0 + px(2) + dot + px(8), cy2, text=self.status, anchor="w", font=f_status,
                         fill=p[self.status_key])

        if need != self._req_h:   # aukštis priklauso nuo to, kiek eilučių užima aprašymas
            self._req_h = need
            self.configure(height=need)


class Progress(tk.Canvas):
    """Energijos juosta: užpildyta dalis rožinė (pilna – auksinė)."""

    def __init__(self, parent, th, bg="surface", height=8):
        super().__init__(parent, height=th.px(height), highlightthickness=0, bd=0)
        self.th, self.bgkey, self.frac = th, bg, 0.0
        self.bind("<Configure>", lambda e: self.draw())
        th.register(self)
        self.retheme()

    def set(self, frac):
        frac = max(0.0, min(1.0, frac))
        if abs(frac - self.frac) > 1e-3:
            self.frac = frac
            self.draw()

    def retheme(self):
        self.configure(bg=self.th.p[self.bgkey])
        self.draw()

    def draw(self):
        th = self.th
        w, h = self.winfo_width(), int(float(self.cget("height")))
        self.delete("all")
        if w < 4:
            return
        self.create_image(0, 0, image=th.rr_image(w, h, h // 2, "track"), anchor="nw")
        fw = int(w * self.frac)
        if fw >= h:
            self.create_image(0, 0, image=th.rr_image(fw, h, h // 2, "gold" if self.frac >= 1 else "primary"),
                              anchor="nw")
        elif self.frac > 0:
            self.create_image(0, 0, image=th.rr_image(h, h, h // 2, "primary"), anchor="nw")


class Segmented(tk.Frame):
    """Vienas pasirinkimas iš kelių (StringVar)."""

    def __init__(self, parent, th, var, options, bg="surface2", command=None):
        super().__init__(parent)
        th.paint(self, bg=bg)
        self.var, self.buttons = var, {}
        for value, text in options:
            def pick(v=value):
                var.set(v)
                if command:
                    command()
            b = RoundButton(self, th, text, command=pick, kind="secondary", bg=bg, font="small", padx=11, pady=5)
            b.pack(side="left", padx=(0, th.px(4)))
            self.buttons[value] = b
        self.trace = var.trace_add("write", lambda *a: self.draw())
        self.bind("<Destroy>", lambda e: self._untrace() if e.widget is self else None)
        self.draw()

    def _untrace(self):
        try:
            self.var.trace_remove("write", self.trace)
        except (tk.TclError, ValueError):
            pass

    def draw(self):
        for value, b in self.buttons.items():
            b.set_kind("primary" if self.var.get() == value else "secondary")


class Chips(tk.Frame):
    """Keli pasirinkimai vienu metu: vars_ – {reikšmė: BooleanVar}. columns – kiek eilėje (0 – visi vienoje)."""

    def __init__(self, parent, th, vars_, options, bg="surface2", columns=0, command=None, font="small"):
        super().__init__(parent)
        th.paint(self, bg=bg)
        self.vars, self.buttons = vars_, {}
        for i, (value, text) in enumerate(options):
            v = vars_[value]

            def flip(v=v):
                v.set(not v.get())
                if command:
                    command()
            b = RoundButton(self, th, text, command=flip, kind="secondary", bg=bg, font=font, padx=10, pady=5,
                            width=th.px(40) if columns else None)
            if columns:
                b.grid(row=i // columns, column=i % columns, padx=(0, th.px(4)), pady=(0, th.px(4)))
            else:
                b.pack(side="left", padx=(0, th.px(4)))
            self.buttons[value] = b
            v.trace_add("write", lambda *a: self.draw())
        self.draw()

    def draw(self):
        for value, b in self.buttons.items():
            try:
                b.set_kind("primary" if self.vars[value].get() else "secondary")
            except tk.TclError:
                pass


class GradientBar(tk.Canvas):
    """Plona rožinė–auksinė juostelė."""

    def __init__(self, parent, th, height=3):
        super().__init__(parent, height=th.px(height), highlightthickness=0, bd=0)
        self.th = th
        self.bind("<Configure>", lambda e: self.draw())
        th.register(self)

    def retheme(self):
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = max(self.winfo_width(), 1), int(float(self.cget("height")))
        a, b = self.th.p["primary"], self.th.p["gold"]
        steps = 64
        for i in range(steps):
            self.create_rectangle(w * i / steps, 0, w * (i + 1) / steps + 1, h, fill=mix(a, b, i / (steps - 1)),
                                  outline="")


class ScrollFrame(tk.Frame):
    """Slenkama sritis su plona slankjuoste. Turinį dėk į .body.

    Turinys ne įdėtas į drobę (Tk drobė Windows'e slenkant kopijuoja senus taškus – lieka „šiukšlės“), o
    padėtas į rėmelį ir slenkant tiesiog perstumiamas – Windows jį perpiešia tvarkingai."""

    def __init__(self, parent, th, bg="bg"):
        super().__init__(parent)
        th.paint(self, bg=bg)
        self.th = th
        self.off = 0
        self.bar = th.paint(tk.Canvas(self, width=th.px(10), highlightthickness=0, bd=0, cursor="hand2"), bg=bg)
        self.bar.pack(side="right", fill="y", padx=(0, th.px(2)))
        self.view = th.paint(tk.Frame(self, bd=0, highlightthickness=0), bg=bg)
        self.view.pack(side="left", fill="both", expand=True)
        self.canvas = self.view   # suderinamumui (kai kas klausia ScrollFrame.canvas)
        self.body = th.paint(tk.Frame(self.view), bg=bg)
        self.body.place(x=0, y=0, relwidth=1)
        self.body.bind("<Configure>", lambda e: self._layout())
        self.view.bind("<Configure>", lambda e: self._layout())
        self.bind_all_wheel()
        self.bar.bind("<Button-1>", self._grab)
        self.bar.bind("<B1-Motion>", self._drag)
        self.bar.bind("<ButtonRelease-1>", lambda e: setattr(self, "_grab_y", None))
        self.bar.bind("<Configure>", lambda e: self._draw_bar())
        self._grab_y = None
        self._wheel_acc, self._wheel_job = 0.0, None
        th.register(self)

    # ----- dydžiai -----
    def _total(self):
        return max(1, self.body.winfo_reqheight())

    def _visible(self):
        return max(1, self.view.winfo_height())

    def _max_off(self):
        return max(0, self._total() - self._visible())

    def _layout(self):
        if self.bar.winfo_exists():
            self._set(self.off)

    def _set(self, off):
        off = int(max(0, min(off, self._max_off())))
        # Natūralus turinio aukštis kinta perjungiant rodinius ir atveriant nustatymus.
        if off != self.off:
            self.off = off
            self.body.place_configure(y=-off)
        self._draw_bar()

    def yview(self):
        total = self._total()
        return self.off / total, min(1.0, (self.off + self._visible()) / total)

    def yview_moveto(self, frac):
        self._set(frac * self._total())

    # ----- pelė -----
    def bind_all_wheel(self):
        """Vienas ratuko klausytojas visai programai: slenka ta sritis, virš kurios yra pelė
        (nereikia, kad pelė pirma „įeitų“ į sritį – veikia iškart perjungus puslapį)."""
        root = self.winfo_toplevel()
        if getattr(root, "_ap_wheel", False):
            return
        root._ap_wheel = True

        def wheel(e):
            try:
                w = root.winfo_containing(e.x_root, e.y_root)
            except (tk.TclError, KeyError):
                return
            while w is not None and not isinstance(w, ScrollFrame):
                w = w.master
            if w is not None:
                w._wheel(e)
        self.bind_all("<MouseWheel>", wheel, add="+")

        def reveal(e):
            widget = e.widget
            parent = widget
            while parent is not None and not isinstance(parent, ScrollFrame):
                parent = getattr(parent, "master", None)
            if parent:
                y = widget.winfo_rooty() - parent.view.winfo_rooty()
                bottom = y + widget.winfo_height()
                margin = parent.th.px(12)
                if y < 0:
                    parent._set(parent.off + y - margin)
                elif bottom > parent._visible():
                    parent._set(parent.off + bottom - parent._visible() + margin)
        self.bind_all("<FocusIn>", reveal, add="+")

    def _wheel(self, e):
        """Jutiklinis kilimėlis siunčia daug mažų žingsnių greičiau, nei spėjama perpiešti – jie sumuojami ir
        turinys perstumiamas vieną kartą, kai įvykių eilė ištuštėja."""
        if self._max_off() <= 0:
            return
        self._wheel_acc += (e.delta / 120) * self.th.px(64)
        if self._wheel_job is None:
            self._wheel_job = self.after_idle(self._flush_wheel)

    def _flush_wheel(self):
        self._wheel_job = None
        d, self._wheel_acc = self._wheel_acc, 0.0
        if d:
            self._set(self.off - d)

    def _draw_bar(self):
        self.bar.delete("all")
        a, b = self.yview()
        if b - a >= 0.999:
            return
        h, w = self.bar.winfo_height(), self.bar.winfo_width()
        if h < 10 or w < 8:
            return
        y1, y2 = int(a * h), max(int(b * h), int(a * h) + self.th.px(24))
        pad = self.th.px(3)
        self.bar.create_image(pad, y1, image=self.th.rr_image(w - 2 * pad, y2 - y1, (w - 2 * pad) // 2, "faint"),
                              anchor="nw")

    def _grab(self, e):
        self._grab_y = e.y
        a, b = self.yview()
        h = max(1, self.bar.winfo_height())
        if not (a * h <= e.y <= b * h):
            self.yview_moveto(max(0.0, e.y / h - (b - a) / 2))

    def _drag(self, e):
        if self._grab_y is None:
            return
        h = max(1, self.bar.winfo_height())
        self._set(self.off + (e.y - self._grab_y) / h * self._total())
        self._grab_y = e.y

    def scroll_to(self, widget):
        """Paslinkti taip, kad valdiklis būtų matomas viršuje."""
        self.update_idletasks()
        y = widget.winfo_rooty() - self.body.winfo_rooty()
        self._set(y - self.th.px(12))

    def retheme(self):
        self._draw_bar()


# ----------------------------------------------------------------------------
# Diagramos
# ----------------------------------------------------------------------------
class BarChart(tk.Canvas):
    """Stulpelinė diagrama: viena reikšmė per dieną. mini=True – be ašių (kortelėse).
    data: [(data 'YYYY-MM-DD', reikšmė, papildomas tekstas arba None)]"""

    MONTHS = ["saus.", "vas.", "kov.", "bal.", "geg.", "birž.", "liep.", "rugp.", "rugs.", "spal.", "lapkr.", "gruod."]

    def __init__(self, parent, th, bg="surface", height=150, mini=False, color="primary", unit=""):
        super().__init__(parent, height=th.px(height), highlightthickness=0, bd=0)
        self.th, self.bgkey, self.mini, self.colorkey, self.unit = th, bg, mini, color, unit
        self.data, self.bars, self.hover = [], [], None
        self._img = None
        self.on_hover = None   # mini diagrama: f(i arba None) – paaiškinimą rodo pati kortelė
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        th.register(self)
        self.retheme()

    def set_data(self, data):
        if data != self.data:
            self.data = data
            if self.hover is not None and self.hover >= len(data):
                self.hover = None
            self.draw()

    def retheme(self):
        self.configure(bg=self.th.p[self.bgkey])
        self.draw()

    def label(self, day):
        try:
            y, m, d = (int(x) for x in day.split("-"))
            return f"{self.MONTHS[m - 1]} {d}"
        except (ValueError, IndexError):
            return day

    def draw(self):
        th, p = self.th, self.th.p
        self.delete("all")
        self.bars = []
        w, h = self.winfo_width(), int(float(self.cget("height")))
        if w < 20 or not self.data:
            if not self.data and not self.mini and w > 20:
                self.create_text(w // 2, h // 2, text="Dar nėra duomenų", fill=p["muted"], font=th.f["small"])
            return
        vals = [float(v or 0) for _, v, _ in self.data]
        top = nice_max(max(vals)) if max(vals) > 0 else 1
        left = 0 if self.mini else max(th.f["tiny"].measure(compact(top)), th.px(22)) + th.px(8)
        bottom = 0 if self.mini else th.px(18)
        tpad = th.px(2) if self.mini else th.px(8)
        x0, x1, y0, y1 = left, w, tpad, h - bottom
        ph = max(1, y1 - y0)
        if not self.mini:
            for k in (0, 0.5, 1):
                y = y1 - int(ph * k)
                self.create_line(x0, y, x1, y, fill=p["grid"])
                self.create_text(x0 - th.px(6), y, text=compact(top * k), anchor="e", fill=p["muted"],
                                 font=th.f["tiny"])
        n = len(vals)
        slot = (x1 - x0) / n
        gap = min(slot * .5, max(th.px(2), slot * 0.22))
        bw = max(1.0, slot - gap)
        # stulpeliai piešiami vienu paveikslu (glotnūs apvalūs viršūnės kampai)
        im = Image.new("RGBA", (max(1, (x1 - x0)) * SS, ph * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        color = rgb(p[self.colorkey]) + (255,)
        rad = min(th.px(4), bw / 2) * SS
        self.bars = []
        for i, v in enumerate(vals):
            bx = i * slot + gap / 2
            bh = ph * v / top
            self.bars.append((x0 + bx, x0 + bx + bw))
            if bh <= 0:
                continue
            bh = max(bh, th.px(2))
            box = (bx * SS, (ph - bh) * SS, (bx + bw) * SS, ph * SS + rad)   # apačia – po pagrindu (kvadratinė)
            d.rounded_rectangle(box, rad, fill=color)
        self._img = ImageTk.PhotoImage(im.resize((max(1, x1 - x0), ph), Image.LANCZOS))
        self.hl = self.create_rectangle(0, 0, 0, 0, fill=p["surface2"], outline="", state="hidden")
        self.create_image(x0, y0, image=self._img, anchor="nw")
        if not self.mini:
            idx = sorted({0, n // 2, n - 1}) if n > 2 else list(range(n))
            for i in idx:
                cx = (self.bars[i][0] + self.bars[i][1]) / 2
                anchor = "w" if i == 0 else "e" if i == n - 1 else "center"
                x = self.bars[i][0] if anchor == "w" else self.bars[i][1] if anchor == "e" else cx
                self.create_text(x, h - th.px(8), text=self.label(self.data[i][0]), anchor=anchor,
                                 fill=p["muted"], font=th.f["tiny"])
        self.geom = (x0, x1, y0, y1)
        if self.hover is not None and self.hover < n:
            self._show_hover(self.hover)

    def _motion(self, e):
        if not self.bars:
            return
        x0, x1, _, _ = self.geom
        i = int((e.x - x0) / max(1e-6, (x1 - x0) / len(self.bars)))
        self._set_hover(i if 0 <= i < len(self.bars) else None)

    def _set_hover(self, i):
        if i == self.hover:
            return
        self.hover = i
        self.delete("tip")
        if self.on_hover:
            self.on_hover(i)
        if i is None and self.bars:
            self.itemconfigure(self.hl, state="hidden")
        if i is None or not self.bars:
            return
        self._show_hover(i)

    def _show_hover(self, i):
        th, p = self.th, self.th.p
        x0, x1, y0, y1 = self.geom
        a, b = self.bars[i]
        self.coords(self.hl, a - th.px(1), y0, b + th.px(1), y1)
        self.itemconfigure(self.hl, state="normal")
        if self.mini:
            return
        day, v, extra = self.data[i]
        lines = [self.label(day), f"{full(v)}{(' ' + self.unit) if self.unit else ''}"]
        if v is None:
            lines[1] = "Nėra įrašo"
        if extra:
            lines.append(extra)
        f1, f2 = th.f["tiny"], th.f["semi_small"]
        tw = max(f1.measure(lines[0]), f2.measure(lines[1]), *(f1.measure(t) for t in lines[2:])) + th.px(16)
        lh = f2.metrics("linespace")
        th_ = lh * len(lines) + th.px(10)
        cx = (a + b) / 2
        w, h = self.winfo_width(), self.winfo_height()
        tx = min(max(2, cx - tw / 2), w - tw - 2)
        ty = th.px(2)
        self.create_image(tx, ty, image=th.rr_image(int(tw), int(th_), th.px(6), "surface2", "border"),
                          anchor="nw", tags="tip")
        y = ty + th.px(5)
        for k, t in enumerate(lines):
            self.create_text(tx + th.px(8), y, text=t, anchor="nw", font=f2 if k == 1 else f1,
                             fill=p["text"] if k == 1 else p["muted"], tags="tip")
            y += lh


def number_entry(parent, th, var, width=11, bg="input_bg"):
    e = tk.Entry(parent, textvariable=var, width=width, justify="right", relief="flat", font=th.f["body"],
                 highlightthickness=1)
    th.paint(e, bg=bg, fg="text", insertbackground="text", highlightbackground="border",
             highlightcolor="primary", selectbackground="sel", selectforeground="text")

    def tidy(event=None):
        n = parse_int(var.get())
        if n is not None:
            var.set(fmt_int(n))
    e.bind("<FocusOut>", tidy, add="+")
    return e


def fmt_int(n):
    return f"{n:,}".replace(",", " ")


def parse_int(text):
    digits = re.sub(r"[\s  .,_]", "", str(text))
    return int(digits) if digits.isdigit() else None


class MetricBadge(tk.Canvas):
    """Ženkliukas su laimėtų kovų ar konkursų dalies žiedu."""

    def __init__(self, parent, th, icon, accent, size=38):
        self.size, self.th = th.px(size), th
        super().__init__(parent, width=self.size, height=self.size, bd=0, highlightthickness=0)
        self.icon, self.accent, self.fraction = icon, accent, None
        th.register(self)
        self.retheme()

    def set(self, won, games):
        fraction = won / games if games else None
        if fraction != self.fraction:
            self.fraction = fraction
            self.retheme()

    def retheme(self):
        th, p, size = self.th, self.th.p, self.size
        self.configure(bg=p["surface"])
        self.delete("all")
        color = p[self.accent]
        n = size * SS
        im = Image.new("RGBA", (n, n))
        d = ImageDraw.Draw(im)
        box = (0, 0, n-1, n-1)
        d.ellipse(box, fill=mix(p["surface"], color, .13))
        if self.fraction is not None:
            d.ellipse(box, outline=p["track"], width=th.px(3)*SS)
            if self.fraction > 0:
                d.arc(box, -90, -90+360*min(1, self.fraction), fill=color, width=th.px(3)*SS)
        self.disc = ImageTk.PhotoImage(im.resize((size, size), Image.LANCZOS))
        self.create_image(0, 0, anchor="nw", image=self.disc)
        self.create_image(size//2, size//2, image=th.icon(self.icon, size//2, color))


class DailyTrend(tk.Canvas):
    """Dienos reikšmės. Tarpai paliekami ten, kur nėra įrašų."""

    def __init__(self, parent, th, on_day):
        super().__init__(parent, height=th.px(168), width=1, bd=0, highlightthickness=0,
                         cursor="crosshair", takefocus=True)
        self.th, self.on_day = th, on_day
        self.data, self.points = [], []
        self.peak = self.selected = self.accent = None
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<Motion>", self.motion)
        self.bind("<Leave>", lambda e: self.highlight(self.peak))
        self.bind("<Button-1>", lambda e: (self.focus_set(), self.motion(e)))
        self.bind("<FocusIn>", lambda e: self.highlight(self.peak))
        self.bind("<FocusOut>", lambda e: self.highlight(self.peak))
        for key, step in [("Left", -1), ("Right", 1)]:
            self.bind(f"<{key}>", lambda e, step=step: self.move_day(step))
        th.register(self)
        self.retheme()

    def retheme(self):
        self.configure(bg=self.th.p["surface"])
        self.draw()

    def set_series(self, data, accent):
        if self.data == data and self.accent == accent:
            return
        self.data, self.accent = data, accent
        self.peak = max((i for i, (_, v) in enumerate(data) if v is not None),
                        key=lambda i: (data[i][1], i), default=None)
        self.selected = self.peak
        self.draw()

    def move_day(self, step):
        if self.selected is not None:
            self.highlight(max(0, min(len(self.data)-1, self.selected+step)))
        return "break"

    def motion(self, event):
        if self.points:
            self.highlight(min(range(len(self.points)), key=lambda i: abs(self.points[i][0]-event.x)))

    def highlight(self, index):
        self.delete("cursor")
        self.selected = index
        self.on_day(index)
        if index is None or not self.points:
            return
        x, y = self.points[index]
        p, px = self.th.p, self.th.px
        c = p[self.accent]
        self.create_line(x, px(8), x, self.bottom, fill=c, dash=(3, 4), tags="cursor")
        if y is not None:
            r = px(5)
            self.create_oval(x-r, y-r, x+r, y+r, fill=p["surface"], outline=c, width=px(3), tags="cursor")

    def draw(self):
        self.delete("all")
        self.points = []
        w, h = self.winfo_width(), self.winfo_height()
        if not self.data or w < 140 or h < 60:
            return
        th, p, px = self.th, self.th.p, self.th.px
        if self.peak is None:
            self.on_day(None)
            self.create_text(w//2, h//2, text="Šiuo laikotarpiu įrašų nėra", fill=p["muted"], font=th.f["body"])
            return
        maximum = nice_max(self.data[self.peak][1])
        left, right = px(76), w-px(24)
        top, self.bottom = px(10), h-px(28)
        height = self.bottom-top
        for frac in [0, .5, 1]:
            y = self.bottom - frac*height
            self.create_line(left, y, right, y, fill=p["grid"])
            self.create_text(left-px(12), y, text=compact(maximum*frac), anchor="e",
                             fill=p["muted"], font=th.f["small"])
        n = len(self.data)
        color = p[self.accent]
        layer = Image.new("RGBA", (w*SS, h*SS))
        d = ImageDraw.Draw(layer)
        mask = Image.new("L", layer.size)
        area = ImageDraw.Draw(mask)
        last = None
        for i, (day, value) in enumerate(self.data):
            x = left + (right-left)*i/(n-1)
            y = self.bottom-height*value/maximum if value is not None else None
            self.points.append((x, y))
            if y is None:
                last = None
                continue
            point = (round(x*SS), round(y*SS))
            if last:
                area.polygon([last, point, (point[0], self.bottom*SS), (last[0], self.bottom*SS)], fill=255)
                d.line([last, point], fill=color, width=px(2)*SS)
            r = px(3 if n <= 30 or not last else 1)*SS
            a, b = point
            d.ellipse((a-r, b-r, a+r, b+r), fill=color)
            last = point
        fade = Image.new("RGBA", (1, h))
        for y in range(top, self.bottom):
            fade.putpixel((0, y), (*rgb(color), int(98*(self.bottom-y)/height)))
        fill = Image.new("RGBA", (w,h))
        fill.paste(fade.resize((w,h)), mask=mask.resize((w,h), Image.LANCZOS))
        self.plot = ImageTk.PhotoImage(Image.alpha_composite(fill, layer.resize((w,h), Image.LANCZOS)))
        self.create_image(0, 0, image=self.plot, anchor="nw")
        for j in range(7):
            i = round((n-1)*j/6)
            self.create_text(self.points[i][0], h-px(10), text=self.data[i][0][5:],
                             fill=p["muted"], font=th.f["tiny"])
        self.highlight(self.selected)
