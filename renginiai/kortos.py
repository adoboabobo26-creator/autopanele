"""
Kortų renginys („Laimingos kortos“, pvz. „Patobulink savo išvaizdą“, 2026-12): /luckycards.php kaladė su laikrodžiu,
kurios korta kainuoja smaragdus (6). Tokių kortų duodama tik kelios, toliau kaina – deimantai (12-22: po 3 kortų;
kada vėl smaragdai – dar nežinoma, spėjama po paros pradžios). Kas po korta – nematyti, todėl tai grynai sėkmė.
Atvertus vieną kortą, „Iš naujo“ nemokamai padalija naujas. Išjungta, kol žaidėjas pats
neįjungia. Mokama tik smaragdais: ne daugiau paros ribos („kortos smaragdai <N>“), ne daugiau CARDS_EVENT_MAX_PRICE už kortą ir ne žemiau bendro rezervo. Ko puslapyje
neatpažįsta – nespaudžia, o puslapį išsaugo.
"""
import random
import time

import autopanele as ap   # bendros roboto funkcijos ir būsena


CARDS_EVENT_DAILY_EMERALDS = 60   # smaragdų per parą (0 – nežaisti)
CARDS_EVENT_MAX_PRICE = 10         # brangesnė korta neatverčiama
CARD_SEL = "#deckContainer li.luckyCard-big"

# Renginio kaladė – tarp įprastų (#cardsDeck1–20), bet be jų numerio. Pažymima ir grąžinama, kiek tokių rasta.
EVENT_DECK_JS = """() => {
    const numbered = e => /^cardsDeck([1-9]|1\\d|20)$/.test(e.id);
    const seen = e => e.getClientRects().length > 0;
    let first = document.querySelector('#cardsDeck1');
    if (!first) return 0;
    const others = '#cardsDeck2, #cardsDeck3, #cardsDeck4';
    while (first.parentElement && !first.parentElement.querySelector(others)) first = first.parentElement;
    if (!first.parentElement) return 0;
    const decks = [...first.parentElement.children].filter(e => seen(e) && e.tagName === first.tagName
        && !numbered(e) && ![...e.querySelectorAll('[id]')].some(numbered)
        && !e.classList.contains('locked') && !e.querySelector('.locked'));
    if (decks.length) (decks[0].querySelector('[id^="cardsDeck"]') || decks[0]).setAttribute('data-ap-event-deck', '1');
    return decks.length;
}"""

# Kaina – tik iš matomų ženkliukų (paslėpti prizų šablonai turi ir deimantų klasių). Neaišku – null.
EVENT_CARD_JS = """li => {
    const seen = [...li.querySelectorAll('*')].filter(e => e.getClientRects().length > 0);
    const cls = e => (e.getAttribute('class') || '').toLowerCase();
    const num = e => { const m = e.textContent.trim().match(/^\\D*(\\d+)\\D*$/); return m ? +m[1] : null; };
    const bad = seen.some(e => /diamond|credit|dollar/.test(cls(e)));
    const found = new Set();
    seen.filter(e => /emerald/.test(cls(e))).forEach(e => {
        const n = num(e) !== null || e.parentElement === li ? num(e) : num(e.parentElement);
        found.add(n);
    });
    let price = found.size === 1 ? [...found][0] : null;
    if (!found.size && !bad && /nemokam/i.test(li.textContent)) price = 0;
    return {price: bad ? null : price, diamonds: seen.some(e => /diamond|credit/.test(cls(e))), tags: seen.map(cls).filter(c => /price|currency|icon/.test(c)).slice(0, 6)};
}"""

REFRESH_JS = """() => {
    const b = document.querySelector('#deck-refresh-button');
    return !!b && b.getClientRects().length > 0 && !/btn-disabled/.test(b.className) && !b.disabled
        && !b.querySelector('[class*="price"], [class*="diamond"], [class*="credit"], [class*="emerald"]')
        && !/\\d/.test(b.textContent);
}"""


def cards_event_spent_today():
    st = ap.state.get("cards_event_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def cards_event_add_spent(n):
    ap.state["cards_event_spent"] = {"day": ap.game_day(), "em": cards_event_spent_today() + int(n)}
    ap.save_state()
    ap.count("cards_event_emeralds", n, quiet=True)


def cards_event_daily_limit():
    v = ap.state.get("cards_event_daily_emeralds", CARDS_EVENT_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else CARDS_EVENT_DAILY_EMERALDS


def _tomorrow():
    return max(60, ap.next_reset_ts() - time.time())


def _unopened(page):
    return [c for c in ap.visible_elements(page, CARD_SEL)
            if not {"opened", "lost"} & set((c.get_attribute("class") or "").split())]


def _open_deck(page):
    """Atidaro renginio kaladę. True – atidaryta, False – renginio nėra, None – puslapis neatpažintas."""
    ap.open_page(page, "/luckycards.php")
    if not ap.wait_for(page, "#cardsDeck1, #deckContainer", timeout=15):
        return None
    decks = page.evaluate(EVENT_DECK_JS)
    if not decks:
        return False
    if decks > 1:
        ap.log.info("Kortų renginys: kaladžių be numerio – %d, imama pirma.", decks)
    ap.press(page.query_selector("[data-ap-event-deck]"))
    ap.random_delay()
    for _ in range(20):
        if ap.visible_elements(page, CARD_SEL):
            break
        ap.nap(0.5)
    else:
        return None
    # saugiklis: jei atsidarė įprasta kaladė (1–20) – smaragdai jai neleidžiami
    regular = page.evaluate("""() => /(^|\\s)deck-lucky-cards-([1-9]|1\\d|20)(\\s|$)/
        .test((document.querySelector('#deckContainer') || {}).className || '')""")
    return None if regular else True


def _new_cards(page):
    """Jei yra atverstų kortų – nemokamai padalijamos naujos. False, jei nepavyko."""
    if not page.query_selector(CARD_SEL + ".opened"):
        return True
    if not page.evaluate(REFRESH_JS):
        return False
    ap.press(page.query_selector("#deck-refresh-button"))
    for _ in range(16):
        ap.nap(0.5)
        if not page.query_selector(CARD_SEL + ".opened") and _unopened(page):
            return True
    return False


def _record_win(won, price):
    source = f"Kortų renginys (korta {price} smaragd.)"
    if won["kind"] in ap.SEASON_KINDS:
        ap.count_earnings(source, {ap.SEASON_KINDS[won["kind"]]: won["amount"]}, src="cards_event")
        return ""
    name = won.get("name") or won["text"] or won["kind"] or "prizas"
    if won["kind"] == "bp-energy":
        ap.count("cards_bp_energy", won["amount"] or 1, quiet=True)
        ap.log.info("%s: BP energija.", source)
        return ""
    ap.count("cards_event_items", note=name)
    return name


def cards_event_task(page):
    """Kortų renginys už smaragdus. Grąžina, po kiek sekundžių tikrinti vėl."""
    limit = cards_event_daily_limit()
    if not limit:
        ap.log.info("Kortų renginys: paros riba 0 – nežaidžiama.")
        return _tomorrow()
    if cards_event_spent_today() >= limit:
        return _tomorrow()
    ready = _open_deck(page)
    if ready is False:
        ap.log.info("Kortų renginys dabar nevyksta – tikrinsiu po 6 val.")
        return 6 * 3600
    if ready is None:
        ap.log.info("Kortų renginys: kaladė neatsidarė arba neatpažinta – nieko nespaudžiama.")
        ap.want_html()
        return 6 * 3600
    credits0 = ap.fm_credits(page)
    opened, found, wait = 0, [], 3 * 3600
    for _ in range(ap.CARDS_MAX_PER_VISIT):
        prizes = page.evaluate(ap.CARD_DECK_PRIZES_JS)
        if prizes and all(p["total"] and p["owned"] >= p["total"] for p in prizes):
            ap.log.info("Kortų renginys: visi prizai surinkti.")
            wait = 12 * 3600
            break
        if not _new_cards(page):
            ap.log.info("Kortų renginys: naujų kortų nemokamai gauti nepavyko – stabdoma.")
            ap.want_html()
            break
        cards = _unopened(page)
        infos = [c.evaluate(EVENT_CARD_JS) for c in cards]
        known = [i for i, info in enumerate(infos) if info["price"] is not None]
        if not known and infos and all(info["diamonds"] for info in infos):
            wait = min(6 * 3600, _tomorrow())
            ap.log.info("Kortų renginys: kortos už smaragdus kol kas baigėsi, kitos – už deimantus (neatverčiama). "
                        "Tikrinsiu %s.", ap.when(time.time() + wait))
            break
        if not known:
            ap.log.info("Kortų renginys: kaina ne smaragdais arba neatpažinta (%s) – neatverčiama.",
                        infos[0]["tags"] if infos else "kortų nerasta")
            ap.want_html()
            wait = 6 * 3600
            break
        price = min(infos[i]["price"] for i in known)
        if price > CARDS_EVENT_MAX_PRICE:
            ap.log.info("Kortų renginys: korta jau kainuoja %d smaragd. (daugiausia %d) – šiandien užtenka.",
                        price, CARDS_EVENT_MAX_PRICE)
            wait = _tomorrow()
            break
        if price and cards_event_spent_today() + price > limit:
            ap.log.info("Kortų renginys: šiandien išleista %d/%d smaragd.", cards_event_spent_today(), limit)
            wait = _tomorrow()
            break
        if price and not ap.reserve_allows(price, "Kortų renginys", page):
            break
        have = ap.header_emeralds(page)
        ap.press(cards[random.choice([i for i in known if infos[i]["price"] == price])])
        if price:
            cards_event_add_spent(price)   # iš karto – kad riba galiotų ir nutrūkus
        won = None
        for _ in range(16):
            ap.nap(0.5)
            won = page.evaluate(ap.CARD_WON_JS)
            if won:
                break
        ap.nap(1.5)   # likutis viršuje atsinaujina
        credits = ap.fm_credits(page)
        if credits0 is not None and credits is not None and credits < credits0:
            ap.log.warning("Kortų renginys: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
            ap.notify_problem(ap.MSG_TASK_FAILING, task="kortų renginys (deimantai)", n=1)
            wait = 12 * 3600
            break
        if not won:
            ap.log.warning("Kortų renginys: korta neatsivertė – stabdoma.")
            ap.want_html()
            wait = 6 * 3600
            break
        opened += 1
        ap.count("cards_event_opened", quiet=True)
        name = _record_win(won, price)
        if name:
            found.append(name)
        left = ap.header_emeralds(page)
        gained = won["amount"] if won["kind"] == "emeralds" else 0
        paid = have + gained - left if have and left else 0
        if paid > price:
            cards_event_add_spent(paid - price)
            ap.log.warning("Kortų renginys: korta kainavo %d smaragd., nors rodė %d – stabdoma.", paid, price)
            ap.want_html()
            wait = 12 * 3600
            break
        ap.nap(3)   # kitų kortų animacija
        ap.random_delay()
    if opened:
        ap.log.info("Kortų renginys: atversta %d, šiandien išleista %d/%d smaragd.%s", opened, cards_event_spent_today(),
                    limit, f" Laimėta: {', '.join(found)}." if found else "")
    return wait
