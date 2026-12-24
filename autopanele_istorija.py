"""Statistikos pasakojimai: dvikovų eiga, dienos antraštė, rekordai, ženkliukai, „kol tavęs nebuvo“.

Tik skaičiavimai iš statistikos žodyno (stats) – jokio lango, naršyklės ar failų, išskyrus senų žurnalų perskaitymą.
"""
import re
from collections import namedtuple
from datetime import date, datetime, timedelta

DAY_START = (1, 1)            # žaidimo para prasideda 01:01 (tas pats, kas autopanele.DAILY_RESET)
KEEP_DAYS = 90
AWAY_MIN = 30 * 60            # trumpesnio išėjimo pasakoti neverta
CLOSE = .85                   # nuo kurios rekordo dalies rodoma, kiek trūksta
MONTHS = ("sausio", "vasario", "kovo", "balandžio", "gegužės", "birželio", "liepos", "rugpjūčio", "rugsėjo", "spalio",
          "lapkričio", "gruodžio")
# raktas -> (kieno rekordas, ar tai pirmas pagal svarbą)
RECORDS = {"earn_exp": "patirties", "arena_wins": "arenos pergalių", "bp_wins": "konkurso pergalių", "earn_dollars": "dolerių",
           "earn_emerald": "smaragdų", "earn_keys": "raktų"}
AWAY_ITEMS = (("earn_dollars", "doleriai", "coin", "gold"), ("earn_emerald", "smaragdai", "gem", "ok"),
              ("earn_exp", "patirtis", "star", "violet"), ("arena_wins", "arenos pergalės", "swords", "primary"),
              ("bp_wins", "konkurso pergalės", "crown", "violet"), ("quests", "užduotys", "quest", "sky"))


def frozen(stats):
    """Lango kopija: robotas tuo metu gali pridėti naują dieną, o žodyno skaityti ir keisti vienu metu negalima."""
    out = dict(stats)
    for key in ("total", "days", "duels", "records", "badges", "by_source"):
        if key != "badges" or key in out:
            out[key] = dict(out.get(key) or {})
    return out


def lt_plural(n, one, few, many):
    """1 prizas, 2 prizai, 10 prizų, 21 prizas..."""
    if n % 10 == 1 and n % 100 != 11:
        return one
    if n % 10 == 0 or 11 <= n % 100 <= 19:
        return many
    return few


def num(v):
    v = round(float(v or 0), 1)
    return (f"{v:,.0f}" if v == int(v) else f"{v:,.1f}").replace(",", " ").replace(".", ",")


def wins(n):
    return f"{num(n)} {lt_plural(int(n), 'pergalė', 'pergalės', 'pergalių')}"


def saved(day):
    return (day.get("clicks", 0) or 0) + (day.get("pages", 0) or 0)


def span(sec):
    minutes = int(sec // 60)
    days, hours, minutes = minutes // 1440, minutes // 60 % 24, minutes % 60
    parts = [(days, "d."), (hours, "val."), (minutes if not days else 0, "min.")]
    return " ".join(f"{n} {unit}" for n, unit in parts if n) or "0 min."


def day_name(day, today):
    """Šiandien / Vakar / Gruodžio 2 d."""
    d = date.fromisoformat(day)
    gap = (date.fromisoformat(today) - d).days
    return {0: "Šiandien", 1: "Vakar"}.get(gap) or f"{MONTHS[d.month - 1].capitalize()} {d.day} d."


# ---------------------------------------------------------------- dvikovų eiga: „0133+0135-“ (laikas ir + / –)
def add_duel(stats, day, at, won):
    book = stats.setdefault("duels", {})
    book[day] = book.get(day, "") + at.strftime("%H%M") + ("+" if won else "-")


def duels(stats, day):
    text = (stats.get("duels") or {}).get(day) or ""
    return [(f"{h}:{m}", sign == "+") for h, m, sign in re.findall(r"(\d\d)(\d\d)([+-])", text)]


def duels_since(stats, since):
    """[(laikas, ar laimėta)] nuo nurodytos akimirkos; po vidurnakčio kovota dar tos pačios žaidimo paros."""
    out = []
    first = (since - timedelta(days=1)).date().isoformat()
    for day in sorted(d for d in stats.get("duels") or {} if d >= first):
        for clock, won in duels(stats, day):
            at = datetime.fromisoformat(f"{day} {clock}")
            if (at.hour, at.minute) < DAY_START:
                at += timedelta(days=1)
            if at >= since:
                out.append((at, won))
    return out


def best_run(rows):
    """Ilgiausia pergalių serija: (kiek, nuo kelintos dvikovos)."""
    best = start = length = 0
    for i, (_, won) in enumerate(rows):
        length = length + 1 if won else 0
        if length > best:
            best, start = length, i - length + 1
    return best, start


def trim_duels(stats, keep=KEEP_DAYS):
    if stats.get("duels"):
        stats["duels"] = dict(sorted(stats["duels"].items())[-keep:])


def note_streak(stats, day, cur):
    """Visų laikų pergalių serijos rekordas (serija gali tęstis per kelias dienas)."""
    rec = stats.setdefault("records", {})
    if cur <= (rec.get("win_streak") or {}).get("v", 0):
        return False
    rec["win_streak"] = {"v": cur, "day": day}
    return True


def duels_from_logs(stats, files, reset):
    """Vieną kartą, pirmą kartą paleidus šią versiją: ankstesnių dienų dvikovų eiga perskaitoma iš žurnalo failų."""
    if "duels" in stats:
        return
    found, cur = {}, 0
    line_re = re.compile(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d):\d\d\] Arenos (pergalė|pralaimėjimas):")
    best = (0, "")
    for path in files:
        try:
            lines = path.read_text("utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            m = line_re.match(line)
            if not m:
                continue
            at, won = datetime.fromisoformat(m[1]), m[2] == "pergalė"
            day = (at - timedelta(hours=reset[0], minutes=reset[1])).date().isoformat()
            found[day] = found.get(day, "") + at.strftime("%H%M") + ("+" if won else "-")
            cur = cur + 1 if won else 0
            best = max(best, (cur, day), key=lambda b: b[0])
    # žurnalas trumpinamas, todėl seniausia diena gali būti nupjauta – tokia praleidžiama
    whole = {day: text for day, text in found.items()
             if text.count("+") >= .9 * ((stats.get("days") or {}).get(day) or {}).get("arena_wins", 0)}
    stats["duels"] = dict(sorted(whole.items())[-KEEP_DAYS:])
    note_streak(stats, best[1], best[0])


# ---------------------------------------------------------------- dienos antraštė
def usual(stats, day, key):
    """Ankstesnių (iki 30) dienų vidurkis ir kiek jų yra."""
    earlier = [d for name, d in sorted((stats.get("days") or {}).items()) if name < day and d][-30:]
    return (sum(d.get(key, 0) or 0 for d in earlier) / len(earlier) if earlier else 0), len(earlier)


def is_record(stats, day, key):
    v = ((stats.get("days") or {}).get(day) or {}).get(key, 0) or 0
    best = (stats.get("records") or {}).get(key) or {}
    return bool(v and best and usual(stats, day, key)[1] >= 3 and (v > best["v"] or best.get("day") == day))


def story(stats, day, today):
    """(antraštė, sakinys su skaičiais, spalva, piktograma) – kas tą dieną buvo įdomiausia."""
    d = (stats.get("days") or {}).get(day) or {}
    name = day_name(day, today)
    if not d:
        return f"{name} – dar jokių įrašų", "Kai robotas padirbės, čia atsiras dienos istorija", "sky", "clock"
    exp, won, clicks = (int(v or 0) for v in (d.get("earn_exp"), d.get("arena_wins"), saved(d)))
    parts = []
    if exp:
        parts.append(f"{num(exp)} {lt_plural(exp, 'taškas', 'taškai', 'taškų')}")
    if won:
        parts.append(f"{num(won)} {lt_plural(won, 'arenos pergalė', 'arenos pergalės', 'arenos pergalių')}")
    if clicks:
        parts.append(f"{num(clicks)} "
                     + lt_plural(clicks, "sutaupytas paspaudimas", "sutaupyti paspaudimai", "sutaupytų paspaudimų"))
    detail = " ir ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)
    broken = [key for key in RECORDS if is_record(stats, day, key)]
    if "earn_exp" in broken:
        return f"{name} – geriausia diena iki šiol", detail, "gold", "crown"
    if broken:
        return f"{name} – naujas {RECORDS[broken[0]]} rekordas", detail, "gold", "trophy"
    run = best_run(duels(stats, day))[0]
    if run >= 20:
        return f"{name} – {wins(run)} iš eilės", detail, "gold", "swords"
    avg = usual(stats, day, "earn_exp")[0]
    diff = round(100 * (exp - avg) / avg) if avg else 0
    if diff >= 25:
        return f"{name} – stipri diena: patirties {diff} % daugiau nei įprastai", detail, "ok", "star"
    if day == today:
        return f"{name} – diena dar tik įsibėgėja", detail, "sky", "sun"
    if diff <= -35:
        return f"{name} – ramesnė diena", detail, "sky", "moon"
    return f"{name} – įprasta diena, viskas pagal planą", detail, "primary", "heart"


# ---------------------------------------------------------------- rekordo vijimasis
def chase(stats, today, streak=0):
    """Kai iki rekordo visai nedaug (arba jis ką tik pagerintas): {key, text, frac, done}. Kitu metu – None."""
    d = (stats.get("days") or {}).get(today) or {}
    rec = stats.get("records") or {}
    found = []
    if usual(stats, today, "earn_exp")[1] >= 7:
        for key, of in RECORDS.items():
            v, best = d.get(key, 0) or 0, (rec.get(key) or {}).get("v", 0)
            if not best or v < CLOSE * best:
                continue
            if v > best:
                text = f"Naujas {of} rekordas: {num(v)}"
            elif v == best:
                text = f"{of[0].upper() + of[1:]} rekordas pakartotas, trūksta vos 1"
            else:
                text = f"Iki {of} rekordo trūksta {num(best - v)}"
            found.append({"key": key, "text": text, "frac": min(1, v / best), "done": v > best})
        best = (rec.get("win_streak") or {}).get("v", 0)
        if best >= 10 and CLOSE * best <= streak < best:
            found.append({"key": "win_streak", "text": f"{wins(streak)} iš eilės, rekordas – {best}",
                          "frac": streak / best, "done": False})
    # įdomiausia – tai, kas dar gali įvykti; jei nieko – šiandien jau pagerintas rekordas
    return max(found, key=lambda c: (not c["done"], c["frac"]), default=None)


def broken_today(stats, today):
    """Kurie dienos rekordai šiandien jau pagerinti (įrašomi tik parai pasibaigus)."""
    if usual(stats, today, "earn_exp")[1] < 7:
        return []
    d, rec = (stats.get("days") or {}).get(today) or {}, stats.get("records") or {}
    return [key for key in RECORDS if 0 < (rec.get(key) or {}).get("v", 0) < (d.get(key, 0) or 0)]


# ---------------------------------------------------------------- kol tavęs nebuvo
def snapshot(stats, now):
    total = stats.get("total") or {}
    return {"t": now, "total": {key: total.get(key, 0) or 0 for key, *_ in AWAY_ITEMS}}


def away(stats, seen, now):
    """Kas uždirbta nuo tada, kai langas paskutinį kartą matytas; None – jei išeita trumpam arba nieko neįvyko."""
    try:
        gone, before = now - seen["t"], seen["total"]
        if gone < AWAY_MIN:
            return None
        total = stats.get("total") or {}
        items = [(key, round((total.get(key, 0) or 0) - before.get(key, 0), 1), text, sign, tone)
                 for key, text, sign, tone in AWAY_ITEMS]
        run = best_run(duels_since(stats, datetime.fromtimestamp(seen["t"])))[0]
    except (TypeError, KeyError, AttributeError, ValueError, OSError, OverflowError):
        return None
    items = [i for i in items if i[1] > 0]
    return {"time": span(gone), "hours": gone / 3600, "items": items, "run": run} if items else None


# ---------------------------------------------------------------- ženkliukai
def longest_days(days):
    best = cur = 0
    last = None
    for name in sorted(n for n, d in days.items() if d):
        d = date.fromisoformat(name)
        cur = cur + 1 if last and d - last == timedelta(days=1) else 1
        best, last = max(best, cur), d
    return best


def best_week(days, key):
    weeks = {}
    for name, d in days.items():
        monday = date.fromisoformat(name)
        monday -= timedelta(days=monday.weekday())
        weeks[monday] = weeks.get(monday, 0) + ((d or {}).get(key, 0) or 0)
    return max(weeks.values(), default=0)


def best_day(stats, key):
    return max([(stats.get("records") or {}).get(key, {}).get("v", 0)]
               + [(d or {}).get(key, 0) or 0 for d in (stats.get("days") or {}).values()])


def best_night(stats):
    return max((sum(won and clock < "05:00" for clock, won in duels(stats, day)) for day in stats.get("duels") or {}), default=0)


def _total(key):
    return lambda s: (s.get("total") or {}).get(key, 0) or 0


def _streak(s):
    return ((s.get("records") or {}).get("win_streak") or {}).get("v", 0)


def day_wins(ending):
    """Daugiausia arenos pergalių tą kalendoriaus dieną, pvz. „-12-25“."""
    return lambda s: max([(d or {}).get("arena_wins", 0) or 0 for n, d in (s.get("days") or {}).items() if n.endswith(ending)],
                         default=0)


def phoenix(s):
    """4 pralaimėjimai iš eilės ir iškart po jų 5 pergalės."""
    return int(any("----+++++" in "".join(re.findall(r"[+-]", text)) for text in (s.get("duels") or {}).values()))


def clean_day(s):
    """Pasibaigusi diena su bent 20 dvikovų ir be pralaimėjimų."""
    return int(any(text.count("+") >= 20 and "-" not in text
                   for day, text in (s.get("duels") or {}).items() if day != s.get("last_day")))


ITEMS = ("season_items", "blocks_items", "slot_items", "memory_items", "board_items", "map_found", "grid_found", "fm_figures")
BADGE_GROUPS = ("Arena", "Konkursai", "Turtas", "Ištvermė", "Širdys", "Žaidimai", "Slapti ženkliukai")
Badge = namedtuple("Badge", "id icon name desc goal value group quip hint", defaults=("",))

# AutoPanelės sugalvoti (ne žaidimo) ženkliukai. hint – tik slaptiems: užuomina, kol dar nepelnyta
BADGES = tuple(Badge(*b) for b in (
    ("run10", "bolt", "Įsibėgėjimas", "10 arenos pergalių iš eilės", 10, _streak, 0, "Variklis užvestas, stabdžiai pamiršti."),
    ("run30", "swords", "Nesustabdoma serija", "30 arenos pergalių iš eilės", 30, _streak, 0,
     "Varžovės klausia, ar galima rytoj."),
    ("run50", "mask", "Arena nutilo", "50 arenos pergalių iš eilės", 50, _streak, 0, "Net publikai pavargo rankos ploti."),
    ("day100", "trophy", "Šimtinė", "100 arenos pergalių per dieną", 100, lambda s: best_day(s, "arena_wins"), 0,
     "Šimtas pergalių, nulis prakaito."),
    ("wins1000", "medal", "Tūkstantininkas", "1 000 arenos pergalių iš viso", 1000, _total("arena_wins"), 0,
     "Trofėjams jau reikia atskiro kambario."),
    ("wins5000", "star", "Arenos legenda", "5 000 arenos pergalių iš viso", 5000, _total("arena_wins"), 0,
     "Apie tai dainuos baladės. Arba bent robotas."),

    ("podium", "sparkle", "Raudonas kilimas", "50 konkurso pergalių per dieną", 50, lambda s: best_day(s, "bp_wins"), 1,
     "Kilimą teko valyti du kartus."),
    ("crowns", "crown", "Karūnų kolekcija", "1 000 konkurso pergalių iš viso", 1000, _total("bp_wins"), 1,
     "Ant vienos galvos jau nebetelpa."),
    ("crowns5000", "crown", "Karūnų lietus", "5 000 konkurso pergalių iš viso", 5000, _total("bp_wins"), 1,
     "Rekomenduojamas skėtis."),
    ("stage", "tent", "Scena šaukia", "5 000 dalyvavimų konkurse", 5000, _total("bp_compete"), 1,
     "Užkulisiuose jau kabo vardinė pakaba."),
    ("judge", "quest", "Griežta komisija", "2 500 kartų vertinta konkurse", 2500, _total("bp_judge"), 1,
     "Balai teisingi. Dažniausiai."),
    ("judge_lt", "flower", "Savi už savus", "250 konkurso balsų už lietuves", 250, _total("judge_lt"), 1,
     "Trispalvė plevėsuoja, balsai skaičiuojami."),

    ("million", "coin", "Savaitės milijonas", "1 mln. dolerių per savaitę, nuo pirmadienio iki sekmadienio", 1_000_000,
     lambda s: best_week(s.get("days") or {}, "earn_dollars"), 2, "Bankas jau siūlo kavos."),
    ("day250", "sun", "Auksinė diena", "250 000 dolerių per dieną", 250_000, lambda s: best_day(s, "earn_dollars"), 2,
     "Tokią dieną reikėtų įrėminti."),
    ("ten", "coin", "Dešimt milijonų", "10 mln. dolerių iš viso", 10_000_000, _total("earn_dollars"), 2,
     "Nuliai nebetelpa į piniginę."),
    ("chest", "gem", "Smaragdų skrynia", "5 000 uždirbtų smaragdų", 5000, _total("earn_emerald"), 2,
     "Žvilga taip, kad reikia akinių nuo saulės."),
    ("keys", "key", "Raktų ryšulys", "100 000 uždirbtų raktų", 100_000, _total("earn_keys"), 2, "O durys vis dar vienos."),
    ("diamonds", "diamond", "Deimantų vitrina", "500 uždirbtų deimantų", 500, _total("earn_diamonds"), 2,
     "Robotas jų neleidžia, tik gražiai sudėlioja."),

    ("month", "flower", "Mėnuo be pertraukos", "Robotas dirbo 30 dienų iš eilės", 30,
     lambda s: longest_days(s.get("days") or {}), 3, "Robotas prašė atostogų. Prašymas atmestas."),
    ("two", "chart", "Du mėnesiai", "Robotas dirbo 60 dienų iš eilės", 60, lambda s: longest_days(s.get("days") or {}), 3,
     "Atostogų prašymas atmestas dar kartą."),
    ("rest", "gamepad", "Pailsėję pirštai", "25 000 sutaupytų paspaudimų", 25000, lambda s: saved(s.get("total") or {}), 3,
     "Pelė ilsisi, pirštai dėkoja."),
    ("hours", "clock", "Tūkstantis valandų", "Robotas veikė 1 000 valandų", 1000,
     lambda s: _total("runtime_sec")(s) / 3600, 3, "Be kavos. Be pietų pertraukos."),
    ("quests", "check", "Viskas pažymėta", "500 įvykdytų dienos užduočių", 500, _total("quests"), 3,
     "Varnelės – geriausia dienos dalis."),
    ("levels", "chart", "Penki aukštai aukštyn", "5 nauji lygiai, pasiekti dirbant robotui", 5, _total("levels"), 3,
     "Liftas neveikia, lipama laiptais."),

    ("kisses", "heart", "Šimtas bučinių", "Vaikinas pabučiuotas 100 kartų", 100, _total("kisses"), 4, "Lūpdažis perkamas urmu."),
    ("pets", "paw", "Letenų kiemas", "250 kartų pažaista su augintiniais", 250, _total("pets"), 4,
     "Suknelė dabar irgi plaukuota."),
    ("guild", "mask", "Šviesų šou", "500 kartų įjungtos klubo šou šviesos", 500, _total("guild"), 4, "Elektros sąskaita – klubui."),
    ("ladygram", "camera", "Širdelių lietus", "500 Ladygram įvertinimų", 500, _total("ladygram"), 4, "Nykštys jau su raumenimis."),
    ("apartment", "house", "Nuomos diena", "50 kartų surinktos buto pajamos", 50, _total("apartment"), 4,
     "Sienos moka laiku."),
    ("car", "car", "Šiltas variklis", "30 kartų aktyvuotas mašinos priedas", 30, _total("car_bonus"), 4,
     "Stovi garaže, bet labai stilingai."),

    ("map", "tent", "Lobių žemėlapis", "500 daiktų, rastų žemėlapiuose", 500, _total("map_found"), 5,
     "X žymi vietą. Visas vietas."),
    ("memory", "cards", "Dramblio atmintis", "500 atminties žaidimo porų", 500, _total("memory_pairs"), 5,
     "Kur padėti raktai, vis tiek neaišku."),
    ("blocks", "grid", "Langelių lavina", "5 000 surinktų langelių", 5000, _total("blocks_collected"), 5,
     "Krenta tvarkingai, pagal spalvas."),
    ("dice", "sparkle", "Laimingas metimas", "50 kauliukų kombinacijų", 50, _total("dice_combos"), 5,
     "Kauliukai prisiekia, kad tai ne burtai."),
    ("slot", "slot", "Sukasi, sukasi", "500 automato sukimų", 500, _total("slot_spins"), 5, "Svirtis jau nublizginta."),
    ("wardrobe", "gift", "Spinta neužsidaro", "1 000 daiktų, laimėtų renginiuose ir sezone", 1000,
     lambda s: sum(_total(k)(s) for k in ITEMS), 5, "Ir vis tiek nėra ką apsirengti."),

    ("night", "moon", "Naktinė pamaina", "10 arenos pergalių per naktį, 00:00–05:00", 10, best_night, 6,
     "Pižama – oficiali darbo uniforma.", "Kažkas nutinka, kai visi miega."),
    ("phoenix", "sun", "Fenikso sugrįžimas", "4 pralaimėjimai iš eilės, o iškart po jų 5 pergalės", 1, phoenix, 6,
     "Pelenai nupurtyti, šukuosena vietoje.", "Kartais pirma reikia nukristi."),
    ("midnight", "clock", "Vidurnakčio dūžis", "Arenos pergalė lygiai 00:00", 1,
     lambda s: int(any(re.search(r"^(?:.{5})*0000\+", t) for t in (s.get("duels") or {}).values())), 6,
     "Karieta moliūgu nepavirto.", "Svarbu tiksliai žiūrėti į laikrodį."),
    ("xmas", "gift", "Kalėdų stebuklas", "10 arenos pergalių gruodžio 25 d.", 10, day_wins("-12-25"), 6,
     "Dovanos po eglute, trofėjai ant eglutės.", "Kartą per metus, kai kvepia eglute."),
    ("newyear", "sparkle", "Pirmoji metų pergalė", "Arenos pergalė sausio 1 d.", 1, day_wins("-01-01"), 6,
     "Pažadas sportuoti įvykdytas: robotas sportavo.", "Nauji metai, nauja pradžia."),
    ("clean", "star", "Švari diena", "Bent 20 dvikovų per dieną ir nė vieno pralaimėjimo", 1, clean_day, 6,
     "Nė dėmelės.", "Tobulumas retas, bet įmanomas."),
))


def update_badges(stats, day):
    """Įrašo pelnytus ženkliukus (jie lieka visam laikui, nors dienos ir trinamos). Grąžina tik ką tik pelnytus:
    ženkliukas, kurio sąlyga jau buvo įvykdyta, kai jis atsirado programoje, įrašomas tyliai ir be datos."""
    book = stats.setdefault("badges", {})
    known = set(stats.get("badges_known") or ())
    new = [b.id for b in BADGES if b.id not in book and b.value(stats) >= b.goal]
    for bid in new:
        book[bid] = day if bid in known else ""
    if len(known) != len(BADGES):
        stats["badges_known"] = [b.id for b in BADGES]
    return [bid for bid in new if bid in known]


def badges(stats):
    book = stats.get("badges") or {}
    out = []
    for b in BADGES:
        v = b.goal if b.id in book else b.value(stats)
        earned = v >= b.goal
        out.append({"id": b.id, "icon": b.icon, "name": b.name, "desc": b.desc, "goal": b.goal, "value": v, "earned": earned,
                    "day": book.get(b.id, ""), "frac": 1 if earned else v / b.goal, "group": b.group, "quip": b.quip,
                    "hint": b.hint, "secret": bool(b.hint) and not earned})
    return out


def highlights(shelf, count=6):
    """Apžvalgai: naujausi pelnyti ir arčiausiai esantys nepelnyti."""
    done = sorted((b for b in shelf if b["earned"]), key=lambda b: b["day"], reverse=True)
    near = sorted((b for b in shelf if not b["earned"] and not b["secret"]), key=lambda b: -b["frac"])
    first = done[:max(count // 2, count - len(near))]
    return first + near[:count - len(first)]
