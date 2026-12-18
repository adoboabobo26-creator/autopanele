"""
AutoPanelės lango puslapiai: Moduliai (pradžia), Statistika, Nustatymai ir Žurnalas.
"""

import re
import time
import tkinter as tk
from tkinter import ttk
from datetime import date, timedelta

import autopanele_moduliai as M
from autopanele_ui import (DailyTrend, MetricBadge, BarChart, Card, Chips, IconButton, RoundButton, ScrollFrame, Segmented, Switch,
                           compact, fmt_int, full, number_entry, parse_int)

FEED_SKIP = re.compile(r"^(Kitas veiksmas|Kitas:|\s*$)")


def stats_days(ap):
    try:
        return dict(ap.stats.get("days") or {})
    except Exception:
        return {}


def today_key(ap):
    return (ap.stats.get("last_day") if ap else None) or date.today().isoformat()


def series(ap, key, n, extra_key=None, extra_unit=""):
    """Paskutinių n dienų reikšmės (trūkstamos dienos – 0)."""
    days = stats_days(ap)
    end = today_key(ap)
    try:
        end_d = date.fromisoformat(end)
    except ValueError:
        end_d = date.today()
    out = []
    for i in range(n - 1, -1, -1):
        d = (end_d - timedelta(days=i)).isoformat()
        row = days.get(d) or {}
        v = row.get(key, 0) or 0
        extra = None
        if extra_key and row.get(extra_key):
            extra = f"iš {full(row.get(extra_key))} {extra_unit}".strip()
        out.append((d, v, extra))
    return out


def section_title(parent, th, text, bg="bg", top=18):
    px = th.px
    lbl = th.paint(tk.Label(parent, text=text.upper(), font=th.f["caps"], anchor="w"), bg=bg, fg="gold")
    lbl.pack(fill="x", padx=px(4), pady=(px(top), px(8)))
    return lbl


# ----------------------------------------------------------------------------
# Moduliai – pradžios puslapis
# ----------------------------------------------------------------------------
def jump_menu(parent, th, scroll, targets):
    """Nuorodos lieka matomos slenkant ilgą puslapį."""
    bar = th.paint(tk.Frame(parent), bg="bg")
    bar.pack(before=scroll, fill="x", padx=th.px(24), pady=(th.px(3), th.px(6)))
    for label, target in targets:
        b = RoundButton(bar, th, label, lambda w=target: scroll.scroll_to(w),
                        font="semi_small", padx=10, pady=5)
        b.pack(side="left", padx=(0, th.px(6)))


class DashboardPage(tk.Frame):
    title = "Moduliai"
    subtitle = "Veikla ir artimiausi darbai"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.th = app, app.th
        th, px = self.th, self.th.px
        th.paint(self, bg="bg")
        self.tiles, self.group_frames, self.cols = {}, [], 0

        right = th.paint(tk.Frame(self, width=px(288)), bg="bg")
        right.pack(side="right", fill="y", padx=(0, px(20)), pady=(px(6), px(16)))
        right.pack_propagate(False)
        left = th.paint(tk.Frame(self), bg="bg")
        left.pack(side="left", fill="both", expand=True)
        self.scroll = ScrollFrame(left, th)
        self.scroll.pack(fill="both", expand=True, padx=(px(14), px(8)))
        body = th.paint(tk.Frame(self.scroll.body), bg="bg")
        body.pack(fill="both", expand=True, padx=(px(6), px(4)))

        # greiti rinkiniai
        presets = section_title(body, th, "Greiti rinkiniai", top=6)
        row = th.paint(tk.Frame(body), bg="bg")
        row.pack(fill="x")
        self.preset_btns = {}
        for p in M.PRESETS:
            b = RoundButton(row, th, f"{p['icon']}  {p['name']}", lambda p=p: app.use_preset(p), kind="secondary")
            b.pack(side="left", padx=(0, px(8)))
            self.preset_btns[p["id"]] = b
        self.preset_note = presets
        targets = [("Rinkiniai", presets)]
        for label, (group, mods) in zip(("Arena", "Diena", "Pažanga", "Žaidimai"), M.GROUPS):
            targets.append((label, section_title(body, th, group)))
            g = th.paint(tk.Frame(body), bg="bg")
            g.pack(fill="x")
            self.group_frames.append((g, [self.tile(g, m) for m in mods]))
        jump_menu(left, th, self.scroll, targets)
        th.paint(tk.Frame(body, height=px(18)), bg="bg").pack()
        self.scroll.canvas.bind("<Configure>", self.relayout, add="+")

        # dešinėje: veikla ir tvarkaraštis
        self.next_card = Card(right, th)
        self.next_card.pack(side="top", fill="x")
        th.paint(tk.Label(self.next_card.inner, text="Toliau", font=th.f["h2"], anchor="w"),
                 bg="surface", fg="text").pack(fill="x")
        self.next_rows = th.paint(tk.Frame(self.next_card.inner), bg="surface")
        self.next_rows.pack(fill="x", pady=(px(6), 0))
        self.next_labels = []
        for i in range(6):
            r = th.paint(tk.Frame(self.next_rows), bg="surface")
            r.pack(fill="x", pady=px(2))
            a = th.paint(tk.Label(r, font=th.f["body"], anchor="w"), bg="surface", fg="text")
            a.pack(side="left")
            b = th.paint(tk.Label(r, font=th.f["semi_small"], anchor="e"), bg="surface", fg="muted")
            b.pack(side="right")
            self.next_labels.append((a, b))

        feed_card = Card(right, th)
        feed_card.pack(side="top", fill="both", expand=True, pady=(px(12), 0))
        head = th.paint(tk.Frame(feed_card.inner), bg="surface")
        head.pack(fill="x")
        th.paint(tk.Label(head, text="Veikla", font=th.f["h2"], anchor="w"), bg="surface", fg="text").pack(side="left")
        RoundButton(head, th, "Visas žurnalas", lambda: app.navigate("log"), kind="ghost", bg="surface",
                    font="small", padx=8, pady=3).pack(side="right")
        self.feed = tk.Text(feed_card.inner, font=th.f["small"], relief="flat", wrap="word", bd=0, height=6,
                            state="disabled", cursor="arrow", spacing1=th.px(2), spacing3=th.px(4))
        th.paint(self.feed, bg="surface", fg="text", selectbackground="sel", selectforeground="text")
        self.feed.pack(fill="both", expand=True, pady=(px(8), 0))
        self.style_feed()
        th.register(self)

    def retheme(self):
        self.style_feed()

    def style_feed(self):
        p = self.th.p
        self.feed.tag_configure("time", foreground=p["time"], font=self.th.f["tiny"])
        self.feed.tag_configure("warn", foreground=p["warn"])
        self.feed.tag_configure("gold", foreground=p["gold"])

    def add_feed(self, stamp, text, kind=None):
        if FEED_SKIP.match(text):
            return
        f = self.feed
        f.configure(state="normal")
        f.insert("1.0", text.strip() + "\n", kind or ())
        f.insert("1.0", stamp + "  ", "time")
        lines = int(f.index("end-1c").split(".")[0])
        if lines > 60:
            f.delete("60.0", "end")
        f.configure(state="disabled")

    # ----- modulio kortelė -----
    def tile(self, parent, m):
        th, px, app = self.th, self.th.px, self.app
        icon, name, desc = M.MODULES[m]
        card = Card(parent, th, padx=14, pady=12)
        c = card.inner
        top = th.paint(tk.Frame(c), bg="surface")
        top.pack(fill="x")
        var = tk.BooleanVar(value=False)
        Switch(top, th, var, bg="surface", command=lambda: app.set_module(m, var.get())).pack(side="right")
        ic = th.paint(tk.Label(top, text=icon, font=th.f["icon"]), bg="surface", fg="primary")
        ic.pack(side="left")
        nm = th.paint(tk.Label(top, text=name, font=th.f["h2"], anchor="w"), bg="surface", fg="text")
        nm.pack(side="left", padx=(px(8), 0))
        ds = th.paint(tk.Label(c, text=desc, font=th.f["small"], anchor="w", justify="left", wraplength=px(240)),
                      bg="surface", fg="muted")
        ds.pack(fill="x", pady=(px(6), px(8)))
        c.bind("<Configure>", lambda e, l=ds: l.configure(wraplength=max(px(120), e.width - px(4))), add="+")
        bottom = th.paint(tk.Frame(c), bg="surface")
        bottom.pack(fill="x", side="bottom")
        dot = tk.Canvas(bottom, width=px(8), height=px(8), highlightthickness=0, bd=0)
        th.paint(dot, bg="surface")
        dot.pack(side="left", padx=(0, px(6)))
        st = th.paint(tk.Label(bottom, font=th.f["semi_small"], anchor="w"), bg="surface", fg="muted")
        st.pack(side="left")
        IconButton(bottom, th, "play", lambda: app.run_module_now(m), tip="Paleisti dabar").pack(side="right")
        if m in M.FIELDS:
            IconButton(bottom, th, "gear", lambda: app.navigate("settings", focus=m),
                       tip="Nustatymai ir ribos").pack(side="right")
        today = th.paint(tk.Label(bottom, font=th.f["small"], anchor="e"), bg="surface", fg="gold")
        today.pack(side="right", padx=(0, px(6)))
        self.tiles[m] = {"card": card, "var": var, "icon": ic, "name": nm, "desc": ds, "dot": dot, "status": st,
                         "today": today, "state": None}
        return card

    def relayout(self, e=None):
        px = self.th.px
        w = self.scroll.canvas.winfo_width()
        cols = max(1, min(4, w // px(285)))
        if cols == self.cols:
            return
        self.cols = cols
        for g, cards in self.group_frames:
            for i in range(4):
                g.columnconfigure(i, weight=1 if i < cols else 0, uniform="tiles" if i < cols else "")
            for i, card in enumerate(cards):
                card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=px(5), pady=px(5))

    # ----- atnaujinimas -----
    def refresh(self):
        ap = self.app.ap
        if ap is None:
            return
        th, p = self.th, self.th.p
        ctl = ap.ctl
        enabled = set(ctl.enabled or ap.state.get("enabled") or [])
        running = None
        m_run = re.match(r"vykdoma užduotis „(.+)“", str(ctl.status))
        if m_run:
            running = m_run.group(1)
        now = time.time()
        today_row = stats_days(ap).get(today_key(ap)) or {}
        for m, t in self.tiles.items():
            on = m in enabled
            if t["var"].get() != on:
                t["var"].set(on)
            ts = ap.schedule.get(m)
            if not on:
                state, txt = "off", "Išjungtas"
            elif m == running:
                state, txt = "run", "Vyksta dabar"
            elif ctl.takeover:
                state, txt = "wait", "Laukia, kol baigsi"
            elif ctl.paused:
                state, txt = "wait", "Pristabdyta"
            elif not ts or ts <= now + 30:
                state, txt = "ok", "Netrukus"
            else:
                lt = time.localtime(ts)
                if time.strftime("%Y-%m-%d", lt) == time.strftime("%Y-%m-%d"):
                    txt = f"Kitas – {time.strftime('%H:%M', lt)}"
                elif ts - now < 2 * 86400:
                    txt = f"Rytoj {time.strftime('%H:%M', lt)}"
                else:
                    txt = time.strftime("%m-%d %H:%M", lt)
                state = "ok"
            keys, unit = M.TODAY.get(m, ([], ""))
            n = sum(float(today_row.get(k, 0) or 0) for k in keys)
            today = f"Šiandien {compact(n)} {unit}" if on and n else ""
            sig = (state, txt, today, th.name)
            if t["state"] == sig:
                continue
            t["state"] = sig
            t["status"].configure(text=txt, fg=p["primary"] if state == "run" else p["muted"])
            t["today"].configure(text=today)
            dotc = {"off": "faint", "run": "primary", "wait": "gold", "ok": "ok"}[state]
            t["dot"].delete("all")
            t["dot"].create_image(0, 0, image=th.rr_image(th.px(8), th.px(8), th.px(4), dotc), anchor="nw")
            t["name"].configure(fg=p["text"] if on else p["muted"])
            t["icon"].configure(fg=p["primary"] if on else p["faint"])
            t["card"].set_border("primary" if state == "run" else "border")

        cfg_preset = self.app.current_preset()
        for pid, b in self.preset_btns.items():
            b.set_kind("primary" if pid == cfg_preset else "secondary")
        self.preset_note.configure(text="GREITI RINKINIAI" if cfg_preset else "GREITI RINKINIAI   ·   INDIVIDUALŪS NUSTATYMAI")

        upcoming = sorted((ts, n) for n, ts in ap.schedule.items() if n in enabled and ts)
        for i, (a, b) in enumerate(self.next_labels):
            if i < len(upcoming):
                ts, n = upcoming[i]
                icon, name, _ = M.MODULES.get(n, ("•", n, ""))
                a.configure(text=f"{icon}  {name}")
                b.configure(text="dabar" if ts <= now + 30 else time.strftime("%H:%M", time.localtime(ts))
                            if ts - now < 20 * 3600 else time.strftime("%m-%d %H:%M", time.localtime(ts)))
            else:
                a.configure(text="Laukiama grafiko…" if not upcoming and i == 0 else "")
                b.configure(text="")


# ----------------------------------------------------------------------------
# Statistika
# ----------------------------------------------------------------------------
class StatsPage(tk.Frame):
    title = "Statistika"
    subtitle = "Uždarbis, pergalės ir dienos rekordai"
    metrics = [
        ("earn_dollars", "Doleriai", "coin", "gold", None),
        ("earn_emerald", "Smaragdai", "gem", "ok", None),
        ("arena_wins", "Arena", "medal", "primary", "arena"),
        ("bp_wins", "Konkursas", "crown", "violet", "bp_compete"),
    ]
    accents = ["gold", "ok", "sky", "primary", "violet", "primary", "gold", "ok", "sky"]

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.th = app, app.th
        th, px = self.th, self.th.px
        th.paint(self, bg="bg")
        self.range = tk.StringVar(value="30")
        self.view = tk.StringVar(value="overview")
        self.metric = 0
        bar = th.paint(tk.Frame(self), bg="bg")
        bar.pack(fill="x", padx=px(24), pady=(px(4), px(4)))
        Segmented(bar, th, self.range, [("7", "7 d."), ("30", "30 d."), ("90", "90 d.")], bg="bg",
                  command=self.refresh).pack(side="left")
        Segmented(bar, th, self.view, [("overview", "Apžvalga"), ("charts", "Grafikai"), ("table", "Lentelė")], bg="bg",
                  command=self.show_view).pack(side="right")

        self.scroll = ScrollFrame(self, th)
        body = th.paint(tk.Frame(self.scroll.body), bg="bg")
        body.pack(fill="both", expand=True, padx=(px(18), px(10)))
        self.body = body

        self.overview = th.paint(tk.Frame(body), bg="bg")
        kpis = th.paint(tk.Frame(self.overview), bg="bg")
        kpis.pack(fill="x", pady=(px(8), px(12)))
        self.kpi = []
        for i, (key, label, icon, color, games) in enumerate(self.metrics):
            kpis.columnconfigure(i, weight=1, uniform="kpi")
            card = Card(kpis, th, padx=12, pady=12)
            card.grid(row=0, column=i, sticky="nsew", padx=px(5))
            c = card.inner
            head = th.paint(tk.Frame(c), bg="surface")
            head.pack(fill="x")
            badge = MetricBadge(head, th, icon, color, 34)
            badge.pack(side="right")
            name = th.paint(tk.Label(head, text=label.upper(), font=th.f["caps"]), bg="surface", fg=color)
            name.pack(side="left")
            value = th.paint(tk.Label(c, text="–", font=th.f["kpi"], anchor="w"), bg="surface", fg="text")
            value.pack(fill="x")
            note = th.paint(tk.Label(c, font=th.f["small"], anchor="w"), bg="surface", fg="muted")
            note.pack(fill="x")
            self.kpi.append((card, value, note, badge))
            card.configure(takefocus=True)
            for event in ("<Return>", "<space>"):
                card.bind(event, lambda e, i=i: self.pick(i))
            card.bind("<FocusIn>", lambda e, c=card: c.set_border("sky"))
            card.bind("<FocusOut>", lambda e: self.style_cards())
            for widget in (card, card.bgc, c, head, badge, name, value, note):
                widget.configure(cursor="hand2")
                widget.bind("<Button-1>", lambda e, i=i: self.pick(i))

        feature = Card(self.overview, th)
        feature.pack(fill="x", padx=px(5))
        top = th.paint(tk.Frame(feature.inner), bg="surface")
        top.pack(fill="x", pady=(0, px(8)))
        self.trend_title = th.paint(tk.Label(top, font=th.f["h2"]), bg="surface", fg="text")
        self.trend_title.pack(side="left")
        self.readout = th.paint(tk.Label(top, font=th.f["semi"]), bg="surface", fg="gold")
        self.readout.pack(side="right")
        self.trend = DailyTrend(feature.inner, th, self.show_day)
        self.trend.pack(fill="x")
        self.hint = th.paint(tk.Label(feature.inner, font=th.f["small"]), bg="surface", fg="muted")
        self.hint.pack(pady=(px(6), 0))

        awards = th.paint(tk.Frame(self.overview), bg="bg")
        awards.pack(fill="x", pady=px(12))
        self.awards = []
        for i, (label, icon, color) in enumerate([("Ilgiausia veiklos serija", "bolt", "gold"),
                                                 ("Įvykdyta užduočių", "medal", "ok"),
                                                 ("Surinkta patirties", "crown", "violet")]):
            awards.columnconfigure(i, weight=1, uniform="award")
            card = Card(awards, th, padx=12, pady=12)
            card.grid(row=0, column=i, sticky="nsew", padx=px(5))
            MetricBadge(card.inner, th, icon, color, 38).pack(side="left", padx=(0, px(10)))
            th.paint(tk.Label(card.inner, text=label, font=th.f["small"], anchor="w"),
                     bg="surface", fg="muted").pack(fill="x")
            value = th.paint(tk.Label(card.inner, font=th.f["h2"], anchor="w"), bg="surface", fg=color)
            value.pack(fill="x")
            self.awards.append(value)

        self.grid_frame = th.paint(tk.Frame(body), bg="bg")
        self.charts = []
        for key, title, unit, extra in M.CHARTS:
            card = Card(self.grid_frame, th)
            th.paint(tk.Label(card.inner, text=title, font=th.f["h2"], anchor="w"), bg="surface",
                     fg="text").pack(fill="x")
            sub = th.paint(tk.Label(card.inner, text="", font=th.f["small"], anchor="w"), bg="surface", fg="muted")
            sub.pack(fill="x", pady=(0, px(8)))
            chart = BarChart(card.inner, th, height=140, unit=unit, color=self.accents[len(self.charts)])
            chart.pack(fill="x")
            self.charts.append((key, unit, extra, card, sub, chart))
        self.cols = 0
        self.scroll.canvas.bind("<Configure>", self.relayout, add="+")

        # lentelė
        self.table_wrap = th.paint(tk.Frame(self), bg="bg")
        card = Card(self.table_wrap, th)
        card.pack(fill="both", expand=True, padx=px(24), pady=(px(8), px(16)))
        self.sort_column, self.descending = "day", True
        self.columns = [("Diena", "day")] + [(title, key) for key, title, *_ in M.CHARTS]
        self.style = ttk.Style(self)
        self.style.theme_use("clam")
        self.table = ttk.Treeview(card.inner, show="headings", style="Stats.Treeview", selectmode="browse",
                                  columns=[key for _, key in self.columns])
        for title, key in self.columns:
            self.table.column(key, width=max(px(110), th.f["semi_small"].measure(title)+px(34)),
                              stretch=False, anchor="center")
        for axis, side in [("x", "bottom"), ("y", "right")]:
            bar = ttk.Scrollbar(card.inner, orient="horizontal" if axis=="x" else "vertical",
                                command=getattr(self.table, axis+"view"))
            bar.pack(side=side, fill=axis)
            self.table.configure(**{axis+"scrollcommand": bar.set})
        self.table.pack(fill="both", expand=True)
        th.register(self)
        self.retheme()
        self.show_view()

    def retheme(self):
        th, p = self.th, self.th.p
        for axis in ("Horizontal", "Vertical"):
            style = f"{axis}.TScrollbar"
            self.style.configure(style, background=p["border"], troughcolor=p["surface"],
                                 arrowcolor=p["muted"], bordercolor=p["surface"],
                                 lightcolor=p["surface"], darkcolor=p["surface"])
            self.style.map(style, background=[("active", p["faint"])])
        self.style.configure("Stats.Treeview", background=p["surface"], fieldbackground=p["surface"],
                             foreground=p["text"], font=th.f["body"], rowheight=th.px(32), borderwidth=0)
        self.style.map("Stats.Treeview", background=[("selected", p["sel"])], foreground=[("selected", p["text"])])
        self.style.configure("Stats.Treeview.Heading", font=th.f["semi_small"], background=p["surface2"],
                             foreground=p["text"], padding=th.px(6), relief="flat", borderwidth=0)
        self.style.map("Stats.Treeview.Heading", background=[("active", p["nav_active"])])
        self.style.configure("Stats.Treeview.Heading", bordercolor=p["surface"], lightcolor=p["surface"],
                             darkcolor=p["surface"])
        self.table.tag_configure("stripe", background=p["surface2"])
        self.show_day(self.trend.selected)

    def style_cards(self):
        for i, (card, *_) in enumerate(self.kpi):
            card.set_border(self.metrics[i][3] if self.metric == i else "border")

    def pick(self, index):
        self.metric = index
        self.style_cards()
        if self.app.ap is None:
            return
        key, _, _, accent, _ = self.metrics[index]
        title = next(title for k, title, *_ in M.CHARTS if k == key)
        self.trend_title.configure(text=f"{title} per dieną")
        self.trend.set_series([(day, (row.get(key) or 0) if row is not None else None)
                               for day, row in self.rows], accent)
        self.show_day(self.trend.selected)

    def show_day(self, index):
        if index is None:
            self.readout.configure(text="")
            return
        key, _, _, color, games = self.metrics[self.metric]
        day, value = self.trend.data[index]
        text = full(value) if value is not None else "Nėra įrašo"
        if games and value is not None:
            text += f" iš {full(self.rows[index][1].get(games, 0))}"
        label = "★  Rekordas  ·  " if index == self.trend.peak and value else ""
        self.readout.configure(text=f"{label}{day}   ·   {text}", fg=self.th.p[color])

    def relayout(self, e=None):
        px = self.th.px
        w = self.scroll.canvas.winfo_width()
        cols = 3 if w > px(1000) else 2 if w > px(620) else 1
        if cols == self.cols:
            return
        self.cols = cols
        for i in range(3):
            self.grid_frame.columnconfigure(i, weight=1 if i < cols else 0, uniform="ch" if i < cols else "")
        for i, (*_, card, sub, chart) in enumerate(self.charts):
            card.grid(row=i // cols, column=i % cols, sticky="nsew", padx=px(5), pady=px(5))

    def show_view(self):
        view = self.view.get()
        self.overview.pack_forget()
        self.grid_frame.pack_forget()
        if view == "table":
            self.scroll.pack_forget()
            self.table_wrap.pack(fill="both", expand=True)
        else:
            self.table_wrap.pack_forget()
            self.scroll.pack(fill="both", expand=True)
            frame = self.overview if view == "overview" else self.grid_frame
            frame.pack(fill="x", pady=(0, self.th.px(12)))
            self.scroll.yview_moveto(0)
        self.refresh()

    def refresh(self):
        ap = self.app.ap
        if ap is None:
            return
        n = int(self.range.get())
        days = stats_days(ap)
        self.rows = [(day, days.get(day)) for day, *_ in series(ap, "clicks", n)]
        if self.view.get() == "table":
            self.fill_table()
            return
        if self.view.get() == "overview":
            recorded = [row for day, row in self.rows if row is not None]

            self.hint.configure(text=f"Dienų su įrašais: {len(recorded)} iš {n}   ·   Pasirink kortelę viršuje")

            def total(key):
                return sum(float(row.get(key) or 0) for row in recorded)

            for i, (key, _, _, _, games) in enumerate(self.metrics):
                _, value, note, badge = self.kpi[i]
                count = total(key)
                if games:
                    played = total(games)
                    badge.set(count, played)
                    value.configure(text=f"{count/played:.0%}" if played else "–")
                    note.configure(text=f"Pergalių: {full(count)} iš {full(played)}" if played else "Nedalyvauta")
                else:
                    value.configure(text=compact(count) if recorded else "–")
                    note.configure(text=f"Vid. {compact(count/len(recorded))} per dieną" if recorded else "Nėra įrašų")
            streak = longest = 0
            for day, row in self.rows:
                streak = streak+1 if row and row.get("clicks", 0) else 0
                longest = max(streak, longest)
            for label, text in zip(self.awards, (f"{longest} d.", full(total("quests")), full(total("earn_exp")))):
                label.configure(text=text if recorded else "–")
            self.pick(self.metric)
            return

        has_records = any(row is not None for _, row in self.rows)
        for key, unit, extra, card, sub, chart in self.charts:
            data = []
            for day, row in self.rows:
                if row is None:
                    data.append((day, None, None))
                    continue
                games = row.get(extra) if extra else None
                info = f"iš {full(games)} " + ("kovų" if extra == "arena" else "dalyvavimų") if games else None
                data.append((day, row.get(key) or 0, info))
            vals = [float(v or 0) for _, v, _ in data]
            best = max(range(len(vals)), key=lambda i: vals[i]) if any(vals) else None
            tot = sum(vals)
            summary = f"Iš viso {compact(tot)}"
            if best is not None:
                summary += f"  ·  ★ {chart.label(data[best][0])}: {compact(vals[best])}"
            sub.configure(text=summary if has_records else "Nėra įrašų")
            chart.set_data(data if has_records else [])

    def sort_by(self, key):
        self.descending = not self.descending if self.sort_column == key else True
        self.sort_column = key
        self.fill_table()
        self.table.yview_moveto(0)

    def fill_table(self):
        tree = self.table
        for title, key in self.columns:
            arrow = (" ↓" if self.descending else " ↑") if key == self.sort_column else ""
            tree.heading(key, text=title+arrow, command=lambda k=key: self.sort_by(k))
        rows = list(self.rows)
        if self.sort_column == "day":
            rows.sort(key=lambda pair: pair[0], reverse=self.descending)
        else:
            rows.sort(key=lambda pair: (pair[1] or {}).get(self.sort_column) or 0, reverse=self.descending)
            rows.sort(key=lambda pair: pair[1] is None)
        existing = set(tree.get_children())
        for i, (day, row) in enumerate(rows):
            values = [day]+[full(row.get(key, 0)) if row is not None else "–" for _, key in self.columns[1:]]
            if day in existing:
                existing.remove(day)
                tree.move(day, "", i)
            else:
                tree.insert("", i, iid=day)
            tree.item(day, values=values, tags=("stripe",) if i%2 else ())
        for day in existing:
            tree.delete(day)


# ----------------------------------------------------------------------------
# Nustatymai (rinkiniai, ribos, modulių parinktys, programa) – pakeitimai galioja iš karto
# ----------------------------------------------------------------------------
class SettingsPage(tk.Frame):
    title = "Nustatymai"
    subtitle = "Pakeitimai įsigalioja iš karto"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.th, self.ap = app, app.th, app.ap
        th, px = self.th, self.th.px
        th.paint(self, bg="bg")
        self.loading = False
        self.apply_job = None
        self.en = {m: tk.BooleanVar() for m in M.MODULES}
        self.v = {}
        self.stats = {k: tk.BooleanVar() for k, _ in M.FP_STATS}
        self.decks = {i: tk.BooleanVar() for i in range(1, 21)}
        for fields in list(M.FIELDS.values()) + [M.GLOBAL_FIELDS]:
            for kind, key, _, _ in fields:
                if kind == "bool":
                    self.v[key] = tk.BooleanVar()
                elif kind in ("int", "choice"):
                    self.v[key] = tk.StringVar()
        self.preset_cards, self.module_cards = {}, {}
        self.rows, self.module_boxes = {}, {}   # parinkčių eilutės (rodomos tik kai reikia) ir modulių parinkčių dėžės

        self.scroll = ScrollFrame(self, th)
        self.scroll.pack(fill="both", expand=True, padx=(px(14), px(8)))
        body = th.paint(tk.Frame(self.scroll.body), bg="bg")
        body.pack(fill="both", expand=True, padx=(px(6), px(10)))

        presets = section_title(body, th, "Greiti rinkiniai", top=6)
        row = th.paint(tk.Frame(body), bg="bg")
        row.pack(fill="x")
        for i, p in enumerate(M.PRESETS):
            row.columnconfigure(i, weight=1, uniform="presets")
            self.preset_card(row, p).grid(row=0, column=i, sticky="nsew", padx=px(5))

        limits = section_title(body, th, "Bendros ribos")
        card = Card(body, th)
        card.pack(fill="x", padx=px(5))
        grid = th.paint(tk.Frame(card.inner), bg="surface")
        grid.pack(fill="x")
        self.fields(grid, M.GLOBAL_FIELDS, "surface")
        th.paint(tk.Label(card.inner, text="Deimantų robotas niekada neleidžia – nei su ribomis, nei be jų.",
                          font=th.f["small"], anchor="w"), bg="surface", fg="muted").pack(fill="x", pady=(px(8), 0))

        modules = section_title(body, th, "Modulių parinktys")
        for group, mods in M.GROUPS:
            for m in mods:
                if m in M.FIELDS:
                    self.module_card(body, m)

        program = section_title(body, th, "Programa")
        jump_menu(self, th, self.scroll, [("Rinkiniai", presets), ("Bendros ribos", limits),
                                         ("Modulių parinktys", modules), ("Programa", program)])
        card = Card(body, th)
        card.pack(fill="x", padx=px(5), pady=(0, px(20)))
        g = th.paint(tk.Frame(card.inner), bg="surface")
        g.pack(fill="x")
        g.columnconfigure(1, weight=1)
        self.theme_var = tk.StringVar(value=th.name)
        self.browser_var = tk.StringVar(value="shown")
        self.autostart_var = tk.BooleanVar(value=bool(app.autostart_on()))
        rows = [
            ("Išvaizda", Segmented(g, th, self.theme_var, [("dark", "Tamsi"), ("light", "Šviesi")], bg="surface",
                                   command=lambda: app.set_theme(self.theme_var.get()))),
            ("Naršyklės langas", Segmented(g, th, self.browser_var, [("shown", "Matomas"), ("hidden", "Paslėptas")],
                                           bg="surface", command=self.browser_changed)),
            ("Paleisti kartu su Windows", Switch(g, th, self.autostart_var, bg="surface",
                                                 command=lambda: app.set_autostart(self.autostart_var.get()))),
            ("Versija", self.version_row(g)),
        ]
        for r, (label, w) in enumerate(rows):
            th.paint(tk.Label(g, text=label, font=th.f["body"], anchor="w"), bg="surface", fg="text").grid(
                row=r, column=0, sticky="w", padx=(0, px(18)), pady=px(5))
            w.grid(row=r, column=1, sticky="w", pady=px(5))
        th.paint(tk.Label(card.inner, text="„Perimti kontrolę“ sustabdo robotą ir atidaro žaidimą naršyklėje. "
                                           "Robotas tęsia pats, kai uždarai kortelę arba "
                                           f"{getattr(app.ap, 'TAKEOVER_IDLE_MIN', 20)} min. nieko nedarai.",
                          font=th.f["small"], anchor="w", justify="left", wraplength=px(640)),
                 bg="surface", fg="muted").pack(fill="x", pady=(px(8), 0))
        th.register(self)

    # ----- dalys -----
    def version_row(self, parent):
        import autopanele_atnaujinimas as upd
        th, px = self.th, self.th.px
        f = th.paint(tk.Frame(parent), bg="surface")
        on = upd.enabled()
        th.paint(tk.Label(f, text=f"v{getattr(self.ap, 'VERSION', '?')}" + ("" if on else " · atnaujinimai neįjungti"),
                          font=th.f["body"]), bg="surface", fg="text" if on else "muted").pack(side="left")
        if on:
            RoundButton(f, th, "Tikrinti atnaujinimus", lambda: self.app.check_updates(manual=True),
                        bg="surface", pady=5).pack(side="left", padx=(px(12), 0))
        return f

    def preset_card(self, parent, p):
        th, px = self.th, self.th.px
        card = Card(parent, th, border="border")
        c = card.inner
        icon = th.paint(tk.Label(c, text=p["icon"], font=th.f["icon"], anchor="w"), bg="surface", fg="text")
        icon.pack(fill="x")
        name = th.paint(tk.Label(c, text=p["name"], font=th.f["h2"], anchor="w"), bg="surface", fg="text")
        name.pack(fill="x", pady=(px(2), 0))
        desc = th.paint(tk.Label(c, text=p["desc"], font=th.f["small"], anchor="w", justify="left",
                                 wraplength=px(230)), bg="surface", fg="muted")
        desc.pack(fill="x", pady=(px(2), 0))
        c.bind("<Configure>", lambda e: desc.configure(wraplength=max(px(120), e.width)), add="+")
        card.bind_click(lambda e, p=p: self.app.use_preset(p))
        card.configure(takefocus=True)
        for event in ("<Return>", "<space>"):
            card.bind(event, lambda e: self.app.use_preset(p))
        card.bind("<FocusIn>", lambda e: card.set_border("sky"))
        card.bind("<FocusOut>", lambda e: self.refresh())
        for w in (icon, name, desc):
            w.bind("<Button-1>", lambda e, p=p: self.app.use_preset(p))
            w.configure(cursor="hand2")
        self.preset_cards[p["id"]] = card
        return card

    def module_card(self, parent, m):
        th, px = self.th, self.th.px
        icon, name, desc = M.MODULES[m]
        card = Card(parent, th)
        card.pack(fill="x", padx=px(5), pady=px(5))
        top = th.paint(tk.Frame(card.inner), bg="surface")
        top.pack(fill="x")
        Switch(top, th, self.en[m], bg="surface",
               command=lambda: self.app.set_module(m, self.en[m].get())).pack(side="right")
        th.paint(tk.Label(top, text=icon, font=th.f["icon"]), bg="surface", fg="primary").pack(side="left")
        txt = th.paint(tk.Frame(top), bg="surface")
        txt.pack(side="left", fill="x", expand=True, padx=(px(10), 0))
        th.paint(tk.Label(txt, text=name, font=th.f["h2"], anchor="w"), bg="surface", fg="text").pack(fill="x")
        th.paint(tk.Label(txt, text=desc, font=th.f["small"], anchor="w"), bg="surface", fg="muted").pack(fill="x")
        box = th.paint(tk.Frame(card.inner), bg="surface")
        box.pack(fill="x", pady=(px(12), 0))
        grid = th.paint(tk.Frame(box), bg="surface")
        grid.pack(fill="x")
        self.fields(grid, M.FIELDS[m], "surface")
        if m == "renginys":
            self.events_note = th.paint(tk.Label(box, text="", font=th.f["small"], anchor="w", justify="left",
                                                 wraplength=px(640)), bg="surface", fg="muted")
            self.events_note.pack(fill="x", pady=(px(6), 0))
            box.bind("<Configure>", lambda e: self.events_note.configure(wraplength=max(px(120), e.width)), add="+")
        self.module_boxes[m] = box
        self.module_cards[m] = card

    def fields(self, grid, fields, bg):
        th, px = self.th, self.th.px
        grid.columnconfigure(2, weight=1)
        for r, (kind, key, label, extra) in enumerate(fields):
            before = set(grid.grid_slaves())
            self._field(grid, r, kind, key, label, extra, bg)
            self.rows[key] = [w for w in grid.grid_slaves() if w not in before]

    def _field(self, grid, r, kind, key, label, extra, bg):
        th, px = self.th, self.th.px
        pad = (px(4), px(4))
        if kind == "bool":
            Switch(grid, th, self.v[key], bg=bg, command=self.changed).grid(row=r, column=1, sticky="w", pady=pad)
            th.paint(tk.Label(grid, text=label, font=th.f["body"], anchor="w"), bg=bg, fg="text").grid(
                row=r, column=2, sticky="w", padx=(px(10), 0))
            return
        th.paint(tk.Label(grid, text=label, font=th.f["body"], anchor="w"), bg=bg, fg="text").grid(
            row=r, column=0, sticky="nw" if kind == "decks" else "w", padx=(0, px(16)), pady=pad)
        if kind == "int":
            e = number_entry(grid, th, self.v[key])
            e.grid(row=r, column=1, sticky="w", pady=pad, ipady=px(4))
            e.bind("<FocusOut>", lambda ev: self.changed(), add="+")
            e.bind("<Return>", lambda ev: (self.focus_set(), self.changed()))
            if extra:
                th.paint(tk.Label(grid, text=extra, font=th.f["small"], anchor="w"), bg=bg, fg="muted").grid(
                    row=r, column=2, sticky="w", padx=(px(8), 0))
        elif kind == "choice":
            Segmented(grid, th, self.v[key], extra, bg=bg, command=self.changed).grid(
                row=r, column=1, columnspan=2, sticky="w", pady=pad)
        elif kind == "stats":
            Chips(grid, th, self.stats, M.FP_STATS, bg=bg, command=self.changed).grid(
                row=r, column=1, columnspan=2, sticky="w", pady=pad)
        elif kind == "decks":
            wrap = th.paint(tk.Frame(grid), bg=bg)
            wrap.grid(row=r, column=1, columnspan=2, sticky="w", pady=pad)
            Chips(wrap, th, self.decks, [(i, str(i)) for i in range(1, 21)], bg=bg, columns=10,
                  command=self.changed, font="semi_small").pack(anchor="w")
            th.paint(tk.Label(wrap, text="Pažymėk kelias – robotas jas naudos paeiliui. Užrakintas "
                                         "(per aukšto lygio) praleis.", font=th.f["small"], anchor="w"),
                     bg=bg, fg="muted").pack(anchor="w", pady=(px(2), 0))

    # ----- duomenys -----
    def load(self):
        if self.app.ap is None:
            return
        self.ap = self.app.ap
        cfg = M.read_current(self.ap)
        self.loading = True
        try:
            for m, var in self.en.items():
                var.set(m in cfg["enabled"])
            for key, var in self.v.items():
                val = cfg.get(key)
                if isinstance(var, tk.BooleanVar):
                    var.set(bool(val))
                elif isinstance(val, int) and not isinstance(val, bool):
                    var.set(fmt_int(val))
                else:
                    var.set(val if val is not None else "")
            for k, var in self.stats.items():
                var.set(k in (cfg.get("fp_stats") or []))
            for i, var in self.decks.items():
                var.set(i in (cfg.get("cards_decks") or []))
            self.theme_var.set(self.th.name)
            self.browser_var.set("hidden" if self.ap.ctl.headless else "shown")
            self.autostart_var.set(bool(self.app.autostart_on()))
        finally:
            self.loading = False
        self.refresh()

    def collect(self):
        cfg = M.read_current(self.ap)   # įjungti moduliai ir visa kita – kaip dabar
        errors = []
        for fields in list(M.FIELDS.values()) + [M.GLOBAL_FIELDS]:
            for kind, key, label, _ in fields:
                if kind == "int":
                    n = parse_int(self.v[key].get())
                    if n is None:
                        errors.append(label)
                    else:
                        cfg[key] = n
                elif kind == "bool":
                    cfg[key] = bool(self.v[key].get())
                elif kind == "choice":
                    cfg[key] = self.v[key].get()
        cfg["fp_stats"] = [k for k, _ in M.FP_STATS if self.stats[k].get()]
        cfg["cards_decks"] = [i for i, v in self.decks.items() if v.get()]
        if cfg["fp_mode"] == "asim" and not cfg["fp_stats"]:
            errors.append("pasirink bent vieną mados taškų statą")
        return cfg, errors

    def update_visibility(self):
        """Rodo tik tas parinktis, kurios dabar ką nors keičia (pvz. dolerių ribą – tik kai sukama už dolerius)."""
        if self.app.ap is None:
            return
        enabled = {m for m, var in self.en.items() if var.get()}   # kaip rodo jungikliai
        for m, box in self.module_boxes.items():
            want = m in enabled
            if want != bool(box.winfo_manager()):
                if want:
                    box.pack(fill="x", pady=(self.th.px(12), 0))
                else:
                    box.pack_forget()
        events = M.active_events(self.app.ap)
        hidden_events = 0
        for key, widgets in self.rows.items():
            show = True
            if key in M.SHOW_IF:
                other, value = M.SHOW_IF[key]
                var = self.v.get(other)
                cur = var.get() if var is not None else None
                show = (bool(cur) == value) if isinstance(value, bool) else (cur == value)
            if key in M.EVENT_FIELDS and events is not None and M.EVENT_FIELDS[key] not in events:
                show = False
                hidden_events += 1
            for w in widgets:
                if show and not w.winfo_manager():
                    w.grid()
                elif not show and w.winfo_manager():
                    w.grid_remove()
        note = getattr(self, "events_note", None)
        if note is not None:
            lines = [M.event_catalog_text(self.app.ap)]
            if hidden_events:
                lines.append("Rodomos tik dabar vykstančių renginių ribos – kitos atsiras, kai renginys prasidės.")
            note.configure(text="\n".join(line for line in lines if line))

    def changed(self):
        self.update_visibility()
        if self.loading:
            return
        if self.apply_job:
            self.after_cancel(self.apply_job)
        self.apply_job = self.after(350, self.apply_now)

    def apply_now(self):
        self.apply_job = None
        if self.app.ap is None:
            return
        cfg, errors = self.collect()
        if errors:
            self.app.toast("Patikrink: " + ", ".join(errors), "warn")
            return
        notes = M.apply(self.ap, cfg)
        if notes:
            self.ap.log.info("Nustatymai pakeisti:\n%s", "\n".join("    • " + n for n in notes))
            self.app.toast("Išsaugota: " + notes[0] + (f" (+{len(notes) - 1})" if len(notes) > 1 else ""))
        self.refresh()

    def browser_changed(self):
        want_hidden = self.browser_var.get() == "hidden"
        if self.app.ap and self.app.ap.ctl.headless != want_hidden:
            self.app.toggle_browser()
        self.after(300, self.load_browser_var)

    def load_browser_var(self):
        if self.app.ap is not None:
            self.browser_var.set("hidden" if self.app.ap.ctl.headless else "shown")

    def refresh(self):
        if self.app.ap is None:
            return
        cfg = M.read_current(self.app.ap)
        for m, var in self.en.items():
            on = m in cfg["enabled"]
            if var.get() != on:
                var.set(on)
        self.update_visibility()
        current = M.matching_preset(cfg)
        for pid, card in self.preset_cards.items():
            card.set_border("sky" if card.focus_get() == card else "primary" if pid == current else "border")

    def retheme(self):
        self.refresh()

    def focus_module(self, m):
        card = self.module_cards.get(m)
        if card is None:
            return
        self.scroll.scroll_to(card)
        card.set_border("primary")
        self.after(1800, lambda: card.set_border("border"))


# ----------------------------------------------------------------------------
# Žurnalas (kaip terminale) su komandų laukeliu
# ----------------------------------------------------------------------------
class LogPage(tk.Frame):
    title = "Žurnalas"
    subtitle = "Roboto pranešimai ir komandos"

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app, self.th = app, app.th
        th, px = self.th, self.th.px
        th.paint(self, bg="bg")
        quick = th.paint(tk.Frame(self), bg="bg")
        quick.pack(fill="x", padx=px(20), pady=(px(2), px(8)))
        for text, cmd in (("Būsena", "b"), ("Tvarkaraštis", "b"), ("Statistika", "s"), ("Ekonomika", "e"),
                          ("Dienos", "dienos"), ("Savaitės", "savaite"), ("Visos komandos", "?")):
            if text == "Tvarkaraštis":
                continue
            RoundButton(quick, th, text, lambda c=cmd: app.send(c), kind="secondary", font="small",
                        padx=11, pady=5).pack(side="left", padx=(0, px(6)))

        cmd = th.paint(tk.Frame(self), bg="bg")
        cmd.pack(side="bottom", fill="x", padx=px(20), pady=(px(10), px(14)))
        RoundButton(cmd, th, "Siųsti", app.on_enter, kind="primary").pack(side="right", padx=(px(8), 0))
        self.entry = tk.Entry(cmd, font=th.f["mono"], relief="flat", highlightthickness=1)
        th.paint(self.entry, bg="input_bg", fg="text", insertbackground="primary", highlightbackground="border",
                 highlightcolor="primary", selectbackground="sel", selectforeground="text")
        self.entry.pack(side="left", fill="x", expand=True, ipady=px(7))
        self.hint = th.paint(tk.Label(cmd, text="komanda, pvz. b – būsena, ? – visos", font=th.f["small"]),
                             bg="input_bg", fg="time")
        self.hint.place(in_=self.entry, relx=1.0, rely=0.5, x=-px(10), anchor="e")
        self.entry.bind("<KeyRelease>", lambda e: self.update_hint())

        card = Card(self, th, fill="log_bg", padx=6, pady=6)
        card.pack(fill="both", expand=True, padx=px(20))
        self.text = tk.Text(card.inner, font=th.f["mono"], relief="flat", wrap="word", bd=0, height=8, padx=px(10),
                            pady=px(6), state="disabled", cursor="arrow", spacing1=px(1), spacing3=px(1))
        th.paint(self.text, bg="log_bg", fg="text", insertbackground="text", selectbackground="sel",
                 selectforeground="text")
        self.text.pack(fill="both", expand=True)
        self.text.bind("<Button-1>", lambda e: self.text.focus_set())
        self.style()
        th.register(self)

    def retheme(self):
        self.style()

    def style(self):
        p = self.th.p
        self.text.tag_configure("time", foreground=p["time"])
        self.text.tag_configure("echo", foreground=p["primary"])
        self.text.tag_configure("warn", foreground=p["warn"])
        self.text.tag_configure("gold", foreground=p["gold"])

    def update_hint(self):
        if self.entry.get() or self.entry.cget("show"):
            self.hint.place_forget()
        else:
            self.hint.place(in_=self.entry, relx=1.0, rely=0.5, x=-self.th.px(10), anchor="e")
