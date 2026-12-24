"""
Mados žurnalas (fashion_magazine): 11x11 lentelėje paslėptos žvaigždžių figūros (kaip „laivų mūšis“).
Figūrų formos – iš žaidimo kodo; kiekviena užbaigta figūra = drabužis, visos zonos figūros = papildomas prizas.
Ėjimas kainuoja smaragdus (3), ėjimai atsistato laikui bėgant. KAI ĖJIMŲ NĖRA, ŽAIDIMAS LANGELĮ ATIDARO UŽ
DEIMANTUS BE PERSPĖJIMO – todėl prieš kiekvieną paspaudimą tikrinami ėjimai ir kainos ženkliukas, o deimantams
sumažėjus užduotis sustabdoma. Nemokami priedai (5 langelių linija, 3x3) tempiami ant tikėtiniausios vietos.
Zonos laikas (4 val.) pratęsiamas už smaragdus tol, kol zona užbaigta – po vieną zoną iki galo (už užbaigtą zoną –
priedas): pasibaigus laikui pusiau rastos figūros prarandamos, o kita zona būna atsitiktinė ir pradedama iš naujo.
Ėjimams visada paliekama smaragdų pratęsimui; kodėl nepratęsta – rašoma į žurnalą.
"""

import random
import time

from playwright.sync_api import Error as PlaywrightError

import autopanele as ap   # bendros roboto funkcijos ir būsena


FM_DAILY_EMERALDS = 250          # mados žurnalas: ne daugiau tiek smaragdų per parą („zurnalas <N>“; 0 – nežaisti)
FM_EXTEND_BEFORE_MIN = 25        # pratęsti zonos laiką, kai liko mažiau nei tiek minučių (jei dar yra figūrų)
FM_TRY_SEC = 20 * 60             # ėjimas atsistato maždaug kas tiek (tikslus laikas – iš žaidimo)
FM_SAMPLES = 500                 # kiek kartų sudėliojamos figūros, skaičiuojant tikimybes
FM_MAX_ACTIONS = 12              # saugiklis vienam apsilankymui
FM_FIGURES = {
    1: [[1]], 2: [[1, 1]], 3: [[1, 1, 1]], 4: [[1, 1, 1, 1]], 5: [[1, 1, 1, 1, 1]],
    6: [[1, 1, 1], [1, 0, 0]], 7: [[1, 1, 1, 1], [1, 0, 0, 0]], 8: [[1, 0], [1, 1]],
    9: [[1, 1, 1], [1, 1, 1], [1, 1, 1]], 10: [[1, 1], [1, 1]], 11: [[1, 1], [1, 1], [1, 1]],
}
FM_SQUARE_SEL = ".zone-grid .inside .square"


def fm_orientations(fid):
    shape = [(r, c) for r, row in enumerate(FM_FIGURES.get(fid, [[1]])) for c, v in enumerate(row) if v]
    out, cells = [], shape
    for _ in range(4):
        mr, mc = min(r for r, _ in cells), min(c for _, c in cells)
        norm = frozenset((r - mr, c - mc) for r, c in cells)
        if norm not in out:
            out.append(norm)
        cells = [(c, -r) for r, c in cells]
    return out


def fm_placements(fid, n, empty, completed):
    res = []
    for shape in fm_orientations(fid):
        h = max(r for r, _ in shape) + 1
        w = max(c for _, c in shape) + 1
        for r0 in range(n - h + 1):
            for c0 in range(n - w + 1):
                cells = frozenset((r0 + r, c0 + c) for r, c in shape)
                if not (cells & empty) and not (cells & completed):
                    res.append(cells)
    return res


def fm_density(n, empty, stars, completed, figures):
    """Kiek galimų figūrų išdėstymų dengia kiekvieną neatidarytą langelį (rastos žvaigždės – didelis svoris)."""
    known = empty | stars | completed
    dens = {}
    for fid in figures:
        for cells in fm_placements(fid, n, empty, completed):
            hit = len(cells & stars)
            weight = (1 + 50 * hit) if stars else 1
            for cell in cells - known:
                dens[cell] = dens.get(cell, 0) + weight
    return dens


def fm_mask(n, cells):
    return sum(1 << (r * n + c) for r, c in cells)


def fm_halo(n, cells):
    """Langeliai aplink figūrą (ir įstrižai): užbaigus figūrą žaidimas juos atidaro kaip tuščius – figūros niekada nesiliečia."""
    return {(r + a, c + b) for r, c in cells for a in (-1, 0, 1) for b in (-1, 0, 1)
            if 0 <= r + a < n and 0 <= c + b < n} - set(cells)


def fm_odds(n, empty, stars, completed, figures, rng=random, samples=FM_SAMPLES):
    """
    Tikroji tikimybė, kad langelyje yra žvaigždė: daug kartų sudėliojamos visos likusios figūros taip, kad atitiktų viską,
    kas jau atidaryta, ir nesiliestų. Kiekvienas išdėstymas sveriamas tiek, kiek pasirinkimų jį dedant buvo (kad nė vienas
    nebūtų skaičiuojamas per dažnai). Tuščias žodynas – tokio išdėstymo nėra (duomenys kitokie, nei manyta).
    """
    star, blocked = fm_mask(n, stars), fm_mask(n, empty | completed)
    order = sorted(figures, key=lambda f: -sum(map(sum, FM_FIGURES.get(f, [[1]]))))
    places = {}
    for f in set(order):
        both = [(fm_mask(n, p), fm_mask(n, fm_halo(n, p))) for p in fm_placements(f, n, empty, completed)]
        places[f] = [(p, h) for p, h in both if not p & blocked and not h & star]
    total, found = 0.0, {}
    for _ in range(samples):
        left, used, near, weight, open_stars = list(order), 0, 0, 1.0, star
        while left:
            if open_stars:   # pirma – figūros, kurioms priklauso jau rastos žvaigždės
                first = open_stars & -open_stars
                options = [(i, p, h) for i, f in enumerate(left) for p, h in places[f]
                           if p & first and not p & near and not p & used]
            else:
                options = [(0, p, h) for p, h in places[left[0]] if not p & near and not p & used and not p & star]
            if not options:
                weight = 0
                break
            i, p, h = options[rng.randrange(len(options))]
            weight *= len(options)
            left.pop(i)
            used, near, open_stars = used | p, near | h, open_stars & ~p
        if weight and not open_stars:
            total += weight
            found[used & ~star] = found.get(used & ~star, 0) + weight
    odds = {}
    for cells, weight in found.items():
        while cells:
            bit = cells & -cells
            cell = divmod(bit.bit_length() - 1, n)
            odds[cell] = odds.get(cell, 0) + weight / total
            cells ^= bit
    return odds


def fm_choose(n, empty, stars, completed, figures):
    dens = fm_odds(n, empty, stars, completed, figures) or fm_density(n, empty, stars, completed, figures)
    if not dens:
        return None, dens
    top = max(dens.values())
    best = sorted(c for c, v in dens.items() if v == top)
    return random.choice(best), dens


def fm_booster_target(n, dens, shape_cells):
    best, best_score = None, 0
    h = max(r for r, _ in shape_cells) + 1
    w = max(c for _, c in shape_cells) + 1
    for r0 in range(n - h + 1):
        for c0 in range(n - w + 1):
            score = sum(dens.get((r0 + r, c0 + c), 0) for r, c in shape_cells)
            if score > best_score:
                best, best_score = (r0, c0), score
    return best, best_score


def fm_spent_today():
    st = ap.state.get("fm_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def fm_add_spent(n):
    ap.state["fm_spent"] = {"day": ap.game_day(), "em": fm_spent_today() + int(n)}
    ap.save_state()


def fm_daily_limit():
    v = ap.state.get("fm_daily_emeralds", FM_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else FM_DAILY_EMERALDS


def fm_parse(zone_info):
    mp = zone_info["map"]
    n = len(mp)
    cells = [(r, c, mp[r][c]) for r in range(n) for c in range(n)]
    empty = {(r, c) for r, c, v in cells if v["is_opened"] and v["value"] == "+"}
    stars = {(r, c) for r, c, v in cells if v["is_opened"] and v["value"] == "P"}
    done = {(r, c) for r, c, v in cells if v["is_opened"] and v["value"] == "S"}
    return n, empty, stars, done


def fm_figures_total(info):
    """Kiek figūrų aktyvioje zonoje iš viso (0 – nežinoma)."""
    zone = next((z for z in info["zones_info"] if z["id"] == info.get("active_zone_id")), None) or {}
    return sum(len(rw.get("figures") or []) for rw in (zone.get("rewards") or {}).get("regular") or [])


def fm_figures_left(info):
    zone = next((z for z in info["zones_info"] if z["id"] == info.get("active_zone_id")), None)
    if not zone:
        return []
    return [f for rw in zone["rewards"]["regular"] if (rw.get("owned_amount") or 0) < (rw.get("total_amount") or 1)
            for f in (rw.get("figures") or [])]


def fm_drag(page, src_sel, square_index):
    src = page.query_selector(src_sel)
    squares = page.query_selector_all(FM_SQUARE_SEL)
    if not src or square_index >= len(squares):
        return False
    a, b = src.bounding_box(), squares[square_index].bounding_box()
    if not a or not b:
        return False
    x0, y0 = a["x"] + a["width"] / 2, a["y"] + a["height"] / 2
    x1, y1 = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x0, y0)
    page.mouse.down()
    for k in range(1, 16):
        page.mouse.move(x0 + (x1 - x0) * k / 15, y0 + (y1 - y0) * k / 15)
        page.wait_for_timeout(40)
    page.mouse.up()
    return True


FM_ENTER_TIMEOUT = 20            # tiek sekundžių laukiama, kol žaidimas nupieš mygtuką „Įeiti“


def fm_enter_button(page, timeout=FM_ENTER_TIMEOUT):
    """
    Matomas mygtukas „Įeiti“. Žaidimo duomenys (GraphQL) ateina anksčiau, nei žaidimas nupiešia lentelę, todėl
    laukiama, kol mygtukas atsiras; pakeliui uždaromi iššokę langai (pvz. pirmo apsilankymo paaiškinimas).
    """
    waited = 0.0
    while True:
        btn = next((b for b in ap.visible_elements(page, "button, .btn-round")
                    if (b.text_content() or "").strip().upper() == "ĮEITI"), None)
        if btn or waited >= timeout:
            return btn
        if waited >= 5:  # mygtukas vis dar nematomas – gal jį dengia iššokęs langas
            for close in ap.visible_elements(page, ".custom-popup-js .btn-popup-close, .popup .btn-popup-close"):
                try:
                    ap.press(close)
                except PlaywrightError:
                    pass
        ap.nap(1)
        waited += 1


def fashion_magazine_task(page, path, left_sec=None):
    """Mados žurnalas: įeina į zoną, naudoja nemokamus priedus ir ėjimus už smaragdus pagal figūrų tikimybes."""
    if fm_daily_limit() == 0:
        return 6 * 3600
    spy = ap.FmSpy(page)
    try:
        return _fashion_magazine(page, path, spy)
    finally:
        spy.close()


def _fashion_magazine(page, path, spy):
    start = len(spy.items)
    ap.open_page(page, path, quiet=True)
    body = spy.wait("FashionMagazine", start, timeout=15)
    if not body:
        ap.log.info("Mados žurnalas: puslapio duomenų negauta – bandysiu po 30 min.")
        ap.want_html()
        return 30 * 60
    info = body["data"]["fashionmagazine"]["EventInfo"]
    if info.get("is_event_completed"):
        ap.log.info("Mados žurnalas: renginys užbaigtas.")
        return 12 * 3600
    credits0 = ap.fm_credits(page)
    if not info.get("active_zone_id"):
        wait_free = max(0, int(info.get("next_free_game_time") or 0) - time.time()) if (info.get("next_free_game_time") or 0) > 10 ** 9 \
            else int(info.get("next_free_game_time") or 0)
        price = info.get("price_enter_zone") or {}
        if wait_free > 0 or price.get("credits") or price.get("emeralds"):
            ap.log.info("Mados žurnalas: nemokamai įeiti bus galima po %s.", ap.fmt_duration(wait_free or 3600))
            return max(60, wait_free or 3600) + ap.COOLDOWN_BUFFER_SEC
        btn = fm_enter_button(page)
        if not btn:
            ap.log.info("Mados žurnalas: mygtuko „Įeiti“ nerasta – bandysiu po 15 min.")
            ap.want_html()
            return 15 * 60
        start = len(spy.items)
        ap.press(btn)
        body = spy.wait("EnterRandomZone", start, timeout=15)
        if not body:
            return 10 * 60
        ap.count("fm_zones", note=body["data"]["fashionmagazine"]["EnterRandomZoneMutation"]["zone_info"]["name"])
        ap.nap(3)
        start = len(spy.items)
        ap.open_page(page, path, quiet=True)
        body = spy.wait("FashionMagazine", start, timeout=15)
        if not body:
            return 10 * 60
        info = body["data"]["fashionmagazine"]["EventInfo"]
    zi = info["zone_info"]
    figures = fm_figures_left(info)
    zone_name = zi.get("name") or "?"
    total = fm_figures_total(info)
    ap.wait_for(page, FM_SQUARE_SEL, timeout=15)
    actions = 0
    while figures and actions < FM_MAX_ACTIONS:
        n, empty, stars, done = fm_parse(zi)
        cell, dens = fm_choose(n, empty, stars, done, figures)
        if cell is None:
            break
        # 1) nemokami priedai (jų kaina deimantais – niekada neperkami; naudojami tik turimi)
        booster = next((b for b in zi.get("boosters_info") or [] if (b.get("own_amount") or 0) > 0), None)
        if booster:
            shape = {(r, c) for r, row in enumerate(booster["squares"]) for c, v in enumerate(row) if v}
            anchor, score = fm_booster_target(n, dens, shape)
            if anchor:
                h = max(r for r, _ in shape) + 1
                w = max(c for _, c in shape) + 1
                centre = (anchor[0] + h // 2, anchor[1] + w // 2)
                start = len(spy.items)
                if fm_drag(page, f".fm-booster-{booster['id']}", centre[0] * n + centre[1]):
                    body = spy.wait("OpenGridBox", start)
                    if body:
                        d = body["data"]["fashionmagazine"]["OpenGridBoxMutation"]
                        if d.get("status") == 1 and d.get("zone_info"):
                            zi = d["zone_info"]
                            ap.count("fm_boosters", note=f"{len(shape)} langelių")
                            actions += 1
                            figures = fm_after_open(d, figures)
                            continue
                ap.log.info("Mados žurnalas: priedo panaudoti nepavyko – toliau be jo.")
                zi = dict(zi, boosters_info=[b for b in zi["boosters_info"] if b is not booster])
                continue
        # 2) ėjimai už smaragdus – tik kai jų yra ir kaina tikrai smaragdais
        osi = zi.get("open_square_info") or {}
        tries = int(osi.get("emerald_tries_amount") or 0)
        price = int(osi.get("open_square_price_emeralds") or 0)
        if tries <= 0 or not price:
            break
        keep = fm_extend_reserve(zi)  # zonos laiko pratęsimui visada paliekama (prarasti zoną – blogiau nei ėjimas)
        if fm_spent_today() + price + keep > fm_daily_limit():
            ap.log.info("Mados žurnalas: šiandien išleista %d/%d smaragd.%s – daugiau neatidaroma.", fm_spent_today(),
                     fm_daily_limit(), f" ({keep} paliekama laiko pratęsimui)" if keep else "")
            break
        if not ap.reserve_allows(price, "Mados žurnalas", page):
            break
        tag = page.query_selector(".zone-grid-price-area-wrapper .square-price-tag")
        if not tag or "icon-currency-emeralds" not in (tag.get_attribute("class") or "").split():
            ap.log.info("Mados žurnalas: kaina ne smaragdais – nespaudžiama.")
            break
        r, c = cell
        start = len(spy.items)
        ap.press(page.query_selector_all(FM_SQUARE_SEL)[r * n + c])
        body = spy.wait("OpenGridBox", start)
        if not body:
            ap.log.warning("Mados žurnalas: atsakymo negauta – stabdoma.")
            break
        d = body["data"]["fashionmagazine"]["OpenGridBoxMutation"]
        if d.get("status") != 1 or not d.get("zone_info"):
            ap.log.info("Mados žurnalas: žaidimas nepriėmė ėjimo (%s).", d.get("message"))
            break
        zi = d["zone_info"]
        fm_add_spent(price)
        ap.count("fm_emeralds", price, quiet=True)
        v = zi["map"][r][c]["value"]
        ap.count("fm_opened", note=f"{r + 1} eil., {c + 1} stulp.: " + {"+": "tuščia", "P": "ŽVAIGŽDĖ", "S": "FIGŪRA BAIGTA"}.get(v, v))
        if v in ("P", "S"):
            ap.count("fm_stars", quiet=True)
        figures = fm_after_open(d, figures)
        actions += 1
        credits = (d.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            ap.log.warning("Mados žurnalas: DEIMANTŲ SUMAŽĖJO (%s → %s) – užduotis sustabdoma!", credits0, credits)
            ap.notify_problem(ap.MSG_TASK_FAILING, task="mados žurnalas (deimantai)", n=1)
            ap.state["fm_daily_emeralds"] = 0
            ap.save_state()
            return 12 * 3600
        ap.random_delay()
    # 3) zonos laikas: pratęsiamas, kol zona neužbaigta – po vieną zoną iki galo (už užbaigtą zoną – priedas),
    #    nes pasibaigus laikui pusiau rastos figūros prarandamos, o kita zona būna atsitiktinė ir nauja
    left = fm_time_left(zi)
    if figures and 0 < left < FM_EXTEND_BEFORE_MIN * 60:
        res = fm_extend(page, spy, zi, credits0)
        if res is False:
            return 12 * 3600
        if res:
            zi = res
            left = fm_time_left(zi)
    n, empty, stars, done = fm_parse(zi)
    osi = zi.get("open_square_info") or {}
    tries = int(osi.get("emerald_tries_amount") or 0)
    mx = int(osi.get("max_emerald_tries_amount") or 3)
    nxt = int(osi.get("timeleft_until_next_try") or 0)
    nxt = nxt - time.time() if nxt > 10 ** 9 else nxt
    ap.log.info("Mados žurnalas „%s“: figūrų liko %d, žvaigždžių rasta %d, atidaryta %d/%d | ėjimų %d/%d | šiandien %d/%d smaragd."
             " | zonoje liko %s, pratęsimas: %s",
             zone_name, len(figures), len(stars) + len(done), len(empty) + len(stars) + len(done), n * n,
             tries, mx, fm_spent_today(), fm_daily_limit(), ap.fmt_duration(left) if left > 0 else "?",
             fm_extend_price_text(zi))
    ap.note_board("fashion_magazine", zone=zone_name, width=n, have=max(0, total - len(figures)) if total else None, total=total or None,
                  grid="".join("x" if cell in done else "*" if cell in stars else "o" if cell in empty else "."
                               for cell in ((r, c) for r in range(n) for c in range(n))))
    if not figures:
        return 5 * 60  # zona baigta – netrukus kita
    return fm_wait(zi, tries, mx, max(0, nxt), left)


def fm_wait(zi, tries, mx, nxt, left):
    """Kada grįžti: kol ėjimai dar ne pilni; zonos pabaigoje – pratęsti laiko arba panaudoti paskutinių ėjimų."""
    if left > 0 and fm_extend_reserve(zi):   # laiką dar galima pratęsti
        return max(120, min(ap.tries_wait(tries, mx, nxt, FM_TRY_SEC), left - FM_EXTEND_BEFORE_MIN * 60 + 60))
    return max(120, ap.tries_wait(tries, mx, nxt, FM_TRY_SEC, left if left > 0 else None))


def fm_time_left(zi):
    until = int(zi.get("zone_active_until_time") or 0)
    return until - time.time() if until > 10 ** 9 else 0


def fm_extend_reserve(zi):
    """Kiek smaragdų palikti zonos laiko pratęsimui (0 – jei pratęsti vis tiek nebūtų galima)."""
    extra = zi.get("additional_time_info") or {}
    price = extra.get("price") or {}
    if not extra.get("can_buy_time") or price.get("credits"):
        return 0
    return int(price.get("emeralds") or 0)


def fm_extend_price_text(zi):
    extra = zi.get("additional_time_info") or {}
    price = extra.get("price") or {}
    if not extra:
        return "duomenų nėra"
    what = (f"{price['credits']} DEIMANT." if price.get("credits") else
            f"{price['emeralds']} smaragd." if price.get("emeralds") else f"kaina nežinoma {price}")
    dur = int(extra.get("duration") or 0)
    return f"{what}{f' / {ap.fmt_duration(dur)}' if dur else ''}{'' if extra.get('can_buy_time') else ' (dabar negalima)'}"


def fm_extend_note(zi, why):
    """Kodėl laikas nepratęstas – į žurnalą rašoma kartą tai zonai ir priežasčiai (kad būtų matyti, ne tyliai)."""
    key = f"{zi.get('id')}:{why}"
    if ap.state.get("fm_extend_noted") != key:
        ap.state["fm_extend_noted"] = key
        ap.save_state()
        ap.log.info("Mados žurnalas: zonos laikas nepratęstas – %s.", why)


FM_EXTEND_CONFIRM_JS = """() => {
    // patvirtinimo langas po „Pratęsti laiką“: mygtukas be deimantų kainos
    const bad = '[class*="diamond"], [class*="credit"]';
    const btn = [...document.querySelectorAll('.popup button, .custom-popup-js button, [class*="popup"] button, [class*="modal"] button')]
        .filter(e => e.getClientRects().length > 0)
        .filter(e => /^(pratęsti|taip|patvirtinti|gerai|pirkti)/i.test((e.textContent || '').trim()))
        .find(e => !e.querySelector(bad));
    if (!btn) return null;
    btn.setAttribute('data-ap-fm-confirm', '1');
    return (btn.textContent || '').trim();
}"""


def fm_extend(page, spy, zi, credits0):
    """Nuperka zonos laiko už smaragdus. Grąžina naują zone_info (pratęsta), None (ne) arba False (sumažėjo deimantų)."""
    extra = zi.get("additional_time_info") or {}
    price = extra.get("price") or {}
    em = int(price.get("emeralds") or 0)
    if not extra.get("can_buy_time"):
        fm_extend_note(zi, f"žaidimas dabar neleidžia ({fm_extend_price_text(zi)})")
        return None
    if price.get("credits"):
        fm_extend_note(zi, f"kainuoja {price['credits']} deimant. – deimantais nemokama")
        return None
    if not em:
        fm_extend_note(zi, f"kaina nežinoma ({price})")
        return None
    if fm_spent_today() + em > fm_daily_limit():
        fm_extend_note(zi, f"viršytų dienos ribą ({fm_spent_today()} + {em} > {fm_daily_limit()}; „zurnalas <N>“ – pakeisti)")
        return None
    if not ap.reserve_allows(em, "Mados žurnalas", page):
        return None
    btn = next((b for b in ap.visible_elements(page, "button, .btn-round")
                if "PRATĘSTI" in (b.text_content() or "").upper()), None)
    if not btn:
        fm_extend_note(zi, "mygtuko „Pratęsti laiką“ nerasta")
        ap.want_html()
        return None
    if btn.query_selector('[class*="diamond"], [class*="credit"]'):
        fm_extend_note(zi, "mygtuke rodoma deimantų kaina – nespaudžiama")
        ap.want_html()
        return None
    start = len(spy.items)
    ap.press(btn)
    body = spy.wait("ExtendTimeInZone", start, timeout=4)
    if not body:  # gal iššoko patvirtinimo langas
        confirm = page.evaluate(FM_EXTEND_CONFIRM_JS)
        if confirm:
            ap.click(page, "[data-ap-fm-confirm]")
            body = spy.wait("ExtendTimeInZone", start, timeout=10)
    credits = ap.fm_credits(page)
    if credits0 is not None and credits is not None and credits < credits0:
        ap.log.warning("Mados žurnalas: DEIMANTŲ SUMAŽĖJO (%s → %s) po laiko pratęsimo – užduotis sustabdoma!", credits0, credits)
        ap.notify_problem(ap.MSG_TASK_FAILING, task="mados žurnalas (deimantai)", n=1)
        ap.state["fm_daily_emeralds"] = 0
        ap.save_state()
        return False
    if not body:
        fm_extend_note(zi, "paspaudus „Pratęsti laiką“ žaidimas neatsakė")
        ap.want_html()
        return None
    d = (body.get("data") or {}).get("fashionmagazine", {}).get("ExtendTimeInZoneMutation") or {}
    if d.get("status") != 1:
        fm_extend_note(zi, f"žaidimas nepriėmė ({d.get('message')})")
        return None
    fm_add_spent(em)
    ap.count("fm_extended", note=f"{zi.get('name') or ''}: {em} smaragd.")
    new = dict(zi, additional_time_info=d.get("additional_time_info") or extra)
    if d.get("zone_active_until_time"):
        new["zone_active_until_time"] = d["zone_active_until_time"]
    else:
        new["zone_active_until_time"] = int(time.time() + fm_time_left(zi) + int(extra.get("duration") or 4 * 3600))
    return new


def fm_after_open(d, figures):
    """Po atidarymo: užbaigtos figūros (gauti drabužiai) pašalinamos iš paieškos."""
    got = (d.get("rewards") or {}).get("regular") or []
    for rw in got:
        for f in rw.get("figures") or []:
            if f in figures:
                figures = list(figures)
                figures.remove(f)
        ap.count("fm_figures", note=rw.get("name") or "drabužis")
    if (d.get("rewards") or {}).get("final"):
        ap.count("fm_zone_done", note=(d.get("zone_info") or {}).get("name") or "")
    return figures
