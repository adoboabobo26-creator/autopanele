"""
Dovanų renginys: keksiukai gaunami laimint dvikovas arenoje. Kai jų užtenka – perkama DIDŽIAUSIA dovana
(keksiukai + smaragdai), atidaroma nemokamai, kai baigiasi laukimas (arba iš karto – „dovanos dabar“).
Deimantais niekada nemokama: spaudžiamas tik mygtukas su keksiukų ir smaragdų kaina.
"""

import autopanele as ap   # bendros roboto funkcijos ir būsena


GIFTS_JS = """() => {
    const num = e => e ? (parseInt((e.textContent || '').replace(/\\D/g, '')) || 0) : null;
    const price = tag => tag ? num(tag.querySelector('.discount-price') || tag.querySelector('.price') || tag) : null;
    const vis = e => !!e && e.getClientRects().length > 0;
    const t = document.querySelector('.gifts-free-open b');
    return {
        cupcakes: num(document.querySelector('.gifts-header-currency-icon .header-currency-tries')),
        freeIn: t ? t.textContent.trim() : '',
        gifts: [...document.querySelectorAll('.gift-item-wrapper')].map(w => {
            const size = ['small', 'medium', 'big'].find(c => w.classList.contains(c)) || '';
            const buy = [...w.querySelectorAll('.buy-gift-buttons-row button')].find(b =>
                b.querySelector('.price-tag-currency') && b.querySelector('.price-tag-emeralds') && !b.querySelector('.price-tag-credits'));
            const open = w.querySelector('.consume-gift-button-wrapper button');
            return {size, count: num(w.querySelector('.gifts-count')) || 0,
                    cup: buy ? price(buy.querySelector('.price-tag-currency')) : null,
                    em: buy ? price(buy.querySelector('.price-tag-emeralds')) : null,
                    open: vis(open), openEm: open && open.querySelector('.price-tag-emeralds') ? price(open.querySelector('.price-tag-emeralds')) : 0,
                    openCredits: !!(open && open.querySelector('[class*=credits], [class*=diamond]'))};
        })};
}"""
GIFT_SIZES = {"small": "mažą", "medium": "vidutinę", "big": "didžiausią"}
GIFT_REWARDS_SEL = ".gifts-rewards-won-screen .thumbnail-container-js"


def gifts_spent_today():
    st = ap.state.get("gifts_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def gifts_add_spent(n):
    st = ap.state.get("gifts_spent")
    if not isinstance(st, dict) or st.get("day") != ap.game_day():
        st = ap.state["gifts_spent"] = {"day": ap.game_day(), "em": 0}
    st["em"] += n
    ap.count("gifts_emeralds", n, quiet=True)
    ap.save_state()


def gifts_daily_limit():
    v = ap.state.get("gifts_daily_emeralds", ap.GIFTS_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else ap.GIFTS_DAILY_EMERALDS


def gifts_close_popups(page):
    """Uždaro pasiūlymų (pirkimų už pinigus) langus – tik kryželiu."""
    page.evaluate("""() => [...document.querySelectorAll('.btn-popup-close, .btn-close-popup')]
        .filter(b => b.getClientRects().length).forEach(b => b.click())""")
    ap.nap(1)


def gifts_open(page, g, left_sec):
    """Atidaro vieną tos rūšies dovaną (nemokamai arba, jei leista, už smaragdus). Grąžina True, jei atidaryta."""
    if g["openCredits"]:
        return False
    cost = g["openEm"] or 0
    if cost:
        late = left_sec is not None and left_sec < 2 * 3600  # renginys tuoj baigsis – geriau atidaryti nei prarasti
        if not (ap.state.get("gifts_open_now") or late):
            return False
        if gifts_spent_today() + cost > gifts_daily_limit() or ap.header_emeralds(page) - cost < ap.GIFTS_KEEP_EMERALDS:
            return False
        if not ap.reserve_allows(cost, "Dovanos", page):
            return False
    btn = page.query_selector(f".gift-item-wrapper.{g['size']} .consume-gift-button-wrapper button")
    if not btn or not btn.is_visible():
        return False
    ap.press(btn)
    if not ap.wait_for(page, GIFT_REWARDS_SEL, timeout=12):
        ap.log.warning("Dovana neatsidarė – stabdoma.")
        ap.want_html()
        return False
    if cost:
        gifts_add_spent(cost)
    gifts_record_opened(page, g["size"])
    return True


def gifts_record_opened(page, size):
    """Atidarytos dovanos prizai (rodomas laimėjimų langas) – įskaitomi ir langas uždaromas."""
    ap.nap(1.5)
    earned = {}
    for r in page.evaluate(ap.SEASON_REWARDS_JS, GIFT_REWARDS_SEL):
        if r.get("kind") and r.get("amount"):
            key = ap.SEASON_KINDS.get(r["kind"], "earn_" + r["kind"].replace("-", "_"))
            earned[key] = earned.get(key, 0) + r["amount"]
    items = page.evaluate("""sel => [...document.querySelectorAll(sel)].filter(t => !t.querySelector(
        '.thumbnail-currency:not(.hidden)')).length""", GIFT_REWARDS_SEL)
    ap.count("gifts_opened", quiet=True)
    ap.count_earnings(f"Dovana ({size})" + (f", daiktų {items}" if items else ""), earned, src="gifts")
    ok = page.query_selector(".gifts-rewards-won-screen button")
    if ok and ok.is_visible():
        ap.press(ok)
    ap.nap(1.5)


def gifts_wait_bought(page, cup_before, timeout=10):
    """
    Po „Pirkti“: kas rodo, kad dovana nupirkta. Grąžina "popup" (klausiama, atidaryti dabar ar vėliau),
    "opened" (iškart rodomi prizai), "cupcakes" (keksiukų sumažėjo, bet lango neatpažinta) arba None (nenupirkta).
    Anksčiau laukta tik „popup“ – jis nepasirodydavo, nors keksiukai ir smaragdai būdavo nurašyti.
    """
    for _ in range(int(timeout * 2)):
        if ap.visible(page, ".gifts-purchase-popup-wrapper"):
            return "popup"
        if ap.visible(page, GIFT_REWARDS_SEL):
            return "opened"
        cup = (page.evaluate(GIFTS_JS) or {}).get("cupcakes")
        if cup is not None and cup < cup_before:
            ap.nap(1.5)  # gal dar atsiras langas
            return ("popup" if ap.visible(page, ".gifts-purchase-popup-wrapper")
                    else "opened" if ap.visible(page, GIFT_REWARDS_SEL) else "cupcakes")
        ap.nap(0.5)
    return None


def gifts_task(page, path, left_sec=None):
    limit = gifts_daily_limit()
    ap.open_page(page, path, quiet=True)
    if not ap.wait_for(page, ".gifts-list-wrapper", timeout=15):
        ap.log.info("Dovanų renginys neatsidarė – tikrinsiu po valandos.")
        return 3600
    ap.nap(2)
    gifts_close_popups(page)
    st = page.evaluate(GIFTS_JS)
    # 1) jau nupirktos dovanos – atidaryti (nemokamai, kai baigėsi laukimas)
    opened = 0
    for g in st["gifts"]:
        for _ in range(min(g["count"], 10)):
            if not g["open"] or not gifts_open(page, g, left_sec):
                break
            opened += 1
            st = page.evaluate(GIFTS_JS)
            g = next(x for x in st["gifts"] if x["size"] == g["size"])
    # 2) pirkti didžiausią, kai užtenka keksiukų (paskutinėmis valandomis – didžiausią įperkamą)
    bought = 0
    late = left_sec is not None and left_sec < ap.GIFTS_LAST_HOURS * 3600
    while limit and bought < 5:
        st = page.evaluate(GIFTS_JS)
        cup = st["cupcakes"] or 0
        order = [g for g in st["gifts"] if g["size"] == "big"] if not late else \
            sorted(st["gifts"], key=lambda g: -(g["cup"] or 0))
        g = next((g for g in order if g["cup"] and g["em"] is not None and cup >= g["cup"]), None)
        if not g:
            break
        if gifts_spent_today() + g["em"] > limit:
            ap.log.info("Dovanos: šiandien jau išleista %d smaragdų (riba %d).", gifts_spent_today(), limit)
            break
        if ap.header_emeralds(page) - g["em"] < ap.GIFTS_KEEP_EMERALDS:
            ap.log.info("Dovanos: smaragdų per mažai (paliekama bent %d).", ap.GIFTS_KEEP_EMERALDS)
            break
        if not ap.reserve_allows(g["em"], "Dovanos", page):
            break
        btn = page.query_selector(f".gift-item-wrapper.{g['size']} .buy-gift-buttons-row button:has(.price-tag-currency)")
        if not btn or btn.query_selector(".price-tag-credits") or not btn.query_selector(".price-tag-emeralds"):
            ap.log.warning("Dovanų pirkimo mygtukas atrodo kitaip nei tikėtasi – nespaudžiama.")
            break
        ap.press(btn)
        how = gifts_wait_bought(page, cup)
        if not how:
            ap.log.warning("Dovanos pirkimas nepatvirtintas (keksiukų nesumažėjo, lango nėra) – stabdoma.")
            ap.want_html()
            break
        ap.nap(1)
        gifts_add_spent(g["em"])
        ap.count("gifts_bought", quiet=True)
        bought += 1
        ap.log.info("Dovanos: nupirkta %s dovana (%d keksiukų + %d smaragdų).", GIFT_SIZES.get(g["size"], g["size"]), g["cup"], g["em"])
        if how == "popup":
            later = page.query_selector(".gifts-purchase-popup-wrapper .buttons-row button:not(.btn-price-tag)")
            if later and later.is_visible():
                ap.press(later)  # atidaroma vėliau – žr. 1) (iš karto tik su „dovanos dabar“)
        elif how == "opened":
            gifts_record_opened(page, g["size"])
            opened += 1
        else:
            ap.log.info("Dovanos: pirkimas įvyko, bet žaidimas parodė nepažįstamą langą – puslapis išsaugotas aplanke „klaidos“.")
            ap.want_html()
            gifts_close_popups(page)
        ap.nap(1.5)
        if ap.state.get("gifts_open_now") or late:
            st = page.evaluate(GIFTS_JS)
            g2 = next((x for x in st["gifts"] if x["size"] == g["size"]), None)
            if g2 and g2["open"] and gifts_open(page, g2, left_sec):
                opened += 1
    st = page.evaluate(GIFTS_JS)
    big = next((g for g in st["gifts"] if g["size"] == "big"), {})
    waiting = sum(g["count"] for g in st["gifts"])
    ap.log.info("Dovanos: keksiukų %s%s, laukia atidarymo %d%s.", st["cupcakes"],
             f" / {big.get('cup')} didžiausiai" if big.get("cup") else "", waiting,
             f" (nemokamai po {st['freeIn']})" if waiting and st["freeIn"] else "")
    free_in = ap.parse_duration(st["freeIn"]) if waiting and st["freeIn"] else None
    wait = 60 * 60  # keksiukai kaupiasi per dvikovas
    if free_in:
        wait = min(wait, free_in + 60) if free_in < 3600 else wait
    return wait
