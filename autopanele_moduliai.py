"""
AutoPanelė moduliai: sąrašas su aprašymais, nustatymų laukai, paruošti rinkiniai (presets)
ir jų pritaikymas veikiančiam robotui (be lango – kad būtų galima patikrinti atskirai).
"""

import time
from autopanele_istorija import lt_plural

# ----------------------------------------------------------------------------
# Moduliai (raktai – kaip autopanele.TASKS)
# ----------------------------------------------------------------------------
GROUPS = [
    ("Arena ir konkursai", ["dvikovos", "konkursas", "prizai"]),
    ("Kasdieniai darbai", ["dienos_prizai", "dienos_uzduotys", "ladygram", "butas", "klubo_sou", "vaikinas",
                           "augintiniai", "masina"]),
    ("Tobulėjimas", ["mados_taskai", "priedai", "sezonas"]),
    ("Renginiai ir žaidimai", ["renginys", "kortos", "kortu_renginys", "mados_masina"]),
]

MODULES = {
    "dvikovos": ("⚔", "Arena", "Kovoja dvikovose, kol yra arenos energijos; seka lygą."),
    "konkursas": ("♛", "Grožio konkursas", "Vertina poras ir dalyvauja konkurse."),
    "prizai": ("🏆", "Konkurso prizai", "Atsiima grožio konkurso laimėjimus."),
    "dienos_prizai": ("🎁", "Dienos prizai", "Suka dienos ratą ir renka savaitės dovanas."),
    "dienos_uzduotys": ("✔", "Dienos užduotys", "Atlieka dienos užduotis, atsiima prizus ir skrynias."),
    "ladygram": ("📷", "Ladygram", "Įvertina draugių nuotraukas."),
    "butas": ("⌂", "Butas", "Surenka buto pajamas."),
    "klubo_sou": ("🎭", "Klubo šou", "Dalyvauja klubo šou."),
    "vaikinas": ("♥", "Vaikinas", "Kasdienis bučinys; skambučiai – tik jei leisi smaragdų."),
    "augintiniai": ("🐾", "Augintiniai", "Žaidžia su augintiniais (kainuoja dolerius)."),
    "masina": ("🚗", "Mašina", "Renka mašinos priedus."),
    "mados_taskai": ("✦", "Mados taškai", "Išleidžia mados taškus statams kelti."),
    "priedai": ("⚡", "Populiarumo priedai", "Naudoja turimus priedus, gali pirkti už dolerius."),
    "sezonas": ("★", "Sezonas ir pasiekimai", "Atsiima mados sezono ir pasiekimų prizus."),
    "renginys": ("🎪", "Renginiai", "Žemėlapis, soliteris, kauliukai, atmintis, dovanos ir kiti."),
    "kortos": ("🃏", "Laimingosios kortos", "Atverčia kortas už dolerius."),
    "kortu_renginys": ("🎴", "Kortų renginys", "„Laimingos kortos“ už smaragdus – grynai sėkmė."),
    "mados_masina": ("🎰", "Mados mašina", "Bingo sukimai – nemokami arba už dolerius."),
}

FP_STATS = [("style", "Elegancija"), ("creativity", "Kūrybiškumas"), ("devotion", "Pasitikėjimas"),
            ("beauty", "Gracija"), ("generosity", "Malonė")]

# Nustatymų laukai po moduliu: (rūšis, raktas, pavadinimas, papildomai)
#   int    – skaičius (papildomai: vienetai)
#   choice – vienas iš kelių (papildomai: [(reikšmė, tekstas), ...])
#   bool   – taip / ne
#   stats  – mados taškų statai
#   decks  – laimingųjų kortų kaladės (kelios iš 1–20)
EM = "smaragd. per parą"
FIELDS = {
    "augintiniai": [("int", "pets_dollar_reserve", "Žaisti, kol lieka bent", "dolerių (0 – be ribos)")],
    "vaikinas": [("int", "bf_call_limit", "Skambučiams", EM)],
    "renginys": [
        ("int", "map_daily_emeralds", "Žemėlapis", EM),
        ("int", "sol_daily_emeralds", "Soliteris", EM),
        ("choice", "sol_draws", "Soliterio traukimai", [("nemokamai", "Tik nemokami"), ("smaragdai", "Ir už smaragdus")]),
        ("choice", "sol_packs", "Kaladei baigusis", [("pirkti", "Pirkti kortų"), ("pranesti", "Tik pranešti")]),
        ("int", "sol_gift_value", "Pirkti, jei dovana kainuoja ≤", "smaragd."),
        ("int", "dice_daily_emeralds", "Kauliukai", EM),
        ("int", "memory_daily_emeralds", "Atminties žaidimas", EM),
        ("int", "board_daily_emeralds", "Lentelė", EM),
        ("int", "slot_daily_emeralds", "Lošimų automatas", EM),
        ("int", "blocks_daily_emeralds", "Langeliai (gyvybės)", EM),
        ("int", "fm_daily_emeralds", "Mados žurnalas", EM),
        ("int", "gifts_daily_emeralds", "Dovanos", EM),
        ("bool", "gifts_open_now", "Dovanas atidaryti iš karto (už smaragdus)", None),
        ("bool", "flashback_auto", "Pačiai rinktis kartojamus renginius", None),
    ],
    "mados_taskai": [
        ("choice", "fp_mode", "Kaip skirstyti", [("sim", "Po lygiai"), ("asim", "Tik pasirinktiems")]),
        ("stats", "fp_stats", "Statai", None),
    ],
    "kortos": [("decks", "cards_decks", "Iš kurių kaladžių traukti", None)],
    "kortu_renginys": [("int", "cards_event_daily_emeralds", "Kortoms", EM)],
    "mados_masina": [
        ("choice", "mm_mode", "Sukimai", [("nemokamai", "Nemokami"), ("doleriai", "+ už dolerius"),
                                          ("energija", "+ už arenos energiją")]),
        ("int", "mm_daily_dollars", "Dolerių riba", "dolerių per parą"),
    ],
    "priedai": [
        ("bool", "boost_buy", "Pirkti 4 val. priedus už dolerius", None),
        ("int", "boost_dollar_reserve", "Pirkti tik jei liks bent", "dolerių"),
        ("int", "boost_res_30_8", "Palikti 30 % / 8 val. priedų", "vnt."),
        ("int", "boost_res_15_8", "Palikti 15 % / 8 val. priedų", "vnt."),
        ("int", "boost_res_15_4", "Palikti 15 % / 4 val. priedų", "vnt."),
    ],
}
# Parinktis rodoma tik tada, kai ji ką nors keičia: (kitas laukas, reikšmė, kuriai esant rodoma)
SHOW_IF = {
    "mm_daily_dollars": ("mm_mode", "doleriai"),
    "fp_stats": ("fp_mode", "asim"),
    "boost_dollar_reserve": ("boost_buy", True),
}
# Renginių ribos – tik vykstantiems renginiams (renginio tipas, kaip jį mato robotas)
EVENT_FIELDS = {
    "map_daily_emeralds": "map", "sol_daily_emeralds": "solitaire", "sol_draws": "solitaire",
    "sol_packs": "solitaire", "sol_gift_value": "solitaire", "dice_daily_emeralds": "dice",
    "memory_daily_emeralds": "memory", "board_daily_emeralds": "board", "slot_daily_emeralds": "slot",
    "blocks_daily_emeralds": "blocks", "fm_daily_emeralds": "fashion_magazine", "gifts_daily_emeralds": "gifts",
    "gifts_open_now": "gifts",
}


def active_events(ap):
    """Kurie renginiai dabar vyksta (robotas juos mato viršutinėje juostoje). None – dar nežinoma."""
    seen = ap.state.get("events_seen")
    if not isinstance(seen, list) or not seen:
        return None
    return {str(k).split(":", 1)[0] for k in seen}


# Renginių tipai: pavadinimas ir kuriomis funkcijomis robotas skaičiuoja jų dienos smaragdus
EVENT_NAMES = {"solitaire": ("Soliteris", "sol"), "teleport": ("Teleportacija", ""), "map": ("Žemėlapis", "map"),
               "gifts": ("Dovanos", "gifts"), "fashion_magazine": ("Mados žurnalas", "fm"), "dice": ("Kauliukai", "dice"),
               "calendar": ("Kalendorius", ""), "blocks": ("Langeliai", "blocks"), "slot": ("Lošimų automatas", "slot"),
               "board": ("Lentelė", "board"), "memory": ("Atminties žaidimas", "memory")}


def event_cards(ap):
    """Dabar vykstantys žaidimai langui: pavadinimas, lenta, kiek surinkta, kada baigsis ir kada robotas vėl žais."""
    state, now, out = ap.state, time.time(), []
    boards = state.get("boards") if isinstance(state.get("boards"), dict) else {}
    if "renginys" in ap.ctl.enabled:
        events = state.get("events_now")
        if not isinstance(events, list):      # ką tik atnaujinta – kol robotas neužsuko, žinomi tik adresai
            events = [{"key": str(k), "type": str(k).split(":", 1)[0]} for k in state.get("events_seen") or []]
        nexts = state.get("event_next") if isinstance(state.get("event_next"), dict) else {}
        for ev in events:
            ends = ev.get("ends")
            if ends and ends < now:
                continue
            name, spend = EVENT_NAMES.get(ev["type"], (ev.get("name") or ev["type"], ""))
            board = boards.get(ev["type"]) or {}
            if board.get("key", ev["key"]) != ev["key"]:
                board = {}
            out.append({**board, "type": ev["type"], "name": name, "title": ev.get("title") or "", "ends": ends,
                        "next": nexts.get(ev["key"]), "known": ev["type"] in ap.EVENT_HANDLERS,
                        "spent": getattr(ap, spend + "_spent_today")() if spend else None,
                        "limit": getattr(ap, spend + "_daily_limit")() if spend else None})
    if "mados_masina" in ap.ctl.enabled and boards.get("mados_masina"):
        out.append({**boards["mados_masina"], "type": "mados_masina", "name": "Mados mašina", "title": "Bingo lenta", "ends": None,
                    "next": ap.schedule.get("mados_masina") or None, "known": True, "spent": None, "limit": None})
    fields = dict.fromkeys(("have", "total", "zone", "grid", "width", "columns"))
    return [{**fields, **card} for card in out]


def event_catalog_text(ap):
    """Kiek renginių tipų yra žaidime ir kurių robotas dar nemoka. Tuščia, kol sąrašas dar neperskaitytas."""
    known = ap.state.get("event_types_all")
    if not isinstance(known, dict) or not known:
        return ""
    missing = sorted(t for t in known if t not in ap.EVENT_HANDLERS)
    text = f"Renginių tipų žaidime: {len(known)}, robotas moka {len(known) - len(missing)}."
    return text + (" Dar nemoka: " + ", ".join(str(known[t]) for t in missing) + "." if missing else " Moka visus!")


GLOBAL_FIELDS = [("int", "emerald_reserve", "Smaragdų rezervas", "smaragd. – žemiau šios ribos robotas nieko neperka")]

EMERALD_LIMIT_KEYS = ["map_daily_emeralds", "sol_daily_emeralds", "dice_daily_emeralds", "memory_daily_emeralds",
                      "board_daily_emeralds", "slot_daily_emeralds", "blocks_daily_emeralds", "fm_daily_emeralds",
                      "gifts_daily_emeralds", "cards_event_daily_emeralds", "bf_call_limit"]

LABELS = {key: label for fields in list(FIELDS.values()) + [GLOBAL_FIELDS] for _, key, label, _ in fields}

# ----------------------------------------------------------------------------
# Paruošti rinkiniai: keičia tik įjungtus modulius ir išlaidų ribas (ne kaladę ar mados taškų status)
# ----------------------------------------------------------------------------
ALL = list(MODULES)
FREE_SPEND = dict({k: 0 for k in EMERALD_LIMIT_KEYS}, sol_draws="nemokamai", sol_packs="pranesti",
                  gifts_open_now=False, mm_mode="nemokamai", mm_daily_dollars=0, boost_buy=False,
                  emerald_reserve=500, flashback_auto=True)

PRESETS = [
    {"id": "taupus", "icon": "🌸", "name": "Taupus",
     "desc": "Viskas, kas nemokama. Smaragdų ir dolerių neleidžia.",
     "enabled": [m for m in ALL if m not in ("kortos", "kortu_renginys", "augintiniai")],
     "values": FREE_SPEND},
    {"id": "subalansuotas", "icon": "💖", "name": "Subalansuotas",
     "desc": "Visi moduliai su saikingomis ribomis ir 500 smaragdų rezervu.",
     "enabled": ALL,
     "values": {"map_daily_emeralds": 300, "sol_daily_emeralds": 300, "dice_daily_emeralds": 300,
                "memory_daily_emeralds": 100, "board_daily_emeralds": 100, "slot_daily_emeralds": 180,
                "blocks_daily_emeralds": 150, "fm_daily_emeralds": 250, "gifts_daily_emeralds": 200,
                "cards_event_daily_emeralds": 60, "bf_call_limit": 0, "sol_draws": "smaragdai", "sol_packs": "pirkti", "sol_gift_value": 100,
                "gifts_open_now": False, "mm_mode": "doleriai", "mm_daily_dollars": 30_000,
                "boost_buy": False, "emerald_reserve": 500, "flashback_auto": True}},
    {"id": "be_ribu", "icon": "👑", "name": "Be ribų",
     "desc": "Visi moduliai, iki 1 000 smaragdų ir 10 000 000 dolerių per parą, be rezervo.",
     "enabled": ALL,
     "values": dict({k: 1000 for k in EMERALD_LIMIT_KEYS}, sol_draws="smaragdai", sol_packs="pirkti",
                    sol_gift_value=1000, gifts_open_now=True, mm_mode="energija", mm_daily_dollars=10_000_000,
                    boost_buy=True, emerald_reserve=0, flashback_auto=True),
     "confirm": "Robotas galės kasdien išleisti iki 1 000 smaragdų kiekvienam renginiui ir skambučiams, "
                "iki 10 000 000 dolerių mados mašinai, o smaragdų rezervo nebeliks.\n\n"
                "Deimantų robotas vis tiek niekada neleidžia.\n\nĮjungti „Be ribų“?"},
]


# ----------------------------------------------------------------------------
# Skaitymas ir pritaikymas
# ----------------------------------------------------------------------------
def read_current(ap):
    """Dabartiniai nustatymai iš veikiančio roboto (autopanele modulio)."""
    st = ap.state
    sol = ap.sol_profile()
    boost = ap.boost_settings()
    saved = st.get("fp_stats") if isinstance(st.get("fp_stats"), list) else list(ap.FP_ASYM_DEFAULT)
    fp_stats = [k for k, _ in FP_STATS if k in saved]   # visada ta pačia tvarka – kad nebūtų „pakeitimų“ be reikalo
    return {
        "enabled": [m for m in ALL if m in (ap.ctl.enabled or st.get("enabled") or [])],
        "emerald_reserve": ap.emerald_reserve(),
        "pets_dollar_reserve": ap.pets_dollar_reserve(),
        "bf_call_limit": ap.bf_call_limit(),
        "map_daily_emeralds": ap.map_daily_limit(),
        "sol_daily_emeralds": ap.sol_daily_limit(),
        "sol_draws": sol.get("draws", "smaragdai"),
        "sol_packs": sol.get("packs", "pirkti"),
        "sol_gift_value": int(sol.get("gift_value", 100) or 0),
        "dice_daily_emeralds": ap.dice_daily_limit(),
        "memory_daily_emeralds": ap.memory_daily_limit(),
        "board_daily_emeralds": ap.board_daily_limit(),
        "slot_daily_emeralds": ap.slot_daily_limit(),
        "blocks_daily_emeralds": ap.blocks_daily_limit(),
        "fm_daily_emeralds": ap.fm_daily_limit(),
        "gifts_daily_emeralds": ap.gifts_daily_limit(),
        "cards_event_daily_emeralds": ap.cards_event_daily_limit(),
        "gifts_open_now": bool(st.get("gifts_open_now")),
        "flashback_auto": bool(st.get("flashback_auto", True)),
        "fp_mode": "asim" if st.get("fp_mode") == "asim" else "sim",
        "fp_stats": fp_stats,
        "cards_decks": list(ap.cards_decks()),
        "mm_mode": st.get("mm_mode", "nemokamai"),
        "mm_daily_dollars": ap.mm_daily_limit(),
        "boost_buy": boost["buy"],
        "boost_dollar_reserve": int(boost["dollar_reserve"]),
        "boost_res_30_8": boost["reserve"]["30_8"],
        "boost_res_15_8": boost["reserve"]["15_8"],
        "boost_res_15_4": boost["reserve"]["15_4"],
    }


def with_preset(cfg, preset):
    new = dict(cfg)
    new.update(preset["values"])
    new["enabled"] = [m for m in ALL if m in preset["enabled"]]
    return new


def matching_preset(cfg):
    for p in reversed(PRESETS):
        if set(cfg["enabled"]) == set(p["enabled"]) and all(cfg.get(k) == v for k, v in p["values"].items()):
            return p["id"]
    return None


def fmt_value(v):
    if isinstance(v, bool):
        return "taip" if v else "ne"
    if isinstance(v, int):
        return f"{v:,}".replace(",", " ")
    if isinstance(v, list):
        return ", ".join(str(dict(FP_STATS).get(x, x)) for x in v) or "–"
    return str(v)


def apply(ap, cfg):
    """Įrašo nustatymus į roboto būseną (galioja iš karto, be paleidimo iš naujo). Grąžina pakeitimų sąrašą."""
    old = read_current(ap)
    st = ap.state
    changed = [k for k in cfg if k != "enabled" and cfg[k] != old.get(k)]
    on = [m for m in cfg["enabled"] if m not in old["enabled"]]
    off = [m for m in old["enabled"] if m not in cfg["enabled"]]

    for key in ("emerald_reserve", "bf_call_limit", "map_daily_emeralds", "sol_daily_emeralds", "dice_daily_emeralds",
                "memory_daily_emeralds", "board_daily_emeralds", "slot_daily_emeralds", "blocks_daily_emeralds",
                "fm_daily_emeralds", "gifts_daily_emeralds", "cards_event_daily_emeralds", "mm_daily_dollars", "gifts_open_now", "flashback_auto",
                "mm_mode"):
        st[key] = cfg[key]
    if "emerald_reserve" in changed:
        st.pop("reserve_noted", None)
    if "pets_dollar_reserve" in changed:   # nepakeista neįrašoma – ją pats nustato robotas, pirmą kartą pamatęs likutį
        st["pets_dollar_reserve"] = cfg["pets_dollar_reserve"]
        st.pop("pets_limit_noted", None)
    prof = dict(st.get("sol_profile") or {})
    prof.update(draws=cfg["sol_draws"], packs=cfg["sol_packs"], gift_value=cfg["sol_gift_value"], gift_value_set=True)
    st["sol_profile"] = prof
    if "fp_mode" in changed or "fp_stats" in changed:
        st.pop("fp_min_cost", None)  # kaina priklauso nuo režimo – bus sužinota iš naujo
    st["fp_mode"] = cfg["fp_mode"]
    if cfg["fp_stats"]:
        st["fp_stats"] = list(cfg["fp_stats"])
    decks = sorted({d for d in cfg.get("cards_decks") or [] if 1 <= d <= 20})
    st["cards_decks"] = decks
    if decks:
        st["cards_deck"] = decks[0]   # senesnei versijai
    else:
        st.pop("cards_deck", None)
    boost = dict(st.get("boost") if isinstance(st.get("boost"), dict) else {})
    boost["buy"] = cfg["boost_buy"]
    boost["dollar_reserve"] = cfg["boost_dollar_reserve"]
    boost["reserve"] = {"30_8": cfg["boost_res_30_8"], "15_8": cfg["boost_res_15_8"], "15_4": cfg["boost_res_15_4"]}
    st["boost"] = boost

    enabled = [m for m in ALL if m in cfg["enabled"]]
    st["enabled"] = list(enabled)
    st["known_tasks"] = list(ap.TASKS)
    ap.ctl.enabled = list(enabled)   # naujas sąrašas – kad nesutrukdytų tuo metu jį peržiūrinčiam tvarkaraščiui

    # pakeistus ar ką tik įjungtus modulius patikrinti netrukus, nelaukiant jų eilės
    owner = {key: mod for mod, fields in FIELDS.items() for _, key, _, _ in fields}
    kick = set(on) | {owner[k] for k in changed if k in owner}
    if "emerald_reserve" in changed:
        kick |= {"renginys", "kortu_renginys", "vaikinas"}
    for m in kick:
        if m in enabled:
            ap.schedule[m] = 0
    ap.save_state()

    notes = []
    if on:
        notes.append("įjungta: " + ", ".join(MODULES[m][1] for m in on))
    if off:
        notes.append("išjungta: " + ", ".join(MODULES[m][1] for m in off))
    for k in changed:
        notes.append(f"{LABELS.get(k, k)}: {fmt_value(old.get(k))} → {fmt_value(cfg[k])}")
    return notes


# ----------------------------------------------------------------------------
# Ką rodyti modulio kortelėje: šiandienos skaičius iš statistikos (raktai – kaip autopanele.stats) ir žodis prie jo:
# 1 pergalė, 2 pergalės, 10 pergalių
# ----------------------------------------------------------------------------
_WIN, _PRIZE, _CARD = ("pergalė", "pergalės", "pergalių"), ("prizas", "prizai", "prizų"), ("korta", "kortos", "kortų")
_TIMES, _BOOST = ("kartą", "kartus", "kartų"), ("priedas", "priedai", "priedų")
TODAY = {
    "dvikovos": (["arena_wins"], _WIN),
    "konkursas": (["bp_wins"], _WIN),
    "prizai": (["bp_claims"], _PRIZE),
    "dienos_prizai": (["daily_chests", "wheel_spins", "seven_day", "calendar_days"], _PRIZE),
    "dienos_uzduotys": (["quests"], ("užduotis", "užduotys", "užduočių")),
    "ladygram": (["ladygram"], ("įvertinimas", "įvertinimai", "įvertinimų")),
    "butas": (["apartment"], _TIMES),
    "klubo_sou": (["guild"], _TIMES),
    "vaikinas": (["kisses"], ("bučinys", "bučiniai", "bučinių")),
    "augintiniai": (["pets"], _TIMES),
    "masina": (["car_bonus"], _BOOST),
    "mados_taskai": (["fp_spent"], ("taškas", "taškai", "taškų")),
    "priedai": (["boost_used"], _BOOST),
    "sezonas": (["season_claims", "achievements"], _PRIZE),
    "renginys": (["memory_games", "dice_games", "blocks_games", "board_squares", "map_opened", "fm_opened",
                  "slot_spins"], ("žaidimas", "žaidimai", "žaidimų")),
    "kortos": (["cards_opened"], _CARD),
    "kortu_renginys": (["cards_event_opened"], _CARD),
    "mados_masina": (["mm_spins"], ("sukimas", "sukimai", "sukimų")),
}


def today_unit(key, n):
    """Žodis prie skaičiaus. Nuo 10 000 skaičius trumpinamas („12,3 tūkst.“), o po jo – visada daugiskaitos kilmininkas."""
    forms = TODAY[key][1]
    return forms[2] if n >= 10_000 else lt_plural(int(n), *forms)


# Statistikos diagramos: (raktas, pavadinimas, vienetai, papildomas paaiškinimas užvedus pelę)
CHARTS = [
    ("earn_dollars", "Uždirbta dolerių", "dol.", None),
    ("earn_emerald", "Uždirbta smaragdų", "smaragd.", None),
    ("earn_exp", "Patirtis", "patirties", None),
    ("arena_wins", "Arenos pergalės", "pergalių", "arena"),
    ("bp_wins", "Konkurso pergalės", "pergalių", "bp_compete"),
    ("earn_fashion_points", "Mados taškai", "taškų", None),
    ("earn_keys", "Raktai", "raktų", None),
    ("quests", "Dienos užduotys", "užduočių", None),
    ("clicks", "Roboto paspaudimai", "paspaudimų", None),
]
