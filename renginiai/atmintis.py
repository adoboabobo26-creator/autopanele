"""
Atminties žaidimas (renginys „memory“): lentelėje (pvz. 4×3) uždarytos kortelės poromis. Atverčiamos dvi:
jei vienodos – lieka atverstos ir duoda prizą (daiktą, kaspinėlių ...), jei ne – užsiverčia atgal.
Kortelė kainuoja 2 smaragdus (kol yra nemokamų bandymų – nemokamai). Robotas įsimena kiekvieną pamatytą
kortelę (state["memory_cards"]), todėl pirma atverčia žinomas poras, o nežinomą kortelę – tik kai poros nėra.
„Pradėti žaidimą“ (nauja lentelė) spaudžiamas tik kai jis nemokamas; deimantais niekada nemokama.
"""

import random

import autopanele as ap   # bendros roboto funkcijos ir būsena


MEMORY_DAILY_EMERALDS = 100      # atmintis: smaragdų per parą kortelėms („atmintis <N>“; 0 – tik nemokami bandymai)
MEMORY_CELL_SEL = ".memory-grid-wrapper > div"
MEMORY_CURRENCY_KEYS = {"Dollars": "earn_dollars", "Emeralds": "earn_emerald", "FashionPoints": "earn_fashion_points"}


def memory_spent_today():
    st = ap.state.get("memory_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def memory_add_spent(n):
    ap.state["memory_spent"] = {"day": ap.game_day(), "em": memory_spent_today() + int(n)}
    ap.save_state()
    ap.count("memory_emeralds", n, quiet=True)


def memory_daily_limit():
    v = ap.state.get("memory_daily_emeralds", MEMORY_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else MEMORY_DAILY_EMERALDS


def memory_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    try:
        data = body["data"]["memory"]
        return data.get("EventInfo") or next(iter(data.values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def memory_task(page, path, left_sec=None):
    spy = ap.FmSpy(page, ops=("Memory",))  # MemoryEventData, EventMemoryOpenGridSquareMutation, EventMemoryResetBoardMutation
    try:
        return _memory(page, path, spy)
    finally:
        spy.close()


def _memory_cells(zone):
    """Langeliai pagal serverio duomenis: {(x, y): (dom_index, būsena, reikšmė)}; būsena – closed / pending / matched.
    Netikri (tušti formos) langeliai praleidžiami, bet DOM indeksą užima (žaidimas juos irgi piešia)."""
    cells, i = {}, 0
    for x, row in enumerate((zone or {}).get("map") or []):
        for y, c in enumerate(row or []):
            c = c or {}
            v = c.get("value")
            if c.get("is_opened") is None or (c.get("is_opened") and not v):
                kind = None  # netikras langelis
            elif c.get("is_opened"):
                kind = "matched"
            elif c.get("pending"):
                kind = "pending"
            else:
                kind = "closed"
            if kind:
                cells[(x, y)] = (i, kind, v or None)
            i += 1
    return cells


def _memory_price(zone):
    """Kiek smaragdų kainuos kita kortelė: 0 – nemokamas bandymas; None – kaina ne smaragdais (deimantai / doleriai)."""
    if int((zone or {}).get("free_tries_left") or 0) > 0:
        return 0
    price = (zone or {}).get("open_square_price") or {}
    if price.get("credits") or price.get("dollars"):
        return None
    return int(price.get("emeralds") or 0) or None


class _MemoryBook:
    """Pamatytų kortelių atmintis (išlieka tarp paleidimų). seen – kas tikrai matyta atvertus;
    map – reikšmės, kurias serveris atsiunčia dar neatverstoms (naudojamos, kol jos neprieštarauja tikroms)."""
    def __init__(self, event_id, zone_id):
        key = f"{event_id}:{zone_id}"
        st = ap.state.get("memory_cards")
        if not isinstance(st, dict) or st.get("key") != key:
            st = {"key": key, "seen": {}, "map_ok": True, "matched": 0}
        self.st = st
        ap.state["memory_cards"] = st

    def forget(self):
        self.st.update(seen={}, map_ok=True, matched=0)

    def sync(self, cells):
        matched = sum(1 for _, k, _ in cells.values() if k == "matched")
        if matched < self.st.get("matched", 0):  # atverstų sumažėjo – lentelė pradėta iš naujo (pvz. ranka)
            self.forget()
        self.st["matched"] = matched

    def value(self, pos, cells):
        v = self.st["seen"].get(f"{pos[0]},{pos[1]}")
        if v is None and self.st.get("map_ok") and pos in cells:
            v = cells[pos][2]
        return v

    def saw(self, pos, value, cells):
        if value is None:
            return
        k = f"{pos[0]},{pos[1]}"
        old = self.st["seen"].get(k)
        if old is not None and old != value:  # įsiminta neteisingai – lentelė pasikeitusi
            self.st["seen"] = {}
        if self.st.get("map_ok") and pos in cells and cells[pos][2] not in (None, value):
            self.st["map_ok"] = False  # serverio reikšmės neatverstoms – ne tikros; jomis nebesiremiama
        self.st["seen"][k] = value


def _memory_pick(cells, book, pending):
    """Kurią kortelę versti. pending – jau atversta pirmoji poros kortelė (arba None)."""
    closed = [p for p, (_, k, _) in cells.items() if k == "closed" and p != pending]
    if not closed:
        return None
    known = {p: book.value(p, cells) for p in closed}
    known = {p: v for p, v in known.items() if v is not None}
    unknown = [p for p in closed if p not in known]
    if pending is not None:
        pv = book.value(pending, cells)
        match = [p for p, v in known.items() if pv is not None and v == pv]
        return match[0] if match else random.choice(unknown or closed)
    by_value = {}
    for p, v in known.items():
        by_value.setdefault(v, []).append(p)
    pair = next((ps for ps in by_value.values() if len(ps) >= 2), None)
    if pair:
        return pair[0]
    return random.choice(unknown or closed)


def _memory_free_reset(page, spy, info, credits0):
    """„Pradėti žaidimą“ – tik nemokamas (reset_cooldown 0). Grąžina ResetBoardMutation duomenis, None arba False (deimantai)."""
    if not info.get("is_reset_allowed") or int(info.get("reset_cooldown") or 0) > 0:
        return None
    btn = page.evaluate("""() => { const b = document.querySelector('.memory-grid-and-btn-wrapper .reset-wrap button');
        if (!b) return null;
        const tag = b.querySelector('.price-tag');
        return {free: b.classList.contains('btn-free-reset') && (!tag || tag.classList.contains('hidden')),
                disabled: b.classList.contains('btn-disabled') || b.disabled}; }""")
    if not btn or btn["disabled"] or not btn["free"]:
        if btn and not btn["disabled"]:
            ap.log.info("Atmintis: „Pradėti žaidimą“ ne nemokamas – nespaudžiama, laukiama nemokamo.")
        return None
    start = len(spy.items)
    # mygtukas nuolat „pulsuoja“ (CSS animacija), todėl Playwright page.click() jo niekada nelaiko stabiliu – spaudžiama JS
    if not ap.click(page, ".memory-grid-and-btn-wrapper .reset-wrap button"):
        return None
    d = memory_body(spy, "ResetBoard", start, timeout=12)
    credits = ap.fm_credits(page)
    if credits0 is not None and credits is not None and credits < credits0:
        ap.log.warning("Atmintis: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        ap.notify_problem(ap.MSG_TASK_FAILING, task="atminties žaidimas (deimantai)", n=1)
        return False
    if not d or d.get("status") != 1:
        ap.log.info("Atmintis: nauja lentelė nepradėta (%s).", (d or {}).get("message"))
        return None
    ap.count("memory_games", note="nemokamai")
    ap.nap(6)  # kortelės sumaišomos ir išdėliojamos (animacija)
    return d


def _memory_rewards(d, zone_name, found):
    rw = d.get("rewards") or {}
    earned = {}
    for x in (rw.get("regular") or []) + (rw.get("collectible") or []) + (rw.get("final") or []):
        key = MEMORY_CURRENCY_KEYS.get(x.get("type_name"))
        if key and x.get("amount"):
            earned[key] = earned.get(key, 0) + int(x["amount"])
            continue
        name = ap._board_reward_name(x)
        found.append(name)
        ap.count("memory_items", note=f"{name} ({zone_name})", quiet=True)
    if earned:
        ap.count_earnings("Atminties žaidimas", earned, src="memory")
    if rw.get("final"):
        ap.count("memory_zones", note=zone_name)


def _memory_open(page, spy, cells, pos, em, credits0):
    """Atverčia vieną kortelę. Grąžina OpenGridSquareMutation duomenis, None (nepavyko) arba False (deimantai)."""
    idx = cells[pos][0]
    for attempt in range(2):
        els = page.query_selector_all(MEMORY_CELL_SEL)
        if idx >= len(els):
            ap.log.info("Atmintis: kortelių puslapyje %d, o duomenyse daugiau – stabdoma.", len(els))
            ap.want_html()
            return None
        el = els[idx]
        tag = el.evaluate("""e => { const t = e.querySelector('.square-price-tag');
            return {cls: e.className, price: t ? [t.className, parseInt(t.textContent.replace(/\\D/g, '')) || 0] : null}; }""")
        cls = f" {tag['cls']} "
        if " memory-grid-item " not in cls or " opened " in cls or " pending " in cls or "fake" in cls:
            ap.log.info("Atmintis: kortelė puslapyje atrodo kitaip nei duomenyse (%s) – neatverčiama.", tag["cls"])
            ap.want_html()
            return None
        if em and (not tag["price"] or "emerald" not in tag["price"][0] or "credit" in tag["price"][0]
                   or tag["price"][1] != em):
            ap.log.info("Atmintis: kortelės kaina puslapyje neatitinka (%s) – neatverčiama.", tag["price"])
            ap.want_html()
            return None
        if not em and tag["price"]:
            ap.log.info("Atmintis: kortelė turėjo būti nemokama, bet rodoma kaina (%s) – neatverčiama.", tag["price"])
            ap.want_html()
            return None
        start = len(spy.items)
        ap.press(el)  # kortelės irgi animuojamos – spaudžiama JS (kaip visur robote)
        d = memory_body(spy, "OpenGridSquare", start, timeout=8)
        credits = ap.fm_credits(page)
        if credits0 is not None and credits is not None and credits < credits0:
            ap.log.warning("Atmintis: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
            ap.notify_problem(ap.MSG_TASK_FAILING, task="atminties žaidimas (deimantai)", n=1)
            return False
        if d:
            return d
        ap.nap(3)  # kortelės dar užsiverčia / sprogsta (animacija) – spaudimas ignoruotas
    return None


def _memory(page, path, spy):
    start = len(spy.items)
    ap.open_page(page, path, quiet=True)
    info = memory_body(spy, "MemoryEventData", start, timeout=15)
    if not info:
        ap.log.info("Atmintis: puslapio duomenų negauta – bandysiu po 30 min.")
        ap.want_html()
        return 30 * 60
    if not info.get("can_be_played", True):
        ap.log.info("Atmintis: renginio dabar žaisti negalima.")
        return 6 * 3600
    zone = info.get("zone_info") or {}
    if zone.get("same_squares_count") not in (None, 2):
        ap.log.info("Atmintis: kortelės ne poromis (po %s) – robotas tokio dar nemoka.", zone.get("same_squares_count"))
        ap.want_html()
        return 12 * 3600
    zone_name = zone.get("name") or "zona"
    if zone.get("is_completed"):
        ap.log.info("Atmintis: zona „%s“ jau užbaigta – visi prizai surinkti.", zone_name)
        return 12 * 3600
    book = _MemoryBook(info.get("id"), zone.get("id"))
    credits0 = ap.fm_credits(page)
    if not ap.wait_for(page, MEMORY_CELL_SEL, timeout=15):
        ap.log.info("Atmintis: kortelių puslapyje nerasta.")
        ap.want_html()
        return 30 * 60
    ap.nap(4)  # kortelių atsiradimo animacija
    flips = pairs = spent = 0
    found = []
    limited = failed = False
    for _memory_round in range(3):  # kitas ratas – jei buvo nemokamai pradėta nauja lentelė
        cells = _memory_cells(zone)
        closed = [p for p, (_, k, _) in cells.items() if k in ("closed", "pending")]
        if not info.get("has_played_event") or not closed:
            d = _memory_free_reset(page, spy, info, credits0)
            if d is False:
                return 12 * 3600
            if not d:
                break
            book.forget()
            info = dict(info, has_played_event=True, reset_cooldown=d.get("reset_cooldown"),
                        is_reset_allowed=d.get("is_reset_allowed"))
            zone = dict(zone, map=d.get("map") or [], free_tries_left=d.get("free_tries_left", zone.get("free_tries_left")))
            ap.log.info("Atmintis: pradėta nauja lentelė (nemokamai).")
            continue
        book.sync(cells)
        pending = next((p for p, (_, k, _) in cells.items() if k == "pending"), None)
        while True:
            pos = _memory_pick(cells, book, pending)
            if pos is None:
                break
            em = _memory_price(zone)
            if em is None:
                ap.log.info("Atmintis: nemokamų bandymų nėra, o kortelė kainuoja ne smaragdais – laukiama.")
                limited = True
                break
            # poros pradžiai reikia sumos abiem kortelėms (kad pirmoji neliktų viena)
            free = int(zone.get("free_tries_left") or 0)
            full = _memory_price(dict(zone, free_tries_left=0))
            if pending is None and free < 2 and full is None:
                ap.log.info("Atmintis: antroji kortelė kainuotų ne smaragdais – pora nepradedama.")
                limited = True
                break
            need = em if pending is not None else em + (0 if free >= 2 else full)
            if need and memory_spent_today() + need > memory_daily_limit():
                if memory_daily_limit():
                    ap.log.info("Atmintis: šiandien jau išleista %d/%d smaragd.", memory_spent_today(), memory_daily_limit())
                limited = True
                break
            if need and not ap.reserve_allows(need, "Atmintis", page):
                limited = True
                break
            d = _memory_open(page, spy, cells, pos, em, credits0)
            if d is False:
                return 12 * 3600
            if not d or d.get("status") != 1:
                ap.log.info("Atmintis: kortelė neatsivertė (%s).", (d or {}).get("message"))
                failed = True
                break
            flips += 1
            ap.count("memory_flips", quiet=True)
            if em:
                spent += em
                memory_add_spent(em)
            sq = d.get("square_info") or {}
            value = sq.get("value")
            book.saw(pos, value, cells)
            first = pending
            zone = d.get("zone_info") or zone
            info = dict(info, **{k: v for k, v in (d.get("event_info") or {}).items() if k in ("reset_cooldown", "is_reset_allowed")})
            cells = _memory_cells(zone)
            if first is None:
                pending = pos
                ap.nap(1.5)  # kortelės atsivertimo animacija
                continue
            pending = None
            if value is not None and value == book.value(first, cells) or (cells.get(pos) or (0, ""))[1] == "matched":
                pairs += 1
                ap.count("memory_pairs", quiet=True)
                _memory_rewards(d, zone_name, found)
                ap.nap(3)  # poros „sprogimo“ animacija
            else:
                ap.nap(3.5)  # kortelės užsiverčia atgal
            book.sync(cells)
            ap.save_state()
            if zone.get("is_completed"):
                ap.log.info("Atmintis: zona „%s“ užbaigta – kita zona.", zone_name)
                ap.log.info("Atmintis: atversta %d kort. (%d smaragd.), porų %d%s.", flips, spent, pairs,
                         f" – {', '.join(found)}" if found else "")
                return 60  # kita zona – iš naujo nuskaitomas puslapis
        ap.save_state()
        if failed or limited:
            break
        if any(k in ("closed", "pending") for _, k, _ in _memory_cells(zone).values()):
            break  # dar liko kortelių, bet nebėra kuo žaisti
    if flips:
        ap.log.info("Atmintis: atversta %d kort. (%d smaragd.), porų %d%s.", flips, spent, pairs,
                 f" – {', '.join(found)}" if found else "")
    if failed:
        return 30 * 60
    if limited:
        return 3 * 3600
    t = int(info.get("reset_cooldown") or 0)
    left = any(k in ("closed", "pending") for _, k, _ in _memory_cells(zone).values())
    if not left:
        return max(60, t + ap.COOLDOWN_BUFFER_SEC) if t > 0 else 30 * 60  # laukiama nemokamos naujos lentelės
    return 3 * 3600
