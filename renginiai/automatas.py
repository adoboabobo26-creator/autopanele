"""
Lošimų automatas (renginys „slot“, pvz. „Ledo šokis“): sukimas kainuoja 3 smaragdus ir vieną gyvybę
(iki 5, atsistato kas ~25 min.). Sukimas duoda monetų; už monetas atidaromos dovanų dėžės (10/20/30 monetų)
su renginio daiktais. Sukama tik kol yra gyvybių ir kaina – vien smaragdai; deimantais robotas niekada nemoka.
Dėžės imamos pigiausios (daugiausia daiktų už monetas). Juokdariai (už smaragdus/deimantus) neperkami.
"""

import autopanele as ap   # bendros roboto funkcijos ir būsena


SLOT_DAILY_EMERALDS = 180        # lošimų automatas: smaragdų per parą sukimams („automatas <N>“; 0 – nesukti)
SLOT_TRY_SEC = 25 * 60


def slot_spent_today():
    st = ap.state.get("slot_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def slot_add_spent(n):
    ap.state["slot_spent"] = {"day": ap.game_day(), "em": slot_spent_today() + int(n)}
    ap.save_state()
    ap.count("slot_emeralds", n, quiet=True)


def slot_daily_limit():
    v = ap.state.get("slot_daily_emeralds", SLOT_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else SLOT_DAILY_EMERALDS


def slot_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    try:
        return next(iter(body["data"]["slot"].values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def slot_task(page, path, left_sec=None):
    spy = ap.FmSpy(page, ops=("Slot",))
    try:
        return _slot(page, path, spy)
    finally:
        spy.close()


def _slot_diamonds_dropped(credits0, d):
    credits = ((d or {}).get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        ap.log.warning("Lošimų automatas: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        ap.notify_problem(ap.MSG_TASK_FAILING, task="lošimų automatas (deimantai)", n=1)
        return True
    return False


def _slot(page, path, spy):
    start = len(spy.items)
    ap.open_page(page, path, quiet=True)
    info = slot_body(spy, "SlotEventData", start, timeout=15)
    if not info:
        ap.log.info("Lošimų automatas: puslapio duomenų negauta – bandysiu po 30 min.")
        ap.want_html()
        return 30 * 60
    if info.get("is_event_completed"):
        ap.log.info("Lošimų automatas: visi daiktai surinkti.")
        return 12 * 3600
    credits0 = ap.fm_credits(page)
    tries = info.get("tries_info") or {}
    coins = int(tries.get("coins") or 0)
    spins = won = 0
    # 1) sukimai – kol yra gyvybių, kaina vien smaragdais, neviršytas paros limitas ir rezervas
    while True:
        price = tries.get("spin_price") or {}
        em = int(price.get("emeralds") or 0)
        if int(tries.get("emerald_tries_amount") or 0) <= 0 or price.get("credits") or price.get("dollars") or not em:
            break
        if slot_spent_today() + em > slot_daily_limit():
            if spins == 0 and slot_daily_limit():
                ap.log.info("Lošimų automatas: šiandien jau išleista %d/%d smaragd.", slot_spent_today(), slot_daily_limit())
            break
        if not ap.reserve_allows(em, "Lošimų automatas", page):
            break
        tag = page.evaluate("() => { const t = document.querySelector('.price-per-spin-wrapper .amount');"
                            " return t ? [t.className, parseInt(t.textContent.replace(/\\D/g, '')) || 0] : null; }")
        if not tag or "emerald" not in tag[0] or "credit" in tag[0] or tag[1] != em:
            ap.log.info("Lošimų automatas: sukimo kaina ne smaragdais (%s) – nesukama.", tag)
            ap.want_html()
            break
        btn = page.query_selector(".spin-btn")
        if not btn:
            ap.log.info("Lošimų automatas: mygtuko „Spin“ nerasta.")
            ap.want_html()
            break
        start = len(spy.items)
        btn.click()
        d = slot_body(spy, "EventSlotSpinRolls", start, timeout=12)
        if _slot_diamonds_dropped(credits0, d):
            return 12 * 3600
        if not d or d.get("status") != 1:
            ap.log.info("Lošimų automatas: sukimas nepavyko (%s).", (d or {}).get("message"))
            break
        spins += 1
        slot_add_spent(em)
        gain = sum(int((r.get("rewards") or {}).get("coins") or 0) for r in d.get("spin_result") or [])
        won += gain
        ap.count("slot_spins", quiet=True)
        if gain:
            ap.count("slot_coins", gain, quiet=True)
        tries = d.get("tries_info") or {}
        coins = int(tries.get("coins") or coins + gain)
        ap.nap(4.5)  # būgnų animacija
    if spins:
        ap.log.info("Lošimų automatas: sukta %d k. (%d smaragd.), laimėta %d monetų – turima %d.", spins, spins * 3, won, coins)
    # 2) dėžės už monetas – pigiausia nebaigta zona
    got = _slot_buy_boxes(page, path, spy, info, coins, credits0)
    if got is False:
        return 12 * 3600
    # 3) kitas kartas – kol gyvybės dar ne pilnos (jos nekaupiamos virš maksimumo)
    have = int(tries.get("emerald_tries_amount") or 0)
    mx = int(tries.get("max_emerald_tries_amount") or 5)
    nxt = int(tries.get("time_until_regenerate_emerald_try") or SLOT_TRY_SEC)
    if have >= mx:
        if slot_spent_today() + 3 > slot_daily_limit() or slot_daily_limit() == 0:
            return 3 * 3600  # paros limitas išnaudotas – patikrinama vėliau
        return 30 * 60
    return slot_wait(have, mx, nxt)


def slot_wait(have, mx, nxt):
    """Grįžtama, kai iki pilnų trūksta vienos gyvybės – pilnos jos nebesikaupia."""
    return nxt + max(0, mx - have - 2) * SLOT_TRY_SEC + ap.COOLDOWN_BUFFER_SEC


def _slot_buy_boxes(page, path, spy, info, coins, credits0):
    """Atidaro dėžes, kol užtenka monetų. Grąžina laimėtų daiktų skaičių arba False (sumažėjo deimantų)."""
    zones = list(enumerate(info.get("zones_info") or [], start=1))
    got, names = 0, []
    for _round in range(3):
        cand = [(int(z.get("reward_coins_price") or 0), i, z) for i, z in zones
                if not z.get("is_completed") and z.get("reward_coins_price")
                and (z.get("total_rewards_count") or {}).get("owned", 0) < (z.get("total_rewards_count") or {}).get("total", 1)]
        cand = [c for c in cand if c[0] <= coins]
        if not cand:
            break
        price, idx, zone = min(cand, key=lambda c: c[0])
        ap.open_page(page, path, quiet=True)
        if not ap.wait_for(page, f".zone-wrapper.zone-{idx}", timeout=10):
            ap.want_html()
            break
        page.click(f".zone-wrapper.zone-{idx}")
        if not ap.wait_for(page, ".play-btn-wrapper .btn-price-tag", timeout=10):
            ap.log.info("Lošimų automatas: dėžės mygtuko nerasta.")
            ap.want_html()
            break
        ap.nap(1)
        completed = False
        while coins >= price and not completed:
            tag = page.evaluate("""() => { const b = document.querySelector('.play-btn-wrapper .btn-price-tag');
                const m = document.querySelector('.multiplier-button');
                return b ? [b.className, parseInt(b.textContent.replace(/\\D/g, '')) || 0, m ? m.textContent.trim() : ''] : null; }""")
            if (not tag or " coins" not in f" {tag[0]} " or "credit" in tag[0] or "emerald" in tag[0]
                    or tag[1] != price or tag[2].lower() not in ("x1", "")):
                ap.log.info("Lošimų automatas: dėžės kaina neatitinka (%s) – neatidaroma.", tag)
                ap.want_html()
                return got
            start = len(spy.items)
            page.click(".play-btn-wrapper .btn-price-tag.coins")
            d = slot_body(spy, "EventSlotBuyReward", start, timeout=12)
            if _slot_diamonds_dropped(credits0, d):
                return False
            if not d or d.get("status") != 1:
                ap.log.info("Lošimų automatas: dėžė neatsidarė (%s).", (d or {}).get("message"))
                return got
            coins -= price
            rw = d.get("rewards") or {}
            for x in (rw.get("regular") or []) + (rw.get("final") or []):
                names.append(x.get("name") or x.get("type_name") or "daiktas")
                ap.count("slot_items", note=f"{x.get('name') or 'daiktas'} ({zone.get('name')})", quiet=True)
            if rw.get("final") or rw.get("event_final"):
                ap.count("slot_zones", note=zone.get("name") or "zona")
            got += 1
            completed = bool(d.get("is_zone_completed"))
            if d.get("is_event_completed"):
                completed = True
            if completed:
                zone["is_completed"] = True
            ap.nap(2.5)
            for _ in range(3):
                if not ap.dice_close_info_popup(page):
                    break
                ap.nap(1)
    if got:
        ap.log.info("Lošimų automatas: atidaryta dėžių %d – %s; monetų liko %d.", got, ", ".join(names), coins)
    return got
