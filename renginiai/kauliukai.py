"""
Kauliukai (renginys „dice“): 6 zonos po 6–8 daiktų; daiktas laimimas surinkus jo kauliukų kombinaciją(-as)
(3–4 kauliukai, pvz. 2-4-6-6). Žaidime ridenami 5 kauliukai, ne daugiau 3 kartų; tarp ridenimų pasirinkti
kauliukai užšaldomi. Viename žaidime atsiimama viena kombinacija – tada žaidimas baigiasi.
KAINOS: naujas žaidimas nemokamas kas 40 min. (kitaip 3 deimantai), kiekvienas ridenimas – 2 smaragdai,
o po 3-io ridenimo kitas ridenimas kainuoja DEIMANTUS. Todėl: žaidimas pradedamas tik kai jis nemokamas,
ridenama tik kai mygtuke smaragdų kaina (ne deimantų), deimantams sumažėjus užduotis sustabdoma.
Daiktas ir užšaldomi kauliukai renkami pagal tikslią tikimybę (dinaminis programavimas per visas baigtis).
"""

import functools
import itertools
import math
from collections import Counter

from playwright.sync_api import Error as PlaywrightError

import autopanele as ap   # bendros roboto funkcijos ir būsena


DICE_DAILY_EMERALDS = 300        # kauliukai: ne daugiau tiek smaragdų per parą („kauliukai <N>“; 0 – nežaisti)
DICE_ROLL_MAX_PRICE = 2          # kauliukai: ridenimas – ne brangiau nei tiek smaragdų
DICE_FREE_GAME_SEC = 40 * 60     # nemokamas žaidimas kas tiek (tikslus laikas – iš žaidimo)
DICE_N = 5                       # kiek kauliukų ridenama
DICE_SEL_START = ".dice-machine-controls .new-game-btn-and-timer > button"
DICE_SEL_ROLL = ".dice-machine-controls > button"
DICE_SEL_DIE = ".throwable-dices-wrapper .throwable-dice"
DICE_SEL_COMBO = ".dice-combinations-wrapper .dice-combination"
DICE_SEL_ZONE = ".zones-wrapper .dice-zone-selector-outer .dice-zone"
DICE_SEL_REWARD = ".zone-rewards-wrapper .rewards-wrapper .reward"


def _dice_outcomes(n):
    out = []
    for combo in itertools.combinations_with_replacement(range(1, 7), n):
        ways = math.factorial(n)
        for v in Counter(combo).values():
            ways //= math.factorial(v)
        out.append((combo, ways / 6 ** n))
    return out


DICE_OUTCOMES = {n: _dice_outcomes(n) for n in range(DICE_N + 1)}


def dice_contains(dice, combo):
    have = Counter(dice)
    return all(have[v] >= k for v, k in Counter(combo).items())


def dice_keep_candidates(dice, combos):
    """Prasmingi užšaldymo variantai: kauliukai, tinkantys vienai kombinacijai arba kelių sąjungai (jei telpa)."""
    have = Counter(dice)
    cands = {()}
    for mask in range(1, 1 << len(combos)):
        need = Counter()
        for i, cmb in enumerate(combos):
            if mask >> i & 1:
                need |= Counter(cmb)
        keep = tuple(sorted((have & need).elements()))
        if len(keep) <= DICE_N:
            cands.add(keep)
    return cands


def dice_solver(combos):
    """Grąžina (value, best_keep): value(kept, rolls) – tikimybė surinkti bent vieną kombinaciją."""
    combos = tuple(tuple(sorted(c)) for c in combos)

    @functools.lru_cache(maxsize=None)
    def value(kept, rolls):
        if rolls <= 0:
            return 0.0
        total = 0.0
        for out, p in DICE_OUTCOMES[DICE_N - len(kept)]:
            dice = tuple(sorted(kept + out))
            if any(dice_contains(dice, c) for c in combos):
                total += p
            elif rolls > 1:
                total += p * max(value(k, rolls - 1) for k in dice_keep_candidates(dice, combos))
        return total

    def best_keep(dice, rolls):
        return max(((k, value(k, rolls)) for k in dice_keep_candidates(dice, combos)),
                   key=lambda t: (t[1], -len(t[0])))

    return value, best_keep


def dice_open_combos(reward):
    return [[d["value"] for d in c["dice"]] for c in reward.get("combinations") or [] if not c.get("claimed")]


def dice_spent_today():
    st = ap.state.get("dice_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def dice_add_spent(n):
    ap.state["dice_spent"] = {"day": ap.game_day(), "em": dice_spent_today() + int(n)}
    ap.save_state()
    ap.count("dice_emeralds", n, quiet=True)


def dice_daily_limit():
    v = ap.state.get("dice_daily_emeralds", DICE_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else DICE_DAILY_EMERALDS


def dice_button_price(page, selector):
    """Mygtuko kainos ženkliukas: ('credits'|'emeralds'|'dollars'|None, suma). Mygtuko nėra – ('missing', 0)."""
    return page.evaluate("""sel => { const b = document.querySelector(sel); if (!b) return ['missing', 0];
        const t = b.querySelector('[class*="price-tag-"]'); if (!t) return [null, 0];
        const kind = (t.className.match(/price-tag-(\\w+)/) || [])[1] || '?';
        return [kind, parseInt(t.textContent.replace(/\\D/g, '')) || 0]; }""", selector)


def dice_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    if not body:
        return None
    try:
        return next(iter(body["data"]["dice"].values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def dice_task(page, path, left_sec=None):
    """Kauliukai: nemokamas žaidimas kas 40 min., iki 3 ridenimų už smaragdus, kombinacija atsiimama."""
    if dice_daily_limit() == 0:
        return 6 * 3600
    spy = ap.FmSpy(page, ops=("Dice",))
    try:
        return _dice(page, path, spy)
    finally:
        spy.close()


def _dice(page, path, spy):
    start = len(spy.items)
    ap.open_page(page, path, quiet=True)
    info = dice_body(spy, "DiceEventData", start, timeout=15)
    if not info:
        ap.log.info("Kauliukai: puslapio duomenų negauta – bandysiu po 30 min.")
        ap.want_html()
        return 30 * 60
    trc = info.get("total_rewards_count") or {}
    if trc.get("total") and (trc.get("owned") or 0) >= trc["total"]:
        ap.log.info("Kauliukai: visi daiktai surinkti.")
        return 12 * 3600
    credits0 = ap.fm_credits(page)
    sg = info.get("start_game_info") or {}
    rd = info.get("roll_dice_info") or {}
    zi = info.get("zone_info") or {}
    active_id = (zi.get("active_item_info") or {}).get("id")
    in_game = bool(info.get("is_event_started")) and int(rd.get("free_tries") or 0) > 0 and active_id
    if in_game:
        reward = next((r for r in (zi.get("rewards") or {}).get("regular") or [] if r["id"] == active_id), None)
        if not reward or not dice_open_combos(reward):
            in_game = False
    if not in_game:
        free_in = int(sg.get("free_game_timeleft") or 0)
        if free_in > 0:
            ap.log.info("Kauliukai: nemokamas žaidimas po %s.", ap.fmt_duration(free_in))
            return free_in + ap.COOLDOWN_BUFFER_SEC
        if not ap.reserve_allows(3 * DICE_ROLL_MAX_PRICE, "Kauliukai", page):
            return 3 * 3600
        if dice_spent_today() + 3 * DICE_ROLL_MAX_PRICE > dice_daily_limit():
            ap.log.info("Kauliukai: šiandien išleista %d/%d smaragd. – naujas žaidimas nepradedamas.",
                     dice_spent_today(), dice_daily_limit())
            return 3 * 3600
        zones = [z for z in info.get("zones_info") or [] if not z.get("is_locked") and not z.get("is_completed")]
        if not zones:
            ap.log.info("Kauliukai: atrakintų nebaigtų zonų nėra.")
            return 6 * 3600
        zone = zones[0]
        items = [r for r in (zone.get("rewards") or {}).get("regular") or [] if dice_open_combos(r)]
        if not items:
            ap.log.info("Kauliukai: zonoje „%s“ nebėra ko laimėti.", zone.get("name"))
            return 6 * 3600
        chances = {r["id"]: dice_solver(dice_open_combos(r))[0]((), 3) for r in items}
        reward = max(items, key=lambda r: (chances[r["id"]], len(dice_open_combos(r))))
        new_id = _dice_start(page, spy, info, zone, reward, credits0)
        if new_id is None:
            return 30 * 60
        if new_id is False:
            return 12 * 3600
        active_id, zi = new_id, None
        ap.count("dice_games", note=f"„{zone.get('name')}“: {reward.get('name')} "
                                 f"({' / '.join('-'.join(map(str, c)) for c in dice_open_combos(reward))}, "
                                 f"tikimybė {chances[reward['id']]:.0%})")
    return _dice_play(page, spy, reward, credits0)


def _dice_start(page, spy, info, zone, reward, credits0):
    """Nemokamai pradeda žaidimą dėl pasirinkto daikto. Grąžina aktyvaus daikto id, None (nepavyko) arba False (stabdyti)."""
    if not page.query_selector(DICE_SEL_REWARD):
        back = page.query_selector(".event-header-back-button")
        if back:
            ap.press(back)
            ap.nap(2)
            # baigtas (nebeturintis ridenimų) žaidimas klausia „Ar tikrai nori išeiti iš šio žaidimo?“ – Ok
            left = page.evaluate("""() => { const p = document.querySelector('#popup.react-popup');
                if (!p || !p.getClientRects().length || p.querySelector('[class*="price-tag"]')) return '';
                const msg = ((p.querySelector('#popupMessage') || {}).textContent || '').trim();
                if (!/i.eiti i. .io .aidimo/i.test(msg)) return '';
                const ok = [...p.querySelectorAll('#confirm-buttons-container button')]
                    .find(b => /^ok$/i.test(b.textContent.trim()));
                if (!ok) return ''; ok.click(); return msg; }""")
            if left:
                ap.nap(2)
    if not ap.wait_for(page, DICE_SEL_REWARD, timeout=10):
        ap.log.info("Kauliukai: daiktų sąrašo nerasta.")
        ap.want_html()
        return None
    zone_ids = [z["id"] for z in info.get("zones_info") or []]
    zones_el = page.query_selector_all(DICE_SEL_ZONE)
    zidx = zone_ids.index(zone["id"]) if zone["id"] in zone_ids else -1
    if 0 <= zidx < len(zones_el) and "current" not in (zones_el[zidx].get_attribute("class") or ""):
        ap.press(zones_el[zidx])
        ap.nap(2)
    ids = [r["id"] for r in (zone.get("rewards") or {}).get("regular") or []]
    els = page.query_selector_all(DICE_SEL_REWARD)
    if reward["id"] not in ids or len(els) != len(ids):
        ap.log.info("Kauliukai: daiktų sąrašas nesutampa su žaidimo duomenimis (%d/%d).", len(els), len(ids))
        ap.want_html()
        return None
    ap.press(els[ids.index(reward["id"])])
    ap.nap(1.5)
    ap.dice_close_info_popup(page)
    ap.nap(0.5)
    enter = next((b for b in ap.visible_elements(page, ".dice-zone-wrapper button, .zone-rewards-wrapper button")
                  if (b.text_content() or "").strip().upper() == "ĮEITI"), None)
    if not enter:
        ap.log.info("Kauliukai: mygtuko „Įeiti“ nerasta.")
        ap.want_html()
        return None
    ap.press(enter)
    if not ap.wait_for(page, DICE_SEL_START, timeout=10):
        ap.log.info("Kauliukai: žaidimo ekranas neatsidarė.")
        ap.want_html()
        return None
    ap.nap(1)
    kind, amount = dice_button_price(page, DICE_SEL_START)
    if kind is not None:
        ap.log.info("Kauliukai: „Pradėti žaidimą“ kainuoja (%s %s) – nespaudžiama, laukiama nemokamo.", amount, kind)
        return None
    start = len(spy.items)
    ap.press(page.query_selector(DICE_SEL_START))
    d = dice_body(spy, "EventDiceStartGame", start)
    if not d:
        txt = ap.dice_close_info_popup(page)
        ap.log.info("Kauliukai: žaidimas neprasidėjo%s.", f" ({txt})" if txt else "")
        return None
    credits = (d.get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        return dice_diamond_alarm(credits0, credits)
    if d.get("status") != 1:
        ap.log.info("Kauliukai: žaidimas neprasidėjo (%s).", d.get("message"))
        ap.dice_close_info_popup(page)
        return None
    got = ((d.get("zone_info") or {}).get("active_item_info") or {}).get("id")
    if got != reward["id"]:
        ap.log.warning("Kauliukai: žaidžiama dėl kito daikto (%s), nei pasirinkta (%s).", got, reward["id"])
    return got or reward["id"]


def dice_diamond_alarm(before, after):
    ap.log.warning("Kauliukai: DEIMANTŲ SUMAŽĖJO (%s → %s) – užduotis sustabdoma!", before, after)
    ap.notify_problem(ap.MSG_TASK_FAILING, task="kauliukai (deimantai)", n=1)
    ap.state["dice_daily_emeralds"] = 0
    ap.save_state()
    return False


def dice_read_dom(page):
    """Kauliukų vertės ir užšaldymas iš puslapio (atsarginis variantas, kai serverio atsakymo nėra)."""
    return page.evaluate("""sel => [...document.querySelectorAll(sel)].map(d => {
        const s = d.querySelector('[class*="throwable-dice-"]');
        return {value: s ? +(s.className.match(/throwable-dice-(\\d)/) || [])[1] || 0 : 0,
                freezed: /freez|frozen/.test(d.className)}; })""", DICE_SEL_DIE)


def _dice_play(page, spy, reward, credits0):
    combos = dice_open_combos(reward)
    if not combos:
        return 5 * 60
    _, best_keep = dice_solver(combos)
    name = reward.get("name") or "daiktas"
    ap.wait_for(page, DICE_SEL_ROLL, timeout=10)
    dice, rolls_done = None, 0
    while True:
        kind, price = dice_button_price(page, DICE_SEL_ROLL)
        if kind != "emeralds" or not 0 < price <= DICE_ROLL_MAX_PRICE:
            if kind == "credits":
                ap.log.info("Kauliukai: ridenimai už smaragdus baigėsi (toliau – deimantai, nespaudžiama).")
            elif kind != "emeralds":
                ap.log.info("Kauliukai: ridenimo kaina neatpažinta (%s %s) – nespaudžiama.", price, kind)
            break
        if dice_spent_today() + price > dice_daily_limit():
            ap.log.info("Kauliukai: šiandien išleista %d/%d smaragd. – daugiau neridenama.", dice_spent_today(), dice_daily_limit())
            break
        if not ap.reserve_allows(price, "Kauliukai", page):
            break
        start = len(spy.items)
        ap.press(page.query_selector(DICE_SEL_ROLL))
        d = dice_body(spy, "EventDiceRoll", start)
        if not d:
            ap.log.warning("Kauliukai: atsakymo į ridenimą negauta – stabdoma.")
            break
        credits = (d.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            dice_diamond_alarm(credits0, credits)
            return 12 * 3600
        if d.get("status") != 1:
            ap.log.info("Kauliukai: ridenimas nepriimtas (%s).", d.get("message"))
            ap.dice_close_info_popup(page)
            break
        dice_add_spent(price)
        rolls_done += 1
        info = d.get("dice_info") or []
        dice = [int(x.get("value") or 0) for x in info]
        frozen = [bool(x.get("freezed")) for x in info]
        rd = d.get("roll_dice_info") or {}
        tries = int(rd.get("free_tries") or 0)
        cur = d.get("current_combinations") or []
        claimable = [c for c in cur if c.get("claimable") and not c.get("claimed")]
        ap.log.info("Kauliukai: %s ridenimas → %s%s", ["1-as", "2-as", "3-ias"][min(rolls_done, 3) - 1],
                 " ".join(map(str, dice)), " – KOMBINACIJA!" if claimable else "")
        ap.nap(2.5)  # kauliukų animacija
        if claimable:
            return _dice_claim(page, spy, claimable[0], cur, name, credits0)
        if tries <= 0 or (rd.get("price") or {}).get("credits"):
            break
        keep, p = best_keep(tuple(dice), tries)
        want = Counter(keep)
        target = [False] * len(dice)
        for i in sorted(range(len(dice)), key=lambda i: not frozen[i]):  # pirmiausia jau užšaldyti
            if want[dice[i]] > 0:
                want[dice[i]] -= 1
                target[i] = True
        els = page.query_selector_all(DICE_SEL_DIE)
        if len(els) != len(dice):
            ap.log.info("Kauliukų puslapyje %d, o žaidimo duomenyse %d – užšaldymas praleidžiamas.", len(els), len(dice))
        else:
            for i in range(len(dice)):
                if frozen[i] != target[i]:
                    start = len(spy.items)
                    ap.press(els[i])
                    f = dice_body(spy, "EventDiceFreeze", start, timeout=8)
                    if not f or f.get("status") != 1:
                        ap.log.info("Kauliukai: užšaldyti %d-o kauliuko nepavyko (%s).", i + 1, (f or {}).get("message"))
                        ap.dice_close_info_popup(page)
                        break
                    frozen[i] = target[i]
                    ap.nap(0.4)
        ap.log.info("Kauliukai: užšaldyta %s – tikimybė laimėti %.0f%% (liko ridenimų: %d).",
                 " ".join(map(str, keep)) or "nieko", p * 100, tries)
        ap.random_delay()
    ap.log.info("Kauliukai: šį kartą kombinacijos nesurinkta (%s, ridenimų %d) | šiandien %d/%d smaragd.",
             name, rolls_done, dice_spent_today(), dice_daily_limit())
    ap.count("dice_lost", quiet=True)
    return dice_next_wait(page)


def _dice_claim(page, spy, combo, cur, name, credits0):
    idx = [c.get("index") for c in cur].index(combo.get("index"))
    rows = page.query_selector_all(DICE_SEL_COMBO)
    btn = rows[idx].query_selector("button") if idx < len(rows) else None
    if not btn:
        ap.log.info("Kauliukai: mygtuko „Atsiimti“ nerasta.")
        ap.want_html()
        return 10 * 60
    start = len(spy.items)
    ap.press(btn)
    d = dice_body(spy, "EventDiceClaimCombination", start)
    if not d or d.get("status") != 1:
        ap.log.info("Kauliukai: kombinacijos atsiimti nepavyko (%s).", (d or {}).get("message"))
        ap.dice_close_info_popup(page)
        return 10 * 60
    credits = (d.get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        dice_diamond_alarm(credits0, credits)
        return 12 * 3600
    combo_txt = "-".join(str(x.get("value")) for x in combo.get("dice") or [])
    ap.count("dice_combos", note=f"{name}: {combo_txt}")
    if d.get("is_zone_completed"):
        ap.count("dice_zones", note=(d.get("zone_info") or {}).get("name") or "")
    ap.nap(2)
    for _ in range(3):  # „gavai daiktą“ ir pan. langeliai
        if not ap.dice_close_info_popup(page):
            break
        ap.nap(1)
    ap.log.info("Kauliukai: atsiimta kombinacija %s (%s) | šiandien %d/%d smaragd.", combo_txt, name,
             dice_spent_today(), dice_daily_limit())
    sg = d.get("start_game_info") or {}
    if sg.get("free_game_timeleft"):
        return int(sg["free_game_timeleft"]) + ap.COOLDOWN_BUFFER_SEC
    return dice_next_wait(page)


def dice_next_wait(page):
    try:
        left = page.evaluate("""() => { const b = document.querySelector('.new-game-btn-and-timer .timer b');
            if (!b) return null; const p = b.textContent.trim().split(':').map(Number);
            return p.some(isNaN) ? null : p.reduce((a, x) => a * 60 + x, 0); }""")
    except PlaywrightError:
        left = None
    return (int(left) if left else DICE_FREE_GAME_SEC) + ap.COOLDOWN_BUFFER_SEC
