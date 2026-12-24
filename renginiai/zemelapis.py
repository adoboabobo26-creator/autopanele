"""
Žemėlapiai (renginys „map“): 6 zonos, kiekvienoje 11×11 langelių ir 36 paslėpti daiktai (+ finalinis prizas).
Užuominų nėra: atverstas langelis – arba daikto dalis, arba tuščias (sužinoma tik iš serverio atsakymo).
Langelis kainuoja 1 bandymą (daugiausiai 5, +1 kas 10 min.) IR 2 smaragdus; be bandymų kaina – deimantais.
"""

import random
import time

import autopanele as ap   # bendros roboto funkcijos ir būsena


MAP_PRICE_SEL = ".zone-grid-price-area-wrapper .square-price-tag"
MAP_REWARD_KEYS = {"fashion": "earn_fashion_points", "mados": "earn_fashion_points", "dollar": "earn_dollars",
                   "doler": "earn_dollars", "emerald": "earn_emerald", "smarag": "earn_emerald", "key": "earn_keys",
                   "rakt": "earn_keys", "exp": "earn_exp"}
MAP_TRIES_SEL = ".currency-tries .currency-circle-full"


def map_spent_today():
    st = ap.state.get("map_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def map_daily_limit():
    v = ap.state.get("map_daily_emeralds", ap.MAP_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else ap.MAP_DAILY_EMERALDS


def map_choose(cols, n, opened, hits):
    """
    Kurį langelį versti. Daiktai guli grupelėmis (linijomis / krūvelėmis): šalia rasto daikto – ~40 % tikimybė,
    kitur – ~20 %. Todėl:
      1) pirma – rastų daiktų šoniniai kaimynai; jei du daiktai jau vienoje linijoje – linija tęsiama (kaip jūrų mūšis);
         įstrižai – mažas balas;
      2) jei kaimynų neliko – „medžioklė“ šachmatine tvarka (r + c lyginis), renkantis langelius su daugiausiai
         neatverstų kaimynų (radus daiktą, aplink bus kur ieškoti).
    """
    rows = (n + cols - 1) // cols

    def at(r, c):
        return r * cols + c if 0 <= r < rows and 0 <= c < cols and r * cols + c < n else None
    cand = [i for i in range(n) if i not in opened]
    if not cand:
        return None
    score = {}
    for i in cand:
        r, c = divmod(i, cols)
        sc = 0.0
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            j = at(r + dr, c + dc)
            if j in hits:
                sc += 2
                if at(r + 2 * dr, c + 2 * dc) in hits:
                    sc += 2  # tęsia liniją
        for dr, dc in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            if at(r + dr, c + dc) in hits:
                sc += 0.5
        score[i] = sc
    best = max(score.values())
    if best > 0:
        return random.choice([i for i in cand if score[i] == best])

    def hunt(i):
        r, c = divmod(i, cols)
        closed = sum(1 for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1))
                     if at(r + dr, c + dc) is not None and at(r + dr, c + dc) not in opened)
        return ((r + c) % 2 == 0, closed)
    top = max(hunt(i) for i in cand)
    return random.choice([i for i in cand if hunt(i) == top])


def map_enter_zone(page, path):
    """
    Atidaro renginį (path=None – lieka dabartiniame puslapyje); jei rodomas žemėlapis – „Įeiti“ į aktyvią zoną ir
    lange dar kartą „Įeiti“. True – langeliai matomi.
    """
    if path:
        ap.open_page(page, path)
    # laukiama, kol pasirodys arba langeliai, arba zonų sąrašas (lėtai kraunantis – iki 20 s)
    ap.wait_for(page, f"{ap.SEL_GRID_SQUARE}, .map-zone-status", timeout=20)
    if page.query_selector(ap.SEL_GRID_SQUARE):
        return True
    btn = page.query_selector(".map-zone-status.active .map-zone-enter-btn")
    if not btn:
        return map_next_zone(page)
    ap.press(btn)
    for _ in range(20):
        ap.nap(0.5)
        second = page.evaluate_handle("""() => [...document.querySelectorAll('.map-details-popup button, .zone-details-wrapper button')]
            .find(b => b.getClientRects().length && /įeiti/i.test(b.innerText)) || null""")
        if second.evaluate("e => !!e"):
            second.evaluate("e => e.click()")
            ap.count("clicks")
            break
    return ap.wait_for(page, ap.SEL_GRID_SQUARE, timeout=15)


MAP_HOOK_JS = """() => {
    // Atsako į langelio atvertimą (GraphQL „EventMapsOpenGrid“) kopija į window.__apMap – kad nereikėtų skaityti tinklo
    if (window.__apMapHooked) return;
    window.__apMapHooked = true;
    const orig = window.fetch;
    window.fetch = async function (...args) {
        const res = await orig.apply(this, args);
        try {
            const body = args[1] && args[1].body;
            if (typeof body === 'string' && body.includes('EventMapsOpenGrid')) {
                const vars = JSON.parse(body).variables || {};
                res.clone().json().then(j => { window.__apMap = {vars, data: ((j.data || {}).maps || {}).OpenGridBoxMutation || null}; })
                    .catch(() => {});
            }
        } catch (e) {}
        return res;
    };
}"""
MAP_STATE_JS = """sel => {
    const sq = [...document.querySelectorAll(sel)];
    const m = (document.body.innerText.match(/(\\d+)\\s*\\/\\s*37\\b/) || [])[1];
    const cr = document.querySelector('#player-credits');
    const price = document.querySelector('.zone-grid-price-area-wrapper .square-price-tag');
    return {opened: sq.map(s => s.classList.contains('opened')),
            tries: document.querySelectorAll('.currency-tries .currency-circle-full').length,
            found: m ? +m : null,
            credits: cr ? parseInt(cr.textContent.replace(/\\D/g, '')) : null,
            priceCls: price ? price.className : '', price: price ? parseInt(price.textContent) : null,
            timer: ((document.querySelector('.currency-timer-new-try b') || {}).textContent || '').trim()};
}"""


def map_next_zone(page):
    """
    Aktyvios zonos nėra (ankstesnė baigta). Kita zona atsirakina pati po laikmačio – arba iškart už deimantus
    („Atrakinti“), ko robotas NIEKADA nespaudžia. Atidaro pirmos nebaigtos zonos langą: jei jame paprastas „Įeiti“
    (be kainos) – įeina; jei rodoma „Atsirakins po ...“ – įsimena laiką (state["map_unlock_at"]). True – įėjo.
    """
    z = page.query_selector(".map-zone-status:not(.completed) .map-zone-enter-btn")
    if not z:
        ap.log.info("Žemėlapis: visos zonos baigtos! 🎉")
        ap.state["map_unlock_at"] = time.time() + 24 * 3600
        return False
    ap.press(z)
    ap.nap(2.5)
    info = page.evaluate("""() => { const pop = document.querySelector('.map-details-popup');
        if (!pop || !pop.getClientRects().length) return null;
        const btns = [...pop.querySelectorAll('button')].filter(b => b.getClientRects().length && /įeiti/i.test(b.innerText));
        const free = btns.find(b => !b.querySelector('[class*=price], [class*=credit], [class*=diamond]') && !/credit|price/.test(b.className));
        if (free) free.setAttribute('data-ap-enter', '1');
        const m = pop.innerText.match(/Atsirakins po\\s*([\\d:]+)/i);
        return {free: !!free, timer: m ? m[1] : ''}; }""")
    if info and info["free"]:
        ap.press(page.query_selector("[data-ap-enter='1']"))
        ap.log.info("Žemėlapis: įeinama į kitą zoną.")
        return ap.wait_for(page, ap.SEL_GRID_SQUARE, timeout=15)
    left = ap.parse_timer((info or {}).get("timer"))
    if left:
        if abs(ap.state.get("map_unlock_at", 0) - (time.time() + left)) > 300:
            ap.log.info("Žemėlapis: kita zona atsirakins %s (už deimantus – niekada).", ap.when(time.time() + left))
        ap.state["map_unlock_at"] = time.time() + left
    else:
        ap.log.info("Žemėlapis: kitos zonos būsena neaiški – tikrinsiu po 1 val.")
        ap.want_html()
        ap.state["map_unlock_at"] = time.time() + 3600
    ap.save_state()
    return False


def map_task(page, path):
    limit = map_daily_limit()
    if not limit:
        ap.log.info("Žemėlapis išjungtas (zemelapis 0).")
        return 6 * 3600
    if not map_enter_zone(page, path):
        return max(300, ap.state.get("map_unlock_at", time.time() + 3600) - time.time() + 120)
    cells = ap.state.setdefault("map_cells", {})
    flips = found_now = 0
    st = page.evaluate(MAP_STATE_JS, ap.SEL_GRID_SQUARE)
    if (st["found"] or 0) >= 37 or (st["opened"] and all(st["opened"])):
        # rodoma jau baigta zona (žaidimas atsimena paskutinę) – grįžtama į žemėlapį ir einama į aktyvią
        ap.log.info("Žemėlapis: rodoma baigta zona (%s/37) – einama į kitą.", st["found"])
        back = page.query_selector(".event-header-back-button")
        if back:
            ap.press(back)
            ap.wait_for(page, ".map-zone-status", timeout=15)  # laukiama, kol tikrai pasirodys zonų sąrašas
            ap.nap(1)
        if not map_enter_zone(page, None) or (page.evaluate(MAP_STATE_JS, ap.SEL_GRID_SQUARE)["found"] or 0) >= 37:
            return max(300, ap.state.get("map_unlock_at", time.time() + 3600) - time.time() + 120)
        cells.clear()
        st = page.evaluate(MAP_STATE_JS, ap.SEL_GRID_SQUARE)
    credits_start = st["credits"]
    while flips < 5 and st["tries"]:
        # Saugikliai: kaina turi būti smaragdais ir ne didesnė nei MAP_MAX_PRICE (be bandymų ji – deimantais)
        if "icon-currency-emeralds" not in st["priceCls"].split() or not st["price"] or st["price"] > ap.MAP_MAX_PRICE:
            ap.log.info("Žemėlapis: langelio kaina %s (%s) – nespaudžiama.", st["price"], st["priceCls"].split()[-1:] or "?")
            break
        price = st["price"]
        if map_spent_today() + price > limit:
            ap.log.info("Žemėlapis: šiandien jau išleista %d smaragdų (riba %d).", map_spent_today(), limit)
            break
        if not ap.reserve_allows(price, "Žemėlapis", page):
            break
        opened = {i for i, o in enumerate(st["opened"]) if o}
        hits = set(cells.get("hits", [])) & opened
        cols = (page.evaluate(ap.GRID_READ_JS, ap.SEL_GRID_SQUARE) or {}).get("cols") or 11
        i = map_choose(cols, len(st["opened"]), opened, hits)
        if i is None:
            ap.log.info("Žemėlapis: neatverstų langelių neliko.")
            break
        page.evaluate(MAP_HOOK_JS)
        page.evaluate("() => { window.__apMap = null; }")
        ap.press(page.query_selector_all(ap.SEL_GRID_SQUARE)[i])
        after, answer = st, None
        for k in range(24):  # iki 12 s: laukiama, kol langelis bus atverstas
            ap.nap(0.5)
            after = page.evaluate(MAP_STATE_JS, ap.SEL_GRID_SQUARE)
            answer = page.evaluate("() => window.__apMap")
            if i < len(after["opened"]) and after["opened"][i] and (answer or after["found"] != st["found"] or k > 6):
                break
        if not (i < len(after["opened"]) and after["opened"][i]):
            ap.log.warning("Žemėlapis: langelis neatsivertė – stabdoma.")
            ap.want_html()
            return ap.ERROR_RETRY_MIN * 60
        data = (answer or {}).get("data") or {}
        if data and data.get("status") not in (1, None):
            ap.log.warning("Žemėlapis: žaidimas atsakė „%s“ – stabdoma.", data.get("message") or data.get("code"))
            ap.want_html()
            break
        # Deimantai: jei jų sumažėjo – iškart stabdoma ir renginys išjungiamas
        credits_now = (data.get("lady_stats") or {}).get("credits", after["credits"])
        if credits_start is not None and credits_now is not None and credits_now < credits_start:
            ap.log.warning("Žemėlapis: SUMAŽĖJO DEIMANTŲ (%s → %s)! Renginys išjungiamas.", credits_start, credits_now)
            ap.notify_problem(ap.MSG_CRASH, err="žemėlapyje sumažėjo deimantų – renginys išjungtas")
            ap.state["map_daily_emeralds"] = 0
            ap.save_state()
            return 12 * 3600
        zone = ((answer or {}).get("vars") or {}).get("zoneId") or cells.get("zone") or "?"
        if cells.get("zone") != zone:  # nauja zona – rezultatai iš naujo
            cells.clear()
            cells.update({"zone": zone, "hits": [], "miss": []})
        flips += 1
        ap.state["map_spent"] = {"day": ap.game_day(), "em": map_spent_today() + price}
        ap.count("map_emeralds", price, quiet=True)
        # Kiekvienas langelis duoda ką nors (mados taškų, dolerių, priedų); zonos daiktas – tik jei padidėja x/37
        rewards = data.get("rewards") or []
        zone_count = data.get("total_zone_rewards_count") or {}
        owned = zone_count.get("owned", after["found"])
        hit = owned is not None and st["found"] is not None and owned > st["found"]
        r, c = divmod(i, cols)
        earned, extras = {}, []
        for rw in rewards:
            kind = (rw.get("type_name") or rw.get("tooltip") or "").lower()
            key = next((v for k, v in MAP_REWARD_KEYS.items() if k in kind), None)
            if key and rw.get("amount") and not rw.get("item"):
                earned[key] = earned.get(key, 0) + rw["amount"]
            elif not hit:
                extras.append(rw.get("tooltip") or rw.get("type_name") or "?")
        if earned:
            ap.count_earnings("Žemėlapio langelis", earned, src="map")
        for x in extras:
            ap.count("map_boosters", note=x)
        if hit:
            found_now += 1
            cells["hits"].append(i)
            item = next((rw.get("item") for rw in rewards if rw.get("item")), None) or {}
            ap.count("map_found", note=f"{r + 1} eil., {c + 1} stulp.: {item.get('name') or item.get('tooltip') or 'drabužis'}"
                  f" – zonoje {owned}/{zone_count.get('total', 37)}")
        else:
            cells["miss"].append(i)
            ap.count("map_opened", quiet=True)
        ap.save_state()
        if owned is not None:
            after["found"] = owned
        if data.get("is_zone_completed") or (owned or 0) >= (zone_count.get("total") or 37):
            ap.count("map_zones")
            ap.log.info("Žemėlapis: zona baigta – surinkti visi daiktai! 🎉")
            ap.notify(random.choice(ap.MSG_MAP_ZONE), event="map")
            cells.clear()
            ap.save_state()
            return 120  # kitą zoną – netrukus
        st = after
        ap.random_delay()
        st = page.evaluate(MAP_STATE_JS, ap.SEL_GRID_SQUARE)
    hits = set(cells.get("hits", []))
    ap.note_board("map", width=11, have=st["found"], total=37,
                  grid="".join("x" if i in hits and o else "o" if o else "." for i, o in enumerate(st["opened"])))
    if flips:
        ap.log.info("Žemėlapis: atversta %d (rasta %d), zonoje surinkta %s/37 | šiandien išleista %d/%d smaragd.",
                 flips, found_now, st["found"] if st["found"] is not None else "?", map_spent_today(), limit)
    elif not st["tries"]:
        ap.log.info("Žemėlapis: bandymų nėra (kitas po %s), zonoje surinkta %s/37.", st["timer"] or "?",
                 st["found"] if st["found"] is not None else "?")
    # kitas kartas: kol susikaups ~4 bandymai (bet ne 5 – tada atsistatymas sustotų)
    nxt = ap.parse_timer(st["timer"]) or ap.MAP_TRY_SEC
    return max(300, nxt + 3 * ap.MAP_TRY_SEC)
