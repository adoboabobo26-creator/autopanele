"""Bendros spalvos, piktogramos ir skaičių formatavimas."""
import math
from PIL import Image, ImageDraw

# SuperPanelės spalvos: rožinė + auksas
THEMES = {
    "dark": {
        "bg": "#151321", "surface": "#211e30", "surface2": "#302b43", "border": "#41394f",
        "text": "#fff5f4", "muted": "#c4bace", "primary": "#ff819a", "primary_hover": "#ffa6ae",
        "on_primary": "#321222", "violet": "#b7a2ff", "sky": "#87cbff", "gold": "#ffc77e", "input_bg": "#191625", "log_bg": "#110f1b",
        "ok": "#59dfbc", "warn": "#ffa45c", "switch_off": "#514863", "sel": "#5a2d4a", "time": "#a796b1",
        "secondary_hover": "#433856", "sidebar": "#191624", "nav_active": "#46283e", "grid": "#383349",
        "track": "#39334b", "faint": "#6f5468", "banner": "#3b1f36",
        "surface_top": "#272338", "tile_hover": "#2c2740", "soft_border": "#7d4560", "primary2": "#ff9a8b", "side_top": "#221c31", "gold_fill": "#ffc77e",
    },
    "light": {
        "bg": "#faf6f9", "surface": "#ffffff", "surface2": "#f6ebf2", "border": "#ebdbe4",
        "text": "#3a1d2d", "muted": "#75596c", "primary": "#bb2859", "primary_hover": "#c42a68",
        "on_primary": "#ffffff", "violet": "#7552bd", "sky": "#216eaa", "gold": "#936015", "input_bg": "#fffafd", "log_bg": "#fffbfd",
        "ok": "#15734f", "warn": "#a84a10", "switch_off": "#e6cad7", "sel": "#f7c4da", "time": "#b48aa2",
        "secondary_hover": "#fbd3e4", "sidebar": "#ffffff", "nav_active": "#fde3ee", "grid": "#f3dbe6",
        "track": "#f6dbe7", "faint": "#d3b0c2", "banner": "#fde0ec",
        "surface_top": "#ffffff", "tile_hover": "#fff3f9", "soft_border": "#eea9c5", "primary2": "#a02c80", "side_top": "#fff1f7", "gold_fill": "#d9992b",
    },
}

SS = 4  # kiek kartų didesnis piešinys prieš sumažinant (glotniems kraštams)


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    ca, cb = rgb(a), rgb(b)
    return "#%02x%02x%02x" % tuple(int(ca[i] + (cb[i] - ca[i]) * t) for i in range(3))


def draw_icon(name, size, color):
    n = size * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = n / 24
    sw = max(SS * 1.6, u * 2.0)   # linijos storis
    col = rgb(color) + (255,)

    def P(x, y):
        return (x * u, y * u)

    def dot(x, y, r):
        d.ellipse((x * u - r, y * u - r, x * u + r, y * u + r), fill=col)

    def line(*pts):
        pts = [P(*p) for p in pts]
        d.line(pts, fill=col, width=int(sw), joint="curve")
        for x, y in (pts[0], pts[-1]):
            d.ellipse((x - sw / 2, y - sw / 2, x + sw / 2, y + sw / 2), fill=col)

    def rrect(x1, y1, x2, y2, r, filled=False):
        box = (x1 * u, y1 * u, x2 * u, y2 * u)
        if filled:
            d.rounded_rectangle(box, r * u, fill=col)
        else:
            d.rounded_rectangle(box, r * u, outline=col, width=int(sw))

    def circle(x, y, r, filled=False):
        box = (x * u - r * u, y * u - r * u, x * u + r * u, y * u + r * u)
        if filled:
            d.ellipse(box, fill=col)
        else:
            d.ellipse(box, outline=col, width=int(sw))

    if name == "gem":
        line((2, 9), (7, 4), (17, 4), (22, 9), (12, 21), (2, 9), (22, 9))
        line((10, 4), (8, 9), (12, 21), (16, 9), (14, 4))
    elif name == "coin":
        circle(12, 12, 10)
        line((15, 8), (10, 8), (8.5, 10), (10, 12), (14, 12), (15.5, 14), (14, 16), (9, 16))
        line((12, 6), (12, 8))
        line((12, 16), (12, 18))
    elif name == "medal":
        circle(12, 9, 7)
        circle(12, 9, 3, True)
        line((7, 14), (5, 22), (12, 18), (19, 22), (17, 14))
    elif name == "crown":
        line((5, 17), (2, 6), (8, 10), (12, 3), (16, 10), (22, 6), (19, 17), (5, 17))
        line((6, 21), (18, 21))
    elif name == "grid":
        for x, y in ((3, 3), (13.5, 3), (3, 13.5), (13.5, 13.5)):
            rrect(x, y, x + 7.5, y + 7.5, 2.2)
    elif name == "browser":
        rrect(2, 4, 22, 20, 2.5)
        line((3, 9), (21, 9))
        dot(5.5, 6.5, .8)
        dot(8.5, 6.5, .8)
    elif name == "expand":
        for x, y, a, b in ((3, 4, 1, 1), (21, 4, -1, 1), (3, 20, 1, -1), (21, 20, -1, -1)):
            line((x+5*a, y), (x, y), (x, y+5*b))
    elif name == "external":
        line((11, 5), (4, 5), (4, 20), (19, 20), (19, 13))
        line((13, 3), (21, 3), (21, 11))
        line((21, 3), (10, 14))
    elif name == "chart":
        line((4, 20.5), (20, 20.5))
        for x, top in ((6, 12), (12, 5), (18, 9)):
            rrect(x - 1.8, top, x + 1.8, 17.5, 1.2, filled=True)
    elif name == "sliders":
        for y, k in ((6, 15), (12, 8), (18, 13)):
            line((3.5, y), (20.5, y))
            circle(k, y, 2.6, filled=True)
    elif name == "terminal":
        rrect(2.5, 4, 21.5, 20, 3)
        line((7, 9.5), (10, 12), (7, 14.5))
        line((12.5, 15), (17, 15))
    elif name == "sun":
        circle(12, 12, 4)
        for k in range(8):
            a = k * math.pi / 4
            line((12 + 7.2 * math.cos(a), 12 + 7.2 * math.sin(a)), (12 + 9.2 * math.cos(a), 12 + 9.2 * math.sin(a)))
    elif name == "moon":
        circle(11.5, 12.5, 8.5, filled=True)
        cut = Image.new("L", (n, n), 0)
        ImageDraw.Draw(cut).ellipse((14.5 * u - 7.5 * u, 8 * u - 7.5 * u, 14.5 * u + 7.5 * u, 8 * u + 7.5 * u),
                                    fill=255)
        im.paste((0, 0, 0, 0), mask=cut)
    elif name == "pause":
        rrect(6, 4.5, 10, 19.5, 1.6, filled=True)
        rrect(14, 4.5, 18, 19.5, 1.6, filled=True)
    elif name == "play":
        d.polygon([P(8, 4.5), P(20, 12), P(8, 19.5)], fill=col)
        d.line([P(8, 4.5), P(20, 12), P(8, 19.5), P(8, 4.5)], fill=col, width=int(sw * 1.2), joint="curve")
    elif name == "bolt":
        d.polygon([P(13.5, 2), P(4.5, 13.5), P(11, 13.5), P(10, 22), P(19.5, 10), P(13, 10)], fill=col)
    elif name == "gamepad":
        rrect(2, 6.5, 22, 18.5, 6)
        line((6, 12.5), (10, 12.5))
        line((8, 10.5), (8, 14.5))
        circle(15.5, 11.2, 1.3, filled=True)
        circle(17.8, 13.8, 1.3, filled=True)
    elif name == "hand_back":   # rodyklė atgal (grąžinti robotui)
        line((9, 6), (4, 11), (9, 16))
        line((4, 11), (14, 11))
        d.arc((10 * u, 11 * u - 0.01, 20 * u, 21 * u), 270, 90, fill=col, width=int(sw))
        line((15, 21), (12, 21))
    elif name == "power":
        d.arc((5 * u, 5.5 * u, 19 * u, 19.5 * u), -50, 230, fill=col, width=int(sw))
        line((12, 3), (12, 11.5))
    elif name == "gear":
        teeth = []
        for k in range(8):
            for da, r in ((-0.27, 7), (-0.17, 9.8), (0.17, 9.8), (0.27, 7)):
                a = k * math.pi / 4 + da
                teeth.append((12 + r * math.cos(a), 12 + r * math.sin(a)))
        line(*teeth, teeth[0], teeth[1])
        circle(12, 12, 3)
    elif name in ("eye", "eye_off"):
        top = [(2 + i, 12 - 6.3 * math.sin(math.pi * i / 20)) for i in range(21)]
        line(*top, *[(x, 24 - y) for x, y in reversed(top)])
        circle(12, 12, 3, filled=True)
        if name == "eye_off":
            line((4, 3.5), (20, 20.5))
    elif name == "swords":
        for m in (lambda x: x, lambda x: 24 - x):
            line((m(4.5), 3.5), (m(20), 19))
            line((m(13.5), 18.5), (m(19), 13))
    elif name == "trophy":
        line((7, 3.5), (17, 3.5), (16.6, 9.5), (14.8, 12.6), (12, 13.8), (9.2, 12.6), (7.4, 9.5), (7, 3.5), (17, 3.5))
        for m in (lambda x: x, lambda x: 24 - x):
            line((m(7), 5.5), (m(3.2), 5.5), (m(4.2), 9.2), (m(7.6), 10.6))
        line((12, 14), (12, 19))
        line((8, 20.5), (16, 20.5))
    elif name == "gift":
        rrect(3, 7.5, 21, 12, 1.5)
        line((4.8, 12), (4.8, 20.5), (19.2, 20.5), (19.2, 12))
        line((12, 7.5), (12, 20.5))
        for m in (lambda x: x, lambda x: 24 - x):
            line((12, 7.3), (m(9.5), 3.2), (m(6.8), 3.4), (m(6.8), 6), (12, 7.3))
    elif name == "quest":
        rrect(3.5, 3.5, 20.5, 20.5, 4.5)
        line((8, 12.3), (11, 15.2), (16.3, 9))
    elif name == "camera":
        rrect(2.5, 7, 21.5, 20, 3.5)
        line((8, 7.4), (9.6, 4), (14.4, 4), (16, 7.4))
        circle(12, 13.4, 3.8)
    elif name == "house":
        line((2.8, 11.5), (12, 3.8), (21.2, 11.5))
        line((5.3, 10), (5.3, 20.3), (18.7, 20.3), (18.7, 10))
        line((10, 20), (10, 14.5), (14, 14.5), (14, 20))
    elif name == "mask":
        line((4.5, 5), (12, 6.3), (19.5, 5), (19.3, 12), (16.5, 17.5), (12, 20.5), (7.5, 17.5), (4.7, 12), (4.5, 5), (12, 6.3))
        line((8, 10.6), (9.8, 10.6))
        line((14.2, 10.6), (16, 10.6))
        line((9, 14.3), (10.4, 15.7), (13.6, 15.7), (15, 14.3))
    elif name == "heart":
        pts = []
        for i in range(61):
            a = 2 * math.pi * i / 60
            pts.append((12 + 0.58 * 16 * math.sin(a) ** 3, 11.3 - 0.58 * (
                13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))))
        line(*pts)
    elif name == "paw":
        for x, y, rx, ry in ((12, 16, 5, 4.2), (5, 11, 2, 2.6), (9.2, 6.3, 2, 2.8), (14.8, 6.3, 2, 2.8), (19, 11, 2, 2.6)):
            d.ellipse(((x - rx) * u, (y - ry) * u, (x + rx) * u, (y + ry) * u), fill=col)
    elif name == "car":
        line((3, 16.5), (3, 12.6), (5.5, 11.3), (7.6, 6), (16.4, 6), (18.5, 11.3), (21, 12.6), (21, 16.5), (3, 16.5), (3, 14))
        line((5.5, 11.3), (18.5, 11.3))
        circle(7.4, 17.3, 2.5, filled=True)
        circle(16.6, 17.3, 2.5, filled=True)
    elif name == "star":
        pts = [(12 + r * math.sin(k * math.pi / 5), 12.7 - r * math.cos(k * math.pi / 5))
               for k in range(10) for r in ((9.8,) if k % 2 == 0 else (4.4,))]
        line(*pts, pts[0], pts[1])
    elif name == "tent":
        line((12, 6.5), (3, 20), (21, 20), (12, 6.5), (3, 20))
        line((12, 6.5), (12, 2.6), (16, 4.1), (12, 5.4))
        line((9.3, 20), (12, 14), (14.7, 20))
    elif name == "cards":
        rrect(8.5, 3, 20.5, 18, 2.5)
        line((4.5, 7), (4.5, 21), (15.5, 21))
        d.polygon([P(14.5, 7), P(17.3, 10.5), P(14.5, 14), P(11.7, 10.5)], fill=col)
    elif name == "slot":
        rrect(2.5, 5, 21.5, 19, 3)
        line((8.8, 5.5), (8.8, 18.5))
        line((15.2, 5.5), (15.2, 18.5))
        for x in (5.7, 12, 18.3):
            circle(x, 12, 1.5, filled=True)
    elif name == "flower":
        for k in range(5):
            a = 2 * math.pi * k / 5 - math.pi / 2
            circle(12 + 5.1 * math.cos(a), 12 + 5.1 * math.sin(a), 3.9)
        circle(12, 12, 2.6, filled=True)
    elif name == "diamond":
        line((12, 2.5), (20.5, 12), (12, 21.5), (3.5, 12), (12, 2.5), (20.5, 12))
        line((8, 12), (12, 7.5), (16, 12))
    elif name == "chevron":
        line((6, 9.5), (12, 15.5), (18, 9.5))
    elif name == "key":
        circle(7.5, 12, 4.6)
        line((12.1, 12), (21.5, 12), (21.5, 16))
        line((17, 12), (17, 15))
    elif name == "check":
        line((5, 12.5), (10, 17), (19, 7))
    elif name == "close":
        line((6, 6), (18, 18))
        line((18, 6), (6, 18))
    elif name == "clock":
        circle(12, 12, 9)
        line((12, 7), (12, 12), (15.5, 14))
    elif name == "sparkle":
        d.polygon([P(12, 2), P(14.2, 9.8), P(22, 12), P(14.2, 14.2), P(12, 22), P(9.8, 14.2), P(2, 12),
                   P(9.8, 9.8)], fill=col)
    elif name == "dice":
        rrect(3.5, 3.5, 20.5, 20.5, 4.5)
        for x, y in ((8.2, 8.2), (15.8, 8.2), (12, 12), (8.2, 15.8), (15.8, 15.8)):
            circle(x, y, 1.5, filled=True)
    elif name == "map":
        line((3, 6), (9, 3.5), (15, 6), (21, 3.5), (21, 18), (15, 20.5), (9, 18), (3, 20.5), (3, 6), (9, 3.5))
        line((9, 3.5), (9, 18))
        line((15, 6), (15, 20.5))
    elif name == "table":
        rrect(3, 4, 21, 20, 2.5)
        line((3, 9.5), (21, 9.5))
        line((3, 14.8), (21, 14.8))
        line((10, 9.5), (10, 20))
    return im.resize((size, size), Image.LANCZOS)

def compact(v):
    """1234 → 1,2 tūkst.; 2_500_000 → 2,5 mln. (trumpai, ašims ir kortelėms)"""
    v = float(v or 0)
    a = abs(v)
    if a >= 1e9:
        s, unit = v / 1e9, " mlrd."
    elif a >= 1e6:
        s, unit = v / 1e6, " mln."
    elif a >= 1e4:
        s, unit = v / 1e3, " tūkst."
    else:
        return f"{v:,.0f}".replace(",", " ") if a >= 10 or v == int(v) else f"{v:.1f}".replace(".", ",")
    txt = f"{s:.1f}".rstrip("0").rstrip(".") if abs(s) < 100 else f"{s:.0f}"
    return txt.replace(".", ",") + unit


def full(v):
    v = float(v or 0)
    return f"{v:,.0f}".replace(",", " ") if v == int(v) or abs(v) >= 100 else f"{v:,.1f}".replace(",", " ").replace(".", ",")


def nice_max(v):
    if v <= 0:
        return 1
    e = 10 ** math.floor(math.log10(v))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if m * e >= v:
            return m * e
    return 10 * e


