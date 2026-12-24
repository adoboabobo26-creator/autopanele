"""Kortelės užvedus pelę: ką parodyti apie dieną, dvikovą, modulį, valiutą ar ženkliuką. Be Qt – tik tekstai ir skaičiai.

Kiekviena funkcija grąžina {title, sub, rows: [(pavadinimas, reikšmė)], frac, foot, icon, tone}; privalomas tik title.
"""
import time
from datetime import date, timedelta
import autopanele_istorija as H
import autopanele_moduliai as M
from autopanele_istorija import lt_plural, num

DAY_KEYS = (("Patirtis", "earn_exp"), ("Doleriai", "earn_dollars"), ("Smaragdai", "earn_emerald"), ("Raktai", "earn_keys"))
SOURCES = {"bp_rewards": "Atsiimti grožio konkurso prizai", "season": "Mados sezono prizai", "quests": "Dienos užduotys ir skrynios",
           "apartment": "Surinktos buto pajamos", "map": "Žemėlapio langeliuose rasti doleriai",
           "cards": "Laimingosios kortos", "cards_event": "Kortų renginys", "achievements": "Pasiekimų prizai"}
MONEY = {"dollars": ("Doleriai", "earn_dollars", "coin", "gold"), "emeralds": ("Smaragdai", "earn_emerald", "gem", "ok"),
         "diamonds": ("Deimantai", "earn_diamonds", "diamond", "sky")}


def percent(part, whole):
    return f"{round(100 * part / whole)} %" if whole else "–"


def of(part, whole):
    return f"{num(part)} iš {num(whole)} ({percent(part, whole)})"


def clock(ts):
    same = time.localtime(ts)[:3] == time.localtime()[:3]
    return time.strftime("%H:%M" if same else "%m-%d %H:%M", time.localtime(ts))


def get(d, key):
    return (d or {}).get(key, 0) or 0


def around(s, today, key):
    """Šiandien, vakar, įprastai, rekordas, iš viso – bendros eilutės bet kuriam skaičiui."""
    days = s["days"]
    yesterday = (date.fromisoformat(today) - timedelta(days=1)).isoformat()
    rows = [("Šiandien", num(get(days.get(today), key)))]
    if days.get(yesterday):
        rows.append(("Vakar", num(get(days[yesterday], key))))
    avg, n = H.usual(s, today, key)
    if n >= 3:
        rows.append(("Įprastai per dieną", num(round(avg))))
    best = max(((get(d, key), name) for name, d in days.items()), default=(0, ""))
    rec = s["records"].get(key) or {}
    if rec.get("v", 0) >= best[0]:
        best = rec.get("v", 0), rec.get("day", "")
    if best[0]:
        rows.append(("Geriausia diena", f"{num(best[0])} ({best[1][5:]})"))
    return rows


def day(s, name, today, foot=""):
    d = s["days"].get(name)
    title = H.day_name(name, today)
    if not d:
        return {"title": title, "sub": "Tą dieną įrašų nėra"}
    rows = []
    for text, key in DAY_KEYS:
        v = get(d, key)
        if not v:
            continue
        avg, n = H.usual(s, name, key)
        diff = round(100 * (v - avg) / avg) if avg and n >= 3 and name != today else None
        rows.append((text, num(v) + (f"  ({diff:+d} %)".replace("-", "−") if diff else "")))
    won, lost = get(d, "arena_wins"), get(d, "arena_losses")
    if won + lost:
        rows.append(("Arenos pergalės", of(won, won + lost)))
    run = H.best_run(H.duels(s, name))[0]
    if run > 1:
        rows.append(("Ilgiausia serija", num(run)))
    for text, v in (("Konkurso pergalės", get(d, "bp_wins")), ("Užduotys", get(d, "quests")), ("Sutaupyta paspaudimų", H.saved(d))):
        if v:
            rows.append((text, num(v)))
    broken = [H.RECORDS[k] for k in H.RECORDS if H.is_record(s, name, k)]
    sub = "Rekordas: " + ", ".join(broken) if broken else "Skliausteliuose – palyginti su įprasta diena" if any(
        "%)" in v and "(" in v and "iš" not in v for _, v in rows) else ""
    return {"title": title, "sub": sub, "rows": rows, "foot": foot, "icon": "crown" if broken else "",
            "tone": "gold" if broken else "primary"}


def duel(rows, i):
    at, won = rows[i]
    start = i
    while start and rows[start - 1][1] == won:
        start -= 1
    end = i
    while end + 1 < len(rows) and rows[end + 1][1] == won:
        end += 1
    so_far = sum(w for _, w in rows[:i + 1])
    lines = [("Dvikova", f"{i + 1} iš {len(rows)}")]
    if end > start:
        lines.append(("Pergalių serijoje" if won else "Pralaimėjimų serijoje", f"{i - start + 1} iš {end - start + 1}"))
    lines.append(("Iki tol laimėta", of(so_far, i + 1)))
    return {"title": f"{at}, {'pergalė' if won else 'pralaimėjimas'}", "rows": lines, "icon": "swords",
            "tone": "primary" if won else "muted"}


def source(name, value, total, days, parts=()):
    """parts – kai stulpelis „Kita“: iš ko jis susideda [(pavadinimas, kiek)]."""
    rows = [("Uždirbta", num(value)), ("Dalis nuo visų dolerių", percent(value, total))]
    if days:
        rows.append(("Vidutiniškai per dieną", num(round(value / days))))
    rows += [(n, num(v)) for n, v in parts]
    return {"title": name, "rows": rows, "icon": "coin", "tone": "gold"}


def badge(b):
    own = "AutoPanelės ženkliukas, žaidime jo nėra"
    if b["secret"]:
        return {"title": "Slaptas ženkliukas", "sub": b["hint"], "foot": own, "icon": "sparkle", "tone": "violet"}
    out = {"title": b["name"], "sub": "Už ką: " + b["desc"][0].lower() + b["desc"][1:], "icon": b["icon"], "rows": [],
           "tone": "gold" if b["earned"] else "primary", "foot": own}
    if b["earned"]:
        out["rows"] = [("Pelnyta", b["day"] or "anksčiau")]
        out["quote"] = b["quip"]
    else:
        v = int(b["value"])
        out["rows"] = [("Jau turi", f"{num(v)} iš {num(b['goal'])}"), ("Liko", num(b["goal"] - v))]
        out["frac"] = b["frac"]
    return out


def chase(s, today, c):
    if c["key"] == "win_streak":
        rec = s["records"]["win_streak"]
        return {"title": "Pergalių serija", "sub": "Serija nutrūksta po pirmo pralaimėjimo", "icon": "swords", "tone": "gold",
                "rows": [("Rekordas", f"{rec['v']} ({rec['day'][5:]})")], "frac": c["frac"]}
    rec, of_what = s["records"][c["key"]], H.RECORDS[c["key"]]
    now = get(s["days"].get(today), c["key"])
    return {"title": f"{of_what[0].upper() + of_what[1:]} rekordas", "icon": "trophy", "tone": "gold", "frac": c["frac"],
            "sub": "Daugiausia per vieną dieną. Diena baigiasi 01:01",
            "rows": [("Šiandien", num(now)), ("Rekordas iki šiol", f"{num(rec['v'])} ({rec['day'][5:]})"),
                     ("Įprasta diena", num(round(H.usual(s, today, c["key"])[0])))]}


def gained(value, text, hours):
    rows = [("Tiksliai", num(value))]
    if hours >= 1:
        rows.append(("Per valandą", num(value / hours)))
    return {"title": text[0].upper() + text[1:], "sub": "Kiek pridėta, kol langas buvo nematomas", "rows": rows}


def streak_now(ap):
    cur = int((ap.state.get("arena_streak") or {}).get("cur", 0) or 0)
    if cur < 0:
        return f"{-cur} {lt_plural(-cur, 'pralaimėjimas', 'pralaimėjimai', 'pralaimėjimų')} iš eilės"
    return f"{H.wins(cur)} iš eilės" if cur else "–"


def energy(ap, kind):
    """Arenos arba konkurso kortelė."""
    s, today = H.frozen(ap.stats), ap.game_day()
    d, total, e = s["days"].get(today) or {}, s["total"], ap.header.get(kind) or {}
    arena = kind == "arena"
    rows = []
    if e.get("max"):
        now = e.get("now") or 0
        rows.append(("Energija", f"{now} iš {e['max']}"))
        if now < e["max"]:
            try:
                rows.append(("Pilna bus apie", clock(time.time() + (e["max"] - now) * ap.regen_sec(kind))))
            except Exception:
                pass
    if arena:
        won, played = "arena_wins", get(d, "arena_wins") + get(d, "arena_losses")
        allp = get(total, "arena_wins") + get(total, "arena_losses")
    else:
        won, played, allp = "bp_wins", get(d, "bp_compete"), get(total, "bp_compete")
    rows.append(("Pergalės šiandien", of(get(d, won), played) if played else "dar nėra"))
    if arena:
        rows.append(("Dabar", streak_now(ap)))
        if s["records"].get("win_streak"):
            rows.append(("Serijos rekordas", num(s["records"]["win_streak"]["v"])))
    else:
        rows.append(("Įvertinta šiandien", num(get(d, "bp_judge"))))
    if allp:
        rows.append(("Pergalės iš viso", of(get(total, won), allp)))
    return {"title": "Arena" if arena else "Konkursas", "rows": rows, "icon": "swords" if arena else "crown",
            "tone": "primary" if arena else "violet"}


def stat(ap, key):
    """Viršutinės kortelės ir grafikų kortelės."""
    if key in ("arena", "bp"):
        return energy(ap, key)
    s, today = H.frozen(ap.stats), ap.game_day()
    if key == "level":
        rows, lvl, left = [], ap.header.get("level"), ap.header.get("exp_left")
        if isinstance(lvl, int) and left is not None:
            rows.append((f"Iki {lvl + 1} lygio trūksta", f"{num(left)} {lt_plural(int(left), 'taško', 'taškų', 'taškų')}"))
            rate = ap.exp_rate_per_hour()
            if rate:
                rows += [("Tokiu tempu", "apie " + H.span(left / rate * 3600)), ("Taškų per valandą", num(rate))]
        return {"title": f"{lvl} lygis" if lvl else "Lygis", "sub": "Toliau – patirties taškai", "icon": "star", "tone": "violet",
                "rows": rows + around(s, today, "earn_exp")}
    title, book, icon, tone = MONEY[key]
    rows = around(s, today, book)
    total = get(s["total"], book)
    if total:
        rows.append((f"Uždirbta nuo {str(s.get('since', ''))[5:]}", num(total)))
        top, src = max(((get(v, book), k) for k, v in s["by_source"].items()), default=(0, ""))
        if top:
            rows.append(("Daugiausia iš", f"{ap.EARN_SOURCES.get(src, src)} ({percent(top, total)})"))
    return {"title": title, "sub": "Kiek uždirbo robotas", "rows": rows, "icon": icon, "tone": tone}


def module(ap, key, now_text, icon, tone):
    s, today = H.frozen(ap.stats), ap.game_day()
    keys, forms = M.TODAY[key]
    def total(d):
        return num(sum(get(d, k) for k in keys))
    yesterday = s["days"].get((date.fromisoformat(today) - timedelta(days=1)).isoformat())
    rows = [("Būsena", now_text.split("  ·  ")[0]), (f"Šiandien, {forms[2]}", total(s["days"].get(today)))]
    if yesterday:
        rows.append(("Vakar", total(yesterday)))
    rows.append(("Iš viso", total(s["total"])))
    return {"title": M.MODULES[key][1], "sub": M.MODULES[key][2], "rows": rows, "icon": icon, "tone": tone,
            "foot": "▶ paleidžia iš karto, jungiklis įjungia arba išjungia"}


def event(card, icon):
    """Vykstantis renginys: kas surinkta, kada baigsis ir kada robotas vėl žais."""
    rows = []
    if card.get("zone"):
        rows.append(("Zona", card["zone"]))
    if card.get("total") and card.get("have") is not None:
        rows.append(("Užbaigta linijų" if card["type"] == "mados_masina" else "Atidaryta dienų" if card["type"] == "calendar"
                     else "Surinkta zonoje", of(card["have"], card["total"])))
    if card.get("ends"):
        rows.append(("Baigsis", f"{clock(card['ends'])}, po {H.span(max(60, card['ends'] - time.time()))}"))
    if card.get("next"):
        rows.append(("Robotas vėl žais", clock(card["next"]) if card["next"] > time.time() + 60 else "tuoj pat"))
    if card.get("limit"):
        rows.append(("Šiandien išleista", f"{num(card['spent'])} iš {num(card['limit'])} smaragd."))
    foot = "Spustelėk ir pamatysi nustatymus"
    if card.get("at"):
        foot = f"Lenta tokia, kokią robotas matė {clock(card['at'])}. " + foot
    return {"title": card["name"], "sub": card["title"] if card["known"] else "Šio renginio robotas dar nemoka žaisti",
            "rows": rows, "icon": icon, "tone": "gold", "foot": foot}


def upcoming(ap, key, icon, tone):
    ts = ap.schedule.get(key) or 0
    left = ts - time.time()
    when = f"{clock(ts)}, po {H.span(left)}" if left >= 60 else "Dabar arba tuoj pat"
    return {"title": M.MODULES[key][1], "sub": M.MODULES[key][2], "rows": [("Kada", when)], "icon": icon, "tone": tone}


def point(name, data, i):
    """Vienas grafiko taškas: reikšmė ir palyginimas su kitomis rodomomis dienomis."""
    at, value, note = data[i]
    known = [v for _, v, _ in data if v is not None]
    if value is None:
        return {"title": at, "sub": "Tą dieną įrašo nėra"}
    rows = [(name or "Reikšmė", num(value) + (f" {note}" if note else ""))]
    if len(known) > 2 and sum(known):
        avg = sum(known) / len(known)
        rows += [("Vidurkis", num(round(avg))), ("Skirtumas", f"{round(100 * (value - avg) / avg):+d} %".replace("-", "−"))]
        rows.append(("Vieta", f"{sorted(known, reverse=True).index(value) + 1} iš {len(known)} dienų"))
    return {"title": at, "rows": rows}


def robot(ap, status, why):
    s = H.frozen(ap.stats)
    total = s["total"]
    rows = [("Būsena", status), ("Paleistas prieš", H.span(max(0, time.time() - ap.STARTED_AT)))]
    if get(total, "runtime_sec") >= 3600:
        rows.append(("Iš viso dirbo", f"{num(round(get(total, 'runtime_sec') / 3600))} val."))
    rows += [("Sutaupyta paspaudimų", num(H.saved(total))), ("Dienų iš eilės", num(H.longest_days(s["days"])))]
    return {"title": "AutoPanelė", "sub": why, "rows": rows, "icon": "sparkle", "tone": "primary"}
