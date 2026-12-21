"""
Lentelė (renginys „board“, pvz. „Tamsioji žiema“): zonoje 3×3 uždarų dėžučių; radus tris vienodus –
laimima (daiktas, doleriai ...). Dėžutės brangsta: 1, 1, 1, 2, 3 smaragdai, toliau – deimantai. Robotas
atidaro tik smaragdines ir laukia, kol lentelė nemokamai atsinaujins (laikmatis). „Pradėti žaidimą“ už
deimantus NIEKADA nespaudžiamas – tik kai nemokamas. Smaragdų – ne daugiau paros ribos („lentele <N>“)
ir ne žemiau bendro rezervo.
"""

import autopanele as ap   # bendros roboto funkcijos ir būsena


BOARD_DAILY_EMERALDS = 100       # lentelė: smaragdų per parą dėžutėms („lentele <N>“; 0 – nežaisti)
BOARD_SQUARE_SEL = ".board-grid-wrapper .board-grid-item"


def board_spent_today():
    st = ap.state.get("board_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def board_add_spent(n):
    ap.state["board_spent"] = {"day": ap.game_day(), "em": board_spent_today() + int(n)}
    ap.save_state()
    ap.count("board_emeralds", n, quiet=True)


def board_daily_limit():
    v = ap.state.get("board_daily_emeralds", BOARD_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else BOARD_DAILY_EMERALDS


def board_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    try:
        data = body["data"]["board"]
        return data.get("EventInfo") or next(iter(data.values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def board_task(page, path, left_sec=None):
    spy = ap.FmSpy(page, ops=("Board",))
    try:
        return _board(page, path, spy)
    finally:
        spy.close()


def _board_closed(zone):
    """Uždarų dėžučių indeksai (eilutėmis, kaip puslapyje) pagal serverio duomenis."""
    cells = [c for row in (zone or {}).get("map") or [] for c in row]
    return [i for i, c in enumerate(cells) if not c.get("is_opened") and not c.get("pending")]


def _board_emerald_price(zone):
    """Dėžutės kaina, jei ji vien smaragdais; kitaip (deimantai, doleriai) – 0."""
    price = (zone or {}).get("price_open_square") or {}
    return 0 if price.get("credits") or price.get("dollars") else int(price.get("emeralds") or 0)


def _board_reward_name(x):
    if x.get("type_name") in ("Dollars", "Emeralds", "Credits", "FashionPoints") or not x.get("name"):
        return f'{x.get("tooltip") or x.get("type_name") or "prizas"} {x.get("amount") or ""}'.strip()
    return x["name"]


def _board_wait(reset_info, playable_left, limited, failed):
    t = int((reset_info or {}).get("free_game_timeleft") or 0)
    if failed:
        return 30 * 60
    if playable_left and limited:
        return 3 * 3600  # paros riba / rezervas
    return max(60, t + ap.COOLDOWN_BUFFER_SEC) if t > 0 else 30 * 60  # laukiama nemokamos lentelės


def _board_free_reset(page, spy, reset_info, credits0):
    """Paspaudžia „Pradėti žaidimą“ tik jei jis nemokamas. Grąžina naujus zonos duomenis arba None."""
    if not (reset_info or {}).get("is_reset_allowed") or int((reset_info or {}).get("free_game_timeleft") or 0) > 0:
        return None
    btn = page.evaluate("""() => { const b = document.querySelector('.reset-wrap button');
        if (!b) return null;
        const p = b.querySelector('.price-tag-credits, .price-tag-emeralds, .price-tag-dollars, [class*="icon-currency"]');
        return {disabled: b.classList.contains('btn-disabled') || b.disabled,
                price: p ? (parseInt(p.textContent.replace(/\\D/g, '')) || 0) : 0, cls: p ? p.className : ''}; }""")
    if not btn or btn["disabled"] or btn["price"]:
        if btn and not btn["disabled"] and btn["price"]:
            ap.log.info("Lentelė: „Pradėti žaidimą“ kainuoja (%s %s) – nespaudžiama, laukiama nemokamo.", btn["price"], btn["cls"])
        return None
    start = len(spy.items)
    page.click(".reset-wrap button")
    d = None
    for _ in range(24):  # operacija vadinasi tiksliai „Board“ (kitos – GetBoardData, OpenBoardSquare)
        hit = [b for op, b in spy.items[start:] if op == "Board"]
        if hit:
            try:
                d = hit[-1]["data"]["board"]["ResetBoardMutation"]
            except (KeyError, TypeError):
                d = None
            break
        page.wait_for_timeout(500)
    credits = ap.fm_credits(page)
    if credits0 is not None and credits is not None and credits < credits0:
        ap.log.warning("Lentelė: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        ap.notify_problem(ap.MSG_TASK_FAILING, task="lentelė (deimantai)", n=1)
        return False
    if not d or d.get("status") != 1:
        ap.log.info("Lentelė: nauja lentelė nepradėta (%s).", (d or {}).get("message"))
        return None
    ap.log.info("Lentelė: pradėta nauja lentelė (nemokamai).")
    ap.nap(2)
    return d


def _board(page, path, spy):
    start = len(spy.items)
    ap.open_page(page, path, quiet=True)
    info = board_body(spy, "GetBoardData", start, timeout=15)
    if not info:
        ap.log.info("Lentelė: puslapio duomenų negauta – bandysiu po 30 min.")
        ap.want_html()
        return 30 * 60
    if info.get("is_event_completed"):
        ap.log.info("Lentelė: visi daiktai surinkti.")
        return 12 * 3600
    if not info.get("can_be_played", True):
        ap.log.info("Lentelė: renginio dabar žaisti negalima.")
        return 6 * 3600
    zone = info.get("zone_info") or {}
    reset_info = info.get("reset_board_info") or {}
    credits0 = ap.fm_credits(page)
    if not ap.wait_for(page, BOARD_SQUARE_SEL, timeout=15):
        ap.log.info("Lentelė: dėžučių puslapyje nerasta.")
        ap.want_html()
        return 30 * 60
    ap.nap(1.5)  # lentelės atsiradimo animacija
    opened = items = spent = 0
    limited = failed = False
    found = []
    for _board_round in range(3):  # kitas ratas – jei buvo nemokamai pradėta nauja lentelė
        closed = _board_closed(zone)
        if not closed or not _board_emerald_price(zone):  # lentelė išnaudota (likusios – tik už deimantus)
            d = _board_free_reset(page, spy, reset_info, credits0)
            if d is False:
                return 12 * 3600
            if not d:
                break
            reset_info = d.get("reset_board_info") or reset_info
            zone = dict(zone, map=d.get("map") or [], price_open_square=d.get("price_open_square") or zone.get("price_open_square"))
            continue
        while closed and _board_emerald_price(zone):
            em = _board_emerald_price(zone)
            if board_spent_today() + em > board_daily_limit():
                if board_daily_limit():
                    ap.log.info("Lentelė: šiandien jau išleista %d/%d smaragd.", board_spent_today(), board_daily_limit())
                limited = True
                break
            if not ap.reserve_allows(em, "Lentelė", page):
                limited = True
                break
            idx = closed[0]
            squares = page.query_selector_all(BOARD_SQUARE_SEL)
            if idx >= len(squares):
                ap.log.info("Lentelė: dėžučių puslapyje %d, o duomenyse %d – stabdoma.", len(squares), len(closed))
                ap.want_html()
                failed = True
                break
            sq = squares[idx]
            tag = sq.evaluate("""e => { const t = e.querySelector('.board-price-tag');
                return {cls: e.className, price: t ? [t.className, parseInt(t.textContent.replace(/\\D/g, '')) || 0] : null}; }""")
            if (" opened" in f" {tag['cls']} " or not tag["price"] or "emerald" not in tag["price"][0]
                    or "credit" in tag["price"][0] or tag["price"][1] != em):
                ap.log.info("Lentelė: dėžutės kaina puslapyje neatitinka (%s) – neatidaroma.", tag)
                ap.want_html()
                failed = True
                break
            start = len(spy.items)
            sq.click()
            d = board_body(spy, "OpenBoardSquare", start, timeout=12)
            credits = ap.fm_credits(page)
            if credits0 is not None and credits is not None and credits < credits0:
                ap.log.warning("Lentelė: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
                ap.notify_problem(ap.MSG_TASK_FAILING, task="lentelė (deimantai)", n=1)
                return 12 * 3600
            if not d or d.get("status") != 1:
                ap.log.info("Lentelė: dėžutė neatsidarė (%s).", (d or {}).get("message"))
                failed = True
                break
            opened += 1
            spent += em
            board_add_spent(em)
            ap.count("board_squares", quiet=True)
            rw = d.get("rewards") or {}
            for x in (rw.get("regular") or []) + (rw.get("final") or []):
                name = _board_reward_name(x)
                found.append(name)
                items += 1
                ap.count("board_items", note=f"{name} ({zone.get('name') or 'zona'})", quiet=True)
            if rw.get("final"):
                ap.count("board_zones", note=zone.get("name") or "zona")
            reset_info = d.get("reset_board_info") or reset_info
            if d.get("is_event_completed"):
                ap.log.info("Lentelė: atidaryta %d dėž., laimėta: %s. Renginys užbaigtas!", opened, ", ".join(found) or "–")
                return 12 * 3600
            if d.get("is_zone_completed"):
                ap.log.info("Lentelė: zona „%s“ užbaigta – kita zona.", zone.get("name") or "?")
                ap.log.info("Lentelė: atidaryta %d dėž. (%d smaragd.), laimėta prizų %d%s.", opened, spent, items,
                         f" – {', '.join(found)}" if found else "")
                return 60  # kita zona – iš naujo nuskaitomas puslapis
            zone = d.get("zone_info") or zone
            closed = _board_closed(zone)
            ap.nap(1.5)  # dėžutės atidarymo animacija
        if failed or limited:
            break
    if opened:
        ap.log.info("Lentelė: atidaryta %d dėž. (%d smaragd.), laimėta prizų %d%s.", opened, spent, items,
                 f" – {', '.join(found)}" if found else "")
    return _board_wait(reset_info, bool(_board_closed(zone)) and bool(_board_emerald_price(zone)), limited, failed)
