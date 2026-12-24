"""
Soliteris: kortą nuo stalo galima paimti, jei ji 1 aukštesnė arba žemesnė už atverstą; K ir A jungiasi
(žaidimo užuomina prie K rodo „A arba Q“)
"""

import random
import time

from playwright.sync_api import Error as PlaywrightError

import autopanele as ap   # bendros roboto funkcijos ir būsena


SOL_STATE_JS = """() => {
    const R = {A: 1, J: 11, Q: 12, K: 13};
    const rankOf = el => {
        const t = el.querySelector('.card-type');
        let r = t ? t.textContent.trim() : '';
        if (!r) { const m = (el.className || '').match(/\\bcard-(10|[2-9AJQK])\\b/); r = m ? m[1] : ''; }
        return R[r] || +r || null;
    };
    const shown = el => {
        if (!el.getClientRects().length) return false;
        const cs = getComputedStyle(el);
        return cs.visibility !== 'hidden' && +cs.opacity > 0.1;
    };
    document.querySelectorAll('[data-ap-target]').forEach(e => e.removeAttribute('data-ap-target'));
    const cols = [...document.querySelectorAll('.solitaire-table-cards-wrapper .table-cards-column')].map(col =>
        [...col.querySelectorAll('.solitaire-table-card')].filter(shown)
            .map(c => ({rank: rankOf(c), gift: !!c.querySelector('.reward-icon')})));
    const drawnAll = [...document.querySelectorAll('.solitaire-drawn-card')];
    const d = drawnAll.filter(x => !x.classList.contains('empty-draw')).pop() || drawnAll[0];
    const deck = document.querySelector('.solitaire-draw-card-regular');
    const left = deck && deck.querySelector('.cards-left');
    const price = deck && deck.querySelector('.price-tag');
    const dtimer = deck && deck.querySelector('.timer b');
    // Naujo žaidimo mygtukas: imamas matomas mygtukas be jokios kainos (pvz. „Nemokama kaladė“), jei toks yra
    const priced = b => !!b.querySelector('[class*="credit"], [class*="diamond"], [class*="currency"], [class*="price"]')
                        || /\\d/.test(b.textContent);
    const ngBtns = [...document.querySelectorAll('.solitaire-new-game-wrapper button')].filter(b => b.getClientRects().length);
    ngBtns.forEach(b => b.removeAttribute('data-ap-newgame'));
    const freeBtn = ngBtns.find(b => !priced(b));
    if (freeBtn) freeBtn.setAttribute('data-ap-newgame', '1');
    const btn = freeBtn || ngBtns[0];
    const timer = document.querySelector('.solitaire-new-game-wrapper .timer b');
    const zone = document.querySelector('.solitaire-zones-selector-item.current .zone-progress');
    const zname = document.querySelector('.solitaire-zone-rewards-wrapper.active .solitaire-zone-name');
    return {
        cols,
        drawn: d ? {empty: d.classList.contains('empty-draw'), joker: /joker/.test(d.className),
                    rank: d.classList.contains('empty-draw') ? null : rankOf(d)} : null,
        deck: deck ? {left: left ? parseInt(left.textContent) || 0 : 0,
                      price: price ? parseInt((price.querySelector('.price-amount') || price).textContent) || null : 0,
                      emeralds: !!(price && price.querySelector('.currency-emeralds'))
                                && !price.querySelector('[class*="credit"], [class*="diamond"]'),
                      timer: dtimer && dtimer.getClientRects().length ? dtimer.textContent.trim() : '',
                      extra: !!deck.querySelector('.buy-extra-pack')} : null,
        newGame: btn ? {text: btn.textContent.trim(), paid: !freeBtn,
                        freeText: !!freeBtn && /nemokam/i.test(freeBtn.textContent)} : null,
        timer: timer && timer.getClientRects().length ? timer.textContent.trim() : '',
        zone: zone ? zone.textContent.trim() : '', zoneName: zname ? zname.textContent.trim() : '',
    };
}"""

SOL_TARGET_JS = """([col, idx]) => {
    const shown = el => el.getClientRects().length
        && getComputedStyle(el).visibility !== 'hidden' && +getComputedStyle(el).opacity > 0.1;
    const c = document.querySelectorAll('.solitaire-table-cards-wrapper .table-cards-column')[col];
    const cards = c ? [...c.querySelectorAll('.solitaire-table-card')].filter(shown) : [];
    if (cards[idx]) cards[idx].setAttribute('data-ap-target', '1');
    return !!cards[idx];
}"""


def sol_wait_change(page, done, path, timeout=8):
    """
    Laukia, kol lenta pasikeis taip, kaip tikėtasi (done(būsena) == True). Jei animacija užstrigo (pvz. naršyklės
    langas sumažintas – tada žaidimo animacijos nevyksta), puslapis perkraunamas ir būsena tikrinama iš serverio.
    Grąžina naują būseną arba None.
    """
    for _ in range(int(timeout / 0.5)):
        ap.nap(0.5)
        st = page.evaluate(SOL_STATE_JS)
        if done(st):
            return st
    page.goto(ap.BASE_URL + path, wait_until="domcontentloaded")
    ap.wait_for(page, ".solitaire-table-cards-wrapper", timeout=15)
    ap.close_deal_popup(page)
    for _ in range(10):
        ap.nap(0.5)
        st = page.evaluate(SOL_STATE_JS)
        if done(st):
            ap.log.info("Soliteris: animacija užstrigo – perkrauta, veiksmas įvyko.")
            return st
    return None


def sol_zone_switched(before, after):
    """Ar žaidimas perėjo į kitą zoną (paimta paskutinė zonos dovana → iškart nauja lenta)."""
    if not after.get("zone"):
        return False
    if before.get("zoneName") and after.get("zoneName") and after["zoneName"] != before["zoneName"]:
        return True
    return after["zone"] != before.get("zone") and after["zone"].replace(" ", "").startswith("0/")


def sol_wait_dealt(page, timeout=15):
    """Laukia, kol lenta bus išdalyta: kortų ant stalo ir kaladėje skaičius 2 s nesikeičia (iki timeout s)."""
    prev, same = None, 0
    for _ in range(int(timeout / 0.5)):
        ap.nap(0.5)
        cur = page.evaluate(SOL_STATE_JS)
        now = (sum(len(c) for c in cur["cols"]), (cur["deck"] or {}).get("left", 0))
        same = same + 1 if now == prev else 0
        prev = now
        if now[0] > 0 and same >= 4:
            return cur
    return None


SOL_STALL_ALERT_H = 2            # soliteris: pranešti, jei tiek valandų nėra jokios pažangos, nors yra ką daryti


def sol_watchdog(st):
    """
    Jei lenta, kaladė ir zonos progresas nesikeičia SOL_STALL_ALERT_H valandų, nors yra nemokamas traukimas ar
    nemokamas naujas žaidimas (t. y. robotas turėtų galėti ką nors daryti) – vieną kartą pažymima Discord'e.
    """
    deck = st["deck"] or {}
    sig = f'{sol_board_key(st["cols"])}#{deck.get("left", 0)}#{st["zone"]}'
    now = time.time()
    prog = ap.state.get("sol_progress") or {}
    if prog.get("sig") != sig:
        ap.state["sol_progress"] = {"sig": sig, "ts": now}
        ap.save_state()
        return
    ng = st["newGame"] or {}
    can_act = (deck.get("left", 0) > 0 and deck.get("price") == 0) or \
              (ng and not ng.get("paid") and (ng.get("freeText") or not ap.parse_timer(st["timer"])))
    if can_act and now - prog.get("ts", now) >= SOL_STALL_ALERT_H * 3600 and not prog.get("alerted"):
        prog["alerted"] = True
        ap.state["sol_progress"] = prog
        ap.save_state()
        msg = (f"Soliteris jau {SOL_STALL_ALERT_H} val. nejuda, nors yra ką daryti (nemokamas traukimas ar naujas "
               f"žaidimas) – gal užstrigo? Zona {st['zone'] or '?'}, kaladėje {deck.get('left', 0)}.")
        ap.log.warning(msg)
        ap.want_html()
        ap.notify("🃏 " + msg, ping=True)


def sol_rank(rank):
    return {1: "A", 11: "J", 12: "Q", 13: "K"}.get(rank, str(rank) if rank else "?")


def sol_unreached(cols):
    """Kiek dovanų dar nesurinkta: dovana gaunama tik paėmus jos kortą (atidengti nepakanka)."""
    return sum(1 for col in cols for c in col if c["gift"])


def sol_best_seq(cols, top, limit=None):
    """
    Geriausia grandinė kortų, kurias galima paimti iš eilės nuo atverstos kortos top (None – džokeris, tinka bet kuri).
    Perrenka visas galimas ėjimų sekas (ne atsitiktinai): pirmiausia – kuo daugiau paimtų dovanų kortų, tada – atidengtų
    (kad kitą kartą jas būtų galima paimti), tada – kuo ilgesnė grandinė, tada – kortos iš stulpelių su dovanomis,
    tada – iš ilgesnių stulpelių. Grąžina stulpelių numerių sąrašą (kuria tvarka imti).
    """
    ranks = [[c["rank"] for c in col] for col in cols]
    gifts = [[bool(c["gift"]) for c in col] for col in cols]
    gift_col = [any(g) for g in gifts]
    lens = [len(col) for col in ranks]  # kiek kortų dar liko kiekviename stulpelyje
    memo = {}  # ta pati padėtis (stulpelių ilgiai + atversta korta) skaičiuojama tik kartą – kitaip gali užtrukti valandas
    budget = [ap.SOL_SEARCH_LIMIT if limit is None else limit]

    def dfs(top):
        key = (tuple(lens), top)
        if key in memo:
            return memo[key]
        if budget[0] <= 0:  # labai sudėtinga lenta – toliau nebeieškoma, imama geriausia jau rasta grandinė
            return (0, 0, 0, 0, 0), []
        budget[0] -= 1
        best = ((0, 0, 0, 0, 0), [])  # (paimtos dovanos, atidengtos dovanos, ilgis, kortos iš dovanų stulpelių, stulpelių ilgis)
        for c, n in enumerate(lens):
            card = ranks[c][n - 1] if n else None
            if card and (top is None or abs(card - top) in (1, 12)):
                g = gifts[c][n - 1]
                exposed = n > 1 and gifts[c][n - 2]  # atidengta dovanos korta (dar reikės ją paimti)
                lens[c] -= 1
                (rg, rx, rn, rgc, rd), seq = dfs(card)
                lens[c] += 1
                score = (rg + g, rx + exposed, rn + 1, rgc + gift_col[c], rd + n)
                if score > best[0]:
                    best = (score, [c] + seq)
        memo[key] = best
        return best

    return dfs(top)[1]


SOL_PACKS_JS = """() => [...document.querySelectorAll('.solitaire-event-popup .single-option')]
    .filter(li => li.getClientRects().length > 0).map((li, i) => {
        const amt = li.querySelector('.value-amount');
        const pr = li.querySelector('.option-button .price-wrapper') || li.querySelector('.option-price');
        const em = pr && pr.querySelector('.icon-currency-emeralds');
        const bad = li.querySelector('[class*="diamond"], [class*="credit"]');
        const btn = li.querySelector('button');
        if (btn) btn.setAttribute('data-ap-pack', String(i));
        return {i, cards: parseInt(amt ? amt.textContent : '') || 0, price: em ? parseInt(em.textContent) || 0 : 0,
                ok: !!em && !bad && !!btn, text: (li.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 60)};
    })"""
SOL_NEWGAME_CONFIRM_JS = """() => {
    // Patvirtinimas „Ar tikrai nori pradėti naują žaidimą, nebaigusi šio?“ – spaudžiamas „Ok“, jei nėra jokios kainos.
    // Puslapyje būna keli #popupMessage (vienas paslėptas), todėl ieškoma tarp matomų.
    const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
    const msgs = [...document.querySelectorAll('[id="popupMessage"], .popup-content')].filter(vis)
        .filter(m => /naują\\s+žaidimą/i.test((m.textContent || '').replace(/\\u00a0/g, ' ')));
    for (const m of msgs) {
        const wrap = m.closest('.popup-wrapper') || m.parentElement.parentElement;
        if (wrap.querySelector('[class*="diamond"], [class*="credit"], [class*="price"]')) continue;
        const ok = [...wrap.querySelectorAll('button')].filter(vis).find(b => /^ok$/i.test((b.textContent || '').trim()));
        if (ok) {
            document.querySelectorAll('[data-ap-confirm]').forEach(e => e.removeAttribute('data-ap-confirm'));
            ok.setAttribute('data-ap-confirm', '1');
            return true;
        }
    }
    return false;
}"""
SOL_PACKS_DEFAULT = [{"cards": 5, "price": 15}, {"cards": 10, "price": 25}]  # pagal žaidimą (įvertinimui pranešime)


def sol_estimate(cols, top, k, rollouts=ap.SOL_ROLLOUTS):
    """
    Simuliacija: kiek vidutiniškai dovanų dar būtų pasiekta, ištraukus k atsitiktinių kortų ir žaidžiant kaip robotas.
    Grąžina (vidutiniškai dovanų, tikimybė pasiekti bent vieną).
    """
    start = sol_unreached(cols)
    total = hit = 0
    for _ in range(rollouts):
        cs = [[dict(c) for c in col] for col in cols]
        t = top
        for _ in range(k):
            t = random.randint(1, 13)
            for c in sol_best_seq(cs, t):
                t = cs[c].pop()["rank"]
        got = start - sol_unreached(cs)
        total += got
        hit += got > 0
    return total / rollouts, hit / rollouts


def sol_spent_today():
    st = ap.state.get("sol_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def sol_spend(amount):
    ap.state["sol_spent"] = {"day": ap.game_day(), "em": sol_spent_today() + amount}
    ap.save_state()
    ap.count("sol_emeralds", amount, quiet=True)


def sol_daily_limit():
    v = ap.state.get("sol_daily_emeralds", ap.SOL_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else ap.SOL_DAILY_EMERALDS


def sol_can_spend(amount):
    if not ap.reserve_allows(amount, "Soliteris"):
        return False
    if sol_spent_today() + amount > sol_daily_limit():
        if ap.state.get("sol_cap_day") != ap.game_day():
            ap.state["sol_cap_day"] = ap.game_day()
            ap.log.info("Soliteris: šiandien jau išleista %d smaragdų – pasiektas paros saugiklis (%d).",
                     sol_spent_today(), sol_daily_limit())
        return False
    return True


def sol_board_key(cols):
    return "|".join(",".join(str(c["rank"]) for c in col) for col in cols)


def sol_paid_draw_needed(st):
    """
    Profilis „smaragdai“: ar dabar verta pirkti traukimą. Skaičiuojama, kiek kortų spėtų ištraukti nemokamai iki
    kito nemokamo žaidimo; jei kaladėje kortų daugiau – likusios perkamos (po vieną, kai nemokamo traukimo nėra).
    """
    deck = st["deck"] or {}
    ng_wait = ap.parse_timer(st["timer"])
    if not ng_wait:
        return True  # nemokamas žaidimas jau laukia – nemokamų traukimų laukti nebėra kada
    free_wait = ap.parse_timer(deck.get("timer")) or ap.SOL_FREE_DRAW_MIN * 60
    free_possible = 0 if ng_wait < free_wait else 1 + int((ng_wait - free_wait) // (ap.SOL_FREE_DRAW_MIN * 60))
    return deck.get("left", 0) > free_possible


def sol_open_packs(page, quiet=False):
    """
    Atidaro papildomų kortų pasirinkimą ir grąžina variantus. Bandoma keliais būdais (užvesti pelę ant kaladės,
    ant „Pirkti papildomų kortų“, tikras paspaudimas, JS paspaudimas). Nepavykus – puslapis išsaugomas.
    """
    ways = [("užvesta ant kaladės", lambda: page.hover(".solitaire-draw-card-regular", timeout=3000)),
            ("užvesta ant „Pirkti“", lambda: page.hover(".buy-extra-pack", timeout=3000)),
            ("paspausta „Pirkti“", lambda: page.click(".buy-extra-pack", timeout=3000)),
            ("paspausta kaladė", lambda: page.click(".solitaire-draw-card-regular-deck", timeout=3000)),
            ("JS paspaudimas", lambda: ap.click(page, ".buy-extra-pack")),
            ("paspausta tuščia kaladė", lambda: page.click(".solitaire-draw-card-regular", timeout=3000))]
    for name, act in ways:
        try:
            act()
        except Exception:
            continue
        for _ in range(8):
            ap.nap(0.4)
            packs = page.evaluate(SOL_PACKS_JS)
            if packs:
                ap.log.info("Soliteris: papildomų kortų pasirinkimas atidarytas (%s).", name)
                return packs
    if quiet:
        return []
    path = ap.save_debug_html(page, "soliteris-paketai")
    ap.log.info("Soliteris: papildomų kortų pasirinkimo atidaryti nepavyko%s.", f" – išsaugota {path.name}" if path else "")
    return []


def sol_buy_pack(page, st, pk, why):
    """Paspaudžia paketo „Pirkti“ ir patikrina, kad kortų kaladėje padaugėjo."""
    before = (st["deck"] or {}).get("left", 0)
    ap.log.info("Soliteris: perku %d %s už %d smaragd. (%s).", pk["cards"],
                ap.lt_plural(pk["cards"], "kortą", "kortas", "kortų"), pk["price"], why)
    ap.click(page, f'[data-ap-pack="{pk["i"]}"]')
    ap.nap(2)
    for _ in range(2):
        left = (page.evaluate(SOL_STATE_JS)["deck"] or {}).get("left", 0)
        if left > before:
            sol_spend(pk["price"])
            ap.count("sol_packs")
            return pk["price"], "nupirkta"
        if page.evaluate(ap.CARD_CONFIRM_JS):  # patvirtinimas be smaragdų / deimantų ženklo
            ap.click(page, "[data-ap-confirm]")
            ap.nap(2)
    ap.state.pop("sol_commit", None)
    ap.save_state()
    ap.log.warning("Soliteris: papildomų kortų nupirkti nepavyko (kortų nepadaugėjo) – stabdoma.")
    return 0, "nepavyko"


def sol_out_of_cards(page, st, prof, probe=False):
    """
    Kaladė tuščia, ėjimų nėra, dovanos nepasiektos. Profilis „pirkti“ – įvertina papildomų kortų paketus ir perka
    geriausią, jei viena dovana vidutiniškai kainuoja ne daugiau nei gift_value; kitaip – praneša žaidėjai.
    Grąžina (išleista smaragdų, sprendimas): "nupirkta", "neverta", "nepavyko", "pranesta".
    """
    cols, top = st["cols"], (st["drawn"] or {}).get("rank")
    key = sol_board_key(cols)
    packs = SOL_PACKS_DEFAULT
    real = []
    if prof["packs"] == "pirkti" or probe:
        offered = sol_open_packs(page, quiet=probe)
        real = [x for x in offered if x["ok"] and x["cards"] > 0 and x["price"] > 0]
        for x in offered:
            if x not in real:
                ap.log.info("Soliteris: pasirinkime yra ir „%s“ – nepirksiu (ne už smaragdus arba be mygtuko).", x["text"])
        if probe and not real:
            page.keyboard.press("Escape")
            return 0, "nera"
        if real:
            ap.log.info("Soliteris: siūloma papildomų kortų: %s.",
                     ", ".join(f"{x['cards']} už {x['price']} smaragd." for x in real))
        packs = real or SOL_PACKS_DEFAULT
    # anksčiau nuspręsta pirkti abu paketus – antrasis perkamas nebesvarstant
    commit = ap.state.get("sol_commit")
    if commit and (commit.get("zone") != st.get("zoneName") or time.time() - commit.get("ts", 0) > 6 * 3600):
        commit = None
        ap.state.pop("sol_commit", None)
        ap.save_state()
    if commit and prof["packs"] == "pirkti":
        second = next((x for x in real if x["cards"] == commit["cards"]), None)
        ap.state.pop("sol_commit", None)
        ap.save_state()
        if second and sol_can_spend(second["price"]):
            return sol_buy_pack(page, st, second, f"antras paketas – iš anksto nuspręsta pirkti abu ({commit['why']})")
    if len(packs) >= 2:  # abu paketai kartu: pirmiau didesnis, paskui (nebesvarstant) – mažesnis
        big, small = sorted(packs, key=lambda x: -x["cards"])[:2]
        packs = packs + [{"cards": big["cards"] + small["cards"], "price": big["price"] + small["price"],
                          "combo": (big, small), "i": big.get("i")}]
    rated = []
    for pk in packs:
        exp, chance = sol_estimate(cols, top, pk["cards"])
        rated.append(dict(pk, exp=exp, chance=chance, per_gift=(pk["price"] / exp) if exp else None))
    summary = "; ".join(f"{'abu: ' if x.get('combo') else ''}{x['cards']} k. už {x['price']} – bent viena dovana ~{x['chance']:.0%}"
                        + (f", ~{x['per_gift']:.0f} smaragd. už dovaną" if x["per_gift"] and x["chance"] >= 0.01 else "")
                        for x in rated)
    if prof["packs"] == "pirkti":
        good = [x for x in rated if x["per_gift"] and x["per_gift"] <= prof["gift_value"] and sol_can_spend(x["price"])]
        if not good:
            ap.log.info("Soliteris: papildomų kortų pirkti neverta (riba %d smaragd. už dovaną): %s.",
                     prof["gift_value"], summary)
            page.keyboard.press("Escape")
            return 0, "neverta"
        if not real:
            ap.log.info("Soliteris: pirkti būtų verta (%s), bet pasirinkimo atidaryti nepavyko.", summary)
            return 0, "nepavyko"
        if good:
            pk = min(good, key=lambda x: x["per_gift"])
            if pk.get("combo"):
                big, small = pk["combo"]
                ap.state["sol_commit"] = {"cards": small["cards"], "zone": st.get("zoneName"), "ts": time.time(),
                                       "why": f"{pk['cards']} k. už {pk['price']}, ~{pk['per_gift']:.0f} smaragd. už dovaną"}
                ap.save_state()
                return sol_buy_pack(page, st, big, f"pirmas iš dviejų – paskui dar {small['cards']} už {small['price']}; {summary}")
            return sol_buy_pack(page, st, pk, summary)
    if ap.state.get("sol_alerted") != key:
        ap.state["sol_alerted"] = key
        ap.save_state()
        msg = (f"Soliteris: kaladė baigėsi, dovanų nesurinkta {sol_unreached(cols)} – spręsk pati. "
               f"Papildomos kortos: {summary}.")
        ap.log.warning(msg)
        ap.notify("🃏 " + msg, ping=True)
    return 0, "pranesta"


def solitaire_task(page, path):
    """
    Soliteris. Ima kortas nuo stalo (perrenka visas ėjimų sekas: dovanos, tada ilgiausia grandinė), tada traukia iš
    kaladės pagal profilį (komanda „soliteris“). Kaladei baigusis, kol dovanos nesurinktos, praneša arba perka
    papildomų kortų (jei verta). Naują žaidimą pradeda tik nemokamai ir tik kai visos dovanos pasiektos.
    Deimantų niekada neleidžia: džokerio ir mokamo „Naujas žaidimas“ nespaudžia; moka tik smaragdais.
    """
    prof = ap.sol_profile()
    ap.open_page(page, path, quiet=True)
    if not ap.wait_for(page, ".solitaire-table-cards-wrapper, .solitaire-new-game-wrapper", timeout=15):
        ap.log.info("Soliterio lenta nepasirodė – bandysiu po valandos.")
        return 3600
    taken = gifts = draws = spent = 0
    new_game_tried = False
    probed = False  # papildomų kortų pasirinkimas jau bandytas atidaryti be „Pirkti“ mygtuko
    stuck_ok = False  # kaladė tuščia, o papildomų kortų pirkti neverta / nepavyksta – galima naujas žaidimas
    st0 = page.evaluate(SOL_STATE_JS)
    d0 = (st0["drawn"] or {}).get("rank")
    head = f"atversta {sol_rank(d0)}" if d0 else "pradžia"
    chain = []

    def flush(extra=""):
        nonlocal chain, head
        if chain or extra or head.startswith(("ištraukta", "nupirkta", "naujas")):
            cur = page.evaluate(SOL_STATE_JS)
            ap.log.info("Soliteris: %s → %s | ant stalo %d (dovanų liko %d), kaladėje %d%s", head or "toliau",
                     ", ".join(chain) or "ėjimų nėra", sum(len(c) for c in cur["cols"]), sol_unreached(cur["cols"]),
                     (cur["deck"] or {}).get("left", 0), extra)
        chain = []
        head = ""

    for _ in range(ap.SOL_MAX_STEPS):
        st = page.evaluate(SOL_STATE_JS)
        cols, drawn, deck = st["cols"], st["drawn"] or {}, st["deck"] or {}
        on_table = sum(len(c) for c in cols)
        gifts_left = sol_unreached(cols)
        top = None if drawn.get("joker") else drawn.get("rank")
        can_play = on_table and not drawn.get("empty") and (top or drawn.get("joker"))
        seq = sol_best_seq(cols, top) if can_play else []
        if seq:
            c = seq[0]
            card = cols[c][-1]
            page.evaluate(SOL_TARGET_JS, [c, len(cols[c]) - 1])
            ap.click(page, "[data-ap-target]")
            after = sol_wait_change(page, lambda a: ((a["drawn"] or {}).get("rank") == card["rank"]
                                    and sum(len(x) for x in a["cols"]) < on_table)
                                    or sol_zone_switched(st, a), path)
            if after is None:
                ap.log.warning("Soliteris: korta nepaimta (gal kitaip išdėstyta?) – stabdoma.")
                return 3600
            if sol_zone_switched(st, after):
                # paimta paskutinė zonos dovana – zona baigta, žaidimas iškart išdalijo naują lentą kitoje zonoje
                taken += 1
                ap.count("sol_cards", quiet=True)
                if card["gift"]:
                    gifts += 1
                    ap.count("sol_gifts")
                chain.append(sol_rank(card["rank"]) + (" (paimta dovana!)" if card["gift"] else ""))
                flush()
                ap.log.info("Soliteris: zona „%s“ baigta! Nauja zona „%s“ %s – nauja lenta.",
                         st["zoneName"] or "?", after["zoneName"], after["zone"])
                ap.notify(f"🃏 Soliteris: zona „{st['zoneName'] or '?'}“ baigta, pradėta „{after['zoneName']}“.")
                head = "naujas žaidimas (nauja zona)"
                # nauja lenta dalijama su animacija (jos metu kaladė nereaguoja) – perkraunama ir laukiama, kol nusistovės
                ap.nap(3)
                page.goto(ap.BASE_URL + path, wait_until="domcontentloaded")
                ap.wait_for(page, ".solitaire-table-cards-wrapper", timeout=15)
                ap.close_deal_popup(page)
                sol_wait_dealt(page)
                ap.random_delay()
                continue
            taken += 1
            ap.count("sol_cards", quiet=True)
            label = sol_rank(card["rank"])
            rest = after["cols"][c] if c < len(after["cols"]) else []
            if card["gift"]:  # paimta dovanos korta – dovana gauta
                gifts += 1
                label += " (paimta dovana!)"
                ap.count("sol_gifts")
            elif rest and rest[-1]["gift"]:
                label += " (atidengta dovana)"
            chain.append(label)
            ap.random_delay()
            continue
        if on_table and gifts_left and deck.get("left", 0) > 0:
            price = deck.get("price")
            paid_ok = (prof["draws"] == "smaragdai" and price and deck.get("emeralds")
                       and price <= ap.SOL_DRAW_MAX_PRICE and sol_paid_draw_needed(st) and sol_can_spend(price))
            if price == 0 or paid_ok:
                flush()
                ap.click(page, ".solitaire-draw-card-regular")
                after = sol_wait_change(page, lambda a: (a["deck"] or {}).get("left", 0) < deck["left"], path)
                if after is None:  # dar vienas bandymas – po perkrovimo lenta jau tikrai ramioje būsenoje
                    sol_wait_dealt(page)
                    ap.click(page, ".solitaire-draw-card-regular")
                    after = sol_wait_change(page, lambda a: (a["deck"] or {}).get("left", 0) < deck["left"], path)
                if after is None:
                    ap.log.warning("Soliteris: kortos iš kaladės ištraukti nepavyko – stabdoma.")
                    return 3600
                draws += 1
                ap.count("sol_draws", quiet=True)
                if price:
                    spent += price
                    sol_spend(price)
                head = f"ištraukta {sol_rank((after['drawn'] or {}).get('rank'))} ({f'už {price} smaragd.' if price else 'nemokamai'})"
                ap.random_delay()
                continue
            flush()
            if price and prof["draws"] == "smaragdai" and not sol_paid_draw_needed(st):
                rest = deck.get("left", 0)
                ap.log.info("Soliteris: %s spėsiu ištraukti nemokamai iki naujo žaidimo – nepirksiu.",
                            ap.lt_plural(rest, f"likusią {rest} kortą", f"likusias {rest} kortas", f"likusias {rest} kortų"))
            break  # laukiama nemokamo traukimo
        probe = (not deck.get("extra") and not deck.get("left") and on_table and gifts_left and not stuck_ok
                 and not probed)
        if on_table and gifts_left and (deck.get("extra") or probe) and not stuck_ok:
            flush()
            probed = probed or probe
            # mygtuko „Pirkti papildomų kortų“ nėra (pvz. vienas paketas jau nupirktas) – vis tiek bandoma atidaryti
            # pasirinkimą: žaidimas gali leisti nusipirkti ir kitą paketą
            bought, decision = sol_out_of_cards(page, st, prof, probe=probe)
            if decision == "nera":
                continue
            if bought:
                spent += bought
                head = f"nupirkta kortų už {bought} smaragd."
                continue
            if decision in ("neverta", "nepavyko"):
                stuck_ok = True  # toliau – naujas žaidimas, jei jis nemokamas
                continue
            break
        if on_table and gifts_left and not deck.get("left") and not deck.get("extra") and not stuck_ok:
            # „Nebėra kortų!“ ir papildomų kortų nupirkti nebegalima – šis žaidimas baigtas
            flush()
            ap.log.info("Soliteris: kortų nebėra, papildomų nupirkti nebegalima – žaidimas baigtas.")
            stuck_ok = True
            continue
        # Naujas žaidimas – tik nemokamas ir kai: visos dovanos pasiektos, stalas tuščias arba kaladė baigėsi,
        # o papildomų kortų pirkti neverta (ar nepavyksta).
        ng = st["newGame"] or {}
        if ((not on_table or not gifts_left or stuck_ok) and ng and not ng.get("paid")
                and (ng.get("freeText") or not ap.parse_timer(st["timer"]))):
            if new_game_tried:
                break  # tik vienas bandymas per kartą
            new_game_tried = True
            flush()
            why = "visos dovanos surinktos" if not gifts_left or not on_table else "kaladė baigėsi, pirkti neverta"
            ap.log.info("Soliteris: %s – pradedamas nemokamas naujas žaidimas („%s“).", why, ng.get("text"))
            old_key = sol_board_key(cols)
            ap.click(page, "[data-ap-newgame]")
            started = confirmed = False
            for _ in range(16):  # iki 8 s: patvirtinimas („Ar tikrai…?“ → Ok) ir naujos lentos laukimas
                ap.nap(0.5)
                if not confirmed and page.evaluate(SOL_NEWGAME_CONFIRM_JS):
                    confirmed = True
                    ap.click(page, "[data-ap-confirm]")
                    ap.nap(1)
                    if page.evaluate(SOL_NEWGAME_CONFIRM_JS):  # langas neužsidarė – tikras pelės paspaudimas
                        try:
                            page.click("[data-ap-confirm]", timeout=2000)
                        except PlaywrightError:
                            pass
                    ap.log.info("Soliteris: patvirtinta „Ar tikrai nori pradėti naują žaidimą?“ – Ok.")
                if sol_board_key(page.evaluate(SOL_STATE_JS)["cols"]) != old_key:
                    started = True
                    break
            if started:
                # nauja lenta išdalijama su animacija – laukiama, kol kortų skaičius nusistovės (iki 10 s)
                old_left, old_n, same = deck.get("left", 0), on_table, 0
                prev = None
                for _ in range(24):
                    ap.nap(0.5)
                    cur = page.evaluate(SOL_STATE_JS)
                    now = (sum(len(c) for c in cur["cols"]), (cur["deck"] or {}).get("left", 0))
                    same = same + 1 if now == prev else 0
                    prev = now
                    if now[0] > 0 and (now[1] != old_left or now[0] > old_n) and same >= 3:
                        break  # 1,5 s niekas nesikeičia – lenta išdalyta
            if not started:
                ap.log.warning("Soliteris: naujas žaidimas neprasidėjo%s – stabdoma.",
                            "" if confirmed else " (patvirtinimo lango nerasta)")
                break
            ap.state.pop("sol_commit", None)
            ap.count("sol_games")
            stuck_ok = False
            head = "naujas žaidimas"
            continue
        break
    flush()
    st = page.evaluate(SOL_STATE_JS)
    deck = st["deck"] or {}
    left_cards = sum(len(c) for c in st["cols"])
    left_gifts = sol_unreached(st["cols"])
    ap.log.info("Soliteris: paimta %d %s, ištraukta %d%s, dovanų %d | ant stalo liko %d (nesurinktų dovanų %d), kaladėje %d%s",
             taken, ap.lt_plural(taken, "korta", "kortos", "kortų"), draws, f" (išleista {spent} smaragd.)" if spent else "", gifts, left_cards, left_gifts,
             deck.get("left", 0), f" | zona „{st['zoneName']}“ {st['zone']}" if st["zone"] else "")
    if st["zone"] and ap.state.get("sol_zone") != st["zoneName"]:
        ap.state["sol_zone"] = st["zoneName"]
        ap.save_state()
    sol_watchdog(st)
    if left_cards and left_gifts:
        if deck.get("left"):
            wait = ap.parse_timer(deck.get("timer"))
            if wait:
                ap.log.info("Soliteris: nemokamas traukimas po %s", ap.fmt_duration(wait))
                return wait + 20
            return ap.SOL_FREE_DRAW_MIN * 60
        wait = ap.parse_timer(st["timer"])
        if wait:
            ap.log.info("Soliteris: kaladė tuščia, dovanų nesurinkta %d – nemokamas naujas žaidimas po %s",
                     left_gifts, ap.fmt_duration(wait))
            return min(wait + ap.COOLDOWN_BUFFER_SEC, 3600)
        ap.log.info("Soliteris: kaladė tuščia, dovanų nesurinkta %d – tikrinsiu po valandos.", left_gifts)
        return 3600  # gal žaidėja nupirks kortų pati
    wait = ap.parse_timer(st["timer"])
    if wait:
        ap.log.info("Soliteris: visos dovanos surinktos, nemokamas naujas žaidimas po %s", ap.fmt_duration(wait))
        return wait + ap.COOLDOWN_BUFFER_SEC
    return 3600
