"""
Langeliai (renginys „blocks“, pvz. „SPA oazė“): lygiai su 10×10 spalvotų langelių lenta. Paspaudus ≥2 gretimų
tos pačios spalvos langelių grupę (pirmas paspaudimas pažymi, antras – patvirtina) jie surenkami, viršutiniai
nukrenta, iš viršaus atsiranda nauji (atsitiktiniai). Kiekvienam lygio daiktui reikia surinkti tam tikrų spalvų
kiekius. Ėjimų – apie 17 per žaidimą; žaidimas kainuoja 1 gyvybę (daugiausiai 3, +1 kas 2 val.).
KAINOS: papildomi ėjimai, plaktukai ir spalvų bombos – tik DEIMANTAI (niekada neperkama); gyvybės ir bombos –
smaragdai (robotas jų neperka – žaidžia tik nemokamomis gyvybėmis). Turimi priedai
(plaktukas, bomba, spalvų bomba) panaudojami patys, kai jie naudingi.
Ėjimas renkamas žiūrint 2 ėjimus į priekį: kiek surinks dar reikalingų spalvų langelių (naujų langelių spalvos
nežinomos, todėl jie skaičiuojami kaip tušti).
"""

import math
import random
from collections import Counter

from playwright.sync_api import Error as PlaywrightError

import autopanele as ap   # bendros roboto funkcijos ir būsena


BLOCKS_SQ_SEL = ".blocks-zone-grid .inside .square"
BLOCKS_MAX_STEPS = 60            # saugiklis vienam žaidimui


def blocks_need(zone_info):
    """Kiek kiekvienos spalvos dar reikia (sumuojant visus dar negautus daiktus)."""
    need = Counter()
    for rw in (zone_info.get("rewards") or {}).get("regular") or []:
        if (rw.get("owned_amount") or 0) >= (rw.get("total_amount") or 1):
            continue
        for c in rw.get("color_blocks_info") or []:
            left = (c.get("needed") or 0) - (c.get("owned") or 0)
            if c.get("color") and left > 0:
                need[c["color"]] += left
    return need


def blocks_groups(grid):
    n, m = len(grid), len(grid[0]) if grid else 0
    seen, groups = set(), []
    for r in range(n):
        for c in range(m):
            if (r, c) in seen or not grid[r][c]:
                continue
            col, stack, cells = grid[r][c], [(r, c)], []
            seen.add((r, c))
            while stack:
                y, x = stack.pop()
                cells.append((y, x))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    yy, xx = y + dy, x + dx
                    if 0 <= yy < n and 0 <= xx < m and (yy, xx) not in seen and grid[yy][xx] == col:
                        seen.add((yy, xx))
                        stack.append((yy, xx))
            if len(cells) >= 2:
                groups.append((col, cells))
    return groups


def blocks_remove(grid, cells):
    """Pašalina langelius ir nuleidžia viršutinius; nauji (nežinomi) – None."""
    g = [row[:] for row in grid]
    for y, x in cells:
        g[y][x] = None
    n = len(g)
    for x in range(len(g[0])):
        col = [g[y][x] for y in range(n) if g[y][x] is not None]
        col = [None] * (n - len(col)) + col
        for y in range(n):
            g[y][x] = col[y]
    return g


def blocks_gain(color, size, need):
    return min(size, need.get(color, 0))


def blocks_best_move(grid, need):
    """Grąžina (eilutė, stulpelis, spalva, dydis) geriausiam ėjimui arba None."""
    best, best_score = None, -1.0
    for col, cells in blocks_groups(grid):
        g1 = blocks_gain(col, len(cells), need)
        need2 = Counter(need)
        need2[col] = max(0, need2[col] - len(cells))
        grid2 = blocks_remove(grid, cells)
        follow = max((blocks_gain(c2, len(cl2), need2) for c2, cl2 in blocks_groups(grid2)), default=0)
        score = g1 + 0.8 * follow + 0.01 * len(cells)  # lygiu atveju – didesnė grupė (daugiau maišo lentą)
        if score > best_score:
            best_score = score
            best = (cells[0][0], cells[0][1], col, len(cells))
    return best


def blocks_booster_target(grid, kind, need):
    """Geriausias langelis priedui: (eilutė, stulpelis, nauda). Bomba – 3×3, spalvų bomba – visa spalva, plaktukas – 1."""
    n, m = len(grid), len(grid[0]) if grid else 0
    best = None
    if kind == "color_bomb":
        cnt = Counter(c for row in grid for c in row if c)
        for col, k in cnt.items():
            gain = min(k, need.get(col, 0))
            if gain and (not best or gain > best[2]):
                r, c = next((y, x) for y in range(n) for x in range(m) if grid[y][x] == col)
                best = (r, c, gain)
        return best
    for r in range(n):
        for c in range(m):
            cells = [(y, x) for y in range(r - 1, r + 2) for x in range(c - 1, c + 2)
                     if 0 <= y < n and 0 <= x < m] if kind == "bomb" else [(r, c)]
            cnt = Counter(grid[y][x] for y, x in cells if grid[y][x])
            gain = sum(min(k, need.get(col, 0)) for col, k in cnt.items())
            if gain and (not best or gain > best[2]):
                best = (r, c, gain)
    return best


BLOCKS_NO_RESPONSE = "no-response"


def blocks_dom_grid(page, n, m):
    """Lentos spalvos taip, kaip jas rodo puslapis (eilutėmis). Laukiama, kol kritimo animacija nurims
    (du skaitymai iš eilės sutampa). None – jei langelių skaičius nesutampa."""
    prev = None
    for _ in range(8):
        try:
            cls = page.evaluate("(s) => [...document.querySelectorAll(s)].map(e => e.className)", BLOCKS_SQ_SEL)
        except PlaywrightError:
            return None
        if len(cls) != n * m:
            return None
        cols = [(c.replace("square", "", 1).split() or [None])[0] for c in cls]
        cur = [cols[i * m:(i + 1) * m] for i in range(n)]
        if cur == prev:
            return cur
        prev = cur
        page.wait_for_timeout(400)
    return prev


def blocks_sync_dom(page, zi):
    """Ėjimai planuojami pagal puslapyje matomą lentą: jei ji nesutampa su serverio duomenimis, paspaudus
    „vieną“ langelį žaidimas užklausos nesiunčia ir atsakymo nebūna."""
    grid = zi.get("map") or []
    if not grid or not grid[0]:
        return zi
    dom = blocks_dom_grid(page, len(grid), len(grid[0]))
    if not dom or dom == grid:
        return zi
    known = {v for row in grid for v in row if v}
    if not all(v in known for row in dom for v in row):
        return zi  # nežinomos klasės (pvz. specialūs langeliai) – paliekami serverio duomenys
    diff = sum(a != b for ra, rb in zip(grid, dom) for a, b in zip(ra, rb))
    ap.log.info("Langeliai: lenta puslapyje skiriasi nuo duomenų (%d langel.) – naudojama puslapio.", diff)
    return dict(zi, map=dom)


_deals_closed = set()


def blocks_close_buy_popup(page):
    """Uždaro „Gauti daugiau ėjimų“ ir kitus pirkimo langus – TIK kryželiu (mygtuko „Pirkti“ niekada)."""
    return page.evaluate("""() => { const p = document.querySelector('#popup.react-popup');
        if (!p || !p.getClientRects().length || !p.querySelector('.buy-popup-option, [class*="buy-moves"], [class*="price"]')) return false;
        const x = p.querySelector('#inform-popup-close-btn:not(.hidden), #confirm-popup-close-btn:not(.hidden)');
        if (!x) return false; x.click(); return true; }""")


BLOCKS_DAILY_EMERALDS = 150      # langeliai: smaragdų per parą gyvybėms pirkti („langeliai <N>“; 0 – tik nemokamos)
BLOCKS_LIFE_SEC = 2 * 3600       # nemokama gyvybė – kas tiek
BLOCKS_MAX_EM_PER_ITEM = 30      # pirkti, tik jei papildomas tikėtinas daiktas kainuoja ne daugiau smaragdų


def blocks_spent_today():
    st = ap.state.get("blocks_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def blocks_daily_limit():
    v = ap.state.get("blocks_daily_emeralds", BLOCKS_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else BLOCKS_DAILY_EMERALDS


def blocks_item_need(rw):
    need = Counter()
    for c in rw.get("color_blocks_info") or []:
        left = (c.get("needed") or 0) - (c.get("owned") or 0)
        if c.get("color") and left > 0:
            need[c["color"]] += left
    return need


def blocks_focus_need(zone_info):
    """Žaidimui pasibaigus nebaigtų daiktų progresas dingsta, todėl ėjimai skiriami vienam – arčiausiai pabaigos – daiktui."""
    best = None
    for rw in (zone_info.get("rewards") or {}).get("regular") or []:
        if (rw.get("owned_amount") or 0) >= (rw.get("total_amount") or 1):
            continue
        need = blocks_item_need(rw)
        if need and (best is None or sum(need.values()) < sum(best.values())):
            best = need
    return best or Counter()


def blocks_items_left(info):
    """Visų dar negautų daiktų reikalavimai (pilni – progresas tarp žaidimų nesaugomas), lygių eilės tvarka."""
    reqs = []
    for z in info.get("zones_info") or []:
        if z.get("is_completed"):
            continue
        zone = []
        for rw in (z.get("rewards") or {}).get("regular") or []:
            if (rw.get("owned_amount") or 0) >= (rw.get("total_amount") or 1):
                continue
            zone.append(sum((c.get("needed") or 0) for c in rw.get("color_blocks_info") or []))
        reqs += sorted(r for r in zone if r > 0)
    return reqs


def blocks_item_chance(req, clicks):
    """Tikimybė vieną daiktą surinkti per vieną žaidimą (pagal boto strategijos simuliaciją: per 20 ėjimų – vid. ~33
    reikalingi langeliai; daugiau ėjimų duoda šiek tiek mažiau langelių per ėjimą)."""
    k = max(1, clicks) / 20
    mu, sd = 33.5 * k ** 0.8, 6.0 * k ** 0.5
    return 0.5 * (1 + math.erf((mu - req) / (sd * math.sqrt(2))))


def blocks_simulate(reqs, games, clicks, runs=2000):
    """Grąžina (tikimybė surinkti viską, tikėtinas laimėtų daiktų skaičius) per `games` žaidimų."""
    if not reqs:
        return 1.0, 0.0
    ps = [blocks_item_chance(r, clicks) for r in reqs]
    rng = random.Random(574)  # tie patys atsitiktiniai skaičiai – palyginimai su/be pirkinio neiškraipomi
    done_all = total = 0
    for _ in range(runs):
        i = 0
        for _g in range(games):
            if i >= len(ps):
                break
            if rng.random() < ps[i]:
                i += 1
        total += i
        done_all += i >= len(ps)
    return done_all / runs, total / runs


def blocks_buy_plan(info):
    """Grąžina (pakas arba None, paaiškinimas) – ar verta pirkti gyvybių ir kurį paketą."""
    reqs = blocks_items_left(info)
    lives = info.get("enter_zone_info") or {}
    left = int(info.get("timeleft") or 0)
    nxt = int(lives.get("timeleft_until_next_free_life") or BLOCKS_LIFE_SEC)
    free = int(lives.get("lives_amount") or 0) + (1 + max(0, left - nxt) // BLOCKS_LIFE_SEC if left > nxt else 0)
    clicks = int(ap.state.get("blocks_clicks") or 20)
    p_free, e_free = blocks_simulate(reqs, free, clicks)
    cur = f"{blocks_item_chance(reqs[0], clicks):.0%}" if reqs else "–"
    text = (f"liko {len(reqs)} daikt., nemokamų žaidimų iki pabaigos ~{free}; kito daikto tikimybė per žaidimą {cur}; "
            f"tikėtina laimėti dar ~{e_free:.1f} – tikimybė renginį baigti {p_free:.0%}")
    best = None
    for pk in sorted(lives.get("life_packs") or [], key=lambda x: x.get("amount") or 0):
        price = pk.get("price") or {}
        em = price.get("emeralds")
        if not em or price.get("credits") or price.get("dollars"):
            continue
        p, e = blocks_simulate(reqs, free + (pk.get("amount") or 0), clicks)
        gain = e - e_free
        if gain <= 0.05:
            continue
        per_item = em / gain
        if per_item <= BLOCKS_MAX_EM_PER_ITEM and (not best or per_item < best[3]):
            best = (pk, p, e, per_item)
    if not best:
        return None, text + " – pirkti neverta (papildomos gyvybės prizų beveik nepridėtų)"
    pk, p, e, per_item = best
    return pk, text + (f"; su +{pk['amount']} gyvyb. – ~{e:.1f} daikt., baigti {p:.0%} "
                       f"(kaina {pk['price']['emeralds']} smaragd., ~{per_item:.0f} už papildomą daiktą)")


def _blocks_buy_lives(page, spy, pack, credits0):
    """Nuperka gyvybių paketą už smaragdus. Grąžina True, jei gyvybių padaugėjo."""
    em = pack["price"]["emeralds"]
    if blocks_spent_today() + em > blocks_daily_limit():
        ap.log.info("Langeliai: šiandien gyvybėms išleista %d/%d smaragd. – neperkama.", blocks_spent_today(), blocks_daily_limit())
        return False
    if not ap.reserve_allows(em, "Langeliai", page):
        return False
    btn = page.query_selector(".buy-lives-button")
    if not btn:
        return False
    ap.press(btn)
    if not ap.wait_for(page, ".blocks-event-buy-lives-popup li.single-option", timeout=8):
        ap.log.info("Langeliai: gyvybių pirkimo langas neatsidarė.")
        return False
    ap.nap(1)
    opt = page.evaluate_handle("""(a) => [...document.querySelectorAll('.blocks-event-buy-lives-popup li.single-option')].find(li =>
        parseInt((li.querySelector('.value-amount') || {}).textContent) === a.amount
        && !li.querySelector('[class*="credits"], [class*="diamond"], [class*="dollars"]')
        && parseInt(((li.querySelector('.option-button [class*="emeralds"]') || {}).textContent || '').replace(/\\D/g, '')) === a.em)
        || null""", {"amount": pack["amount"], "em": em}).as_element()
    buy = opt.query_selector(".option-button button") if opt else None
    if not buy:
        ap.log.warning("Langeliai: gyvybių paketas lange atrodo kitaip nei duomenyse – nespaudžiama.")
        blocks_close_buy_popup(page)
        return False
    emeralds0 = ap.header_emeralds(page)
    buy.click()
    ap.nap(2.5)
    # jei klausia patvirtinimo – Ok tik jei lange nėra deimantų
    page.evaluate("""() => { const p = document.querySelector('#popup.react-popup'); if (!p || !p.getClientRects().length) return;
        if (p.querySelector('[class*="credits"], [class*="diamond"]')) return;
        const ok = [...p.querySelectorAll('#confirm-buttons-container:not(.hidden) button')].find(b => /^ok$/i.test(b.textContent.trim()));
        if (ok) ok.click(); }""")
    ap.nap(2)
    blocks_close_buy_popup(page)
    ap.dice_close_info_popup(page)
    credits = ap.fm_credits(page)
    if credits0 is not None and credits is not None and credits < credits0:
        ap.log.warning("Langeliai: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        ap.notify_problem(ap.MSG_TASK_FAILING, task="langeliai (deimantai)", n=1)
        ap.state["blocks_daily_emeralds"] = 0
        ap.save_state()
        return False
    page.reload(wait_until="domcontentloaded")
    ap.nap(3)
    spent = max(0, emeralds0 - ap.header_emeralds(page))
    if not spent:
        ap.log.info("Langeliai: gyvybių nupirkti nepavyko (smaragdų nesumažėjo).")
        ap.want_html()
        return False
    spent = min(spent, em)  # tarp jų galėjo pasikeisti ir kas kita
    ap.state["blocks_spent"] = {"day": ap.game_day(), "em": blocks_spent_today() + spent}
    ap.save_state()
    ap.count("blocks_emeralds", spent, quiet=True)
    ap.count("blocks_lives_bought", pack["amount"], note=f"{spent} smaragd.")
    return True


def _blocks_no_lives(page, spy, path, info, credits0, why):
    """Gyvybių nėra: įvertina, ar verta pirkti; jei nupirkta – grąžina naujus renginio duomenis, kitaip – laukimo sekundes."""
    lives = info.get("enter_zone_info") or {}
    wait = int(lives.get("timeleft_until_next_free_life") or 3600) + ap.COOLDOWN_BUFFER_SEC
    pack, text = blocks_buy_plan(info)
    ap.log.info("Langeliai: %s; %s.", why, text)
    if not pack or not _blocks_buy_lives(page, spy, pack, credits0):
        ap.log.info("Langeliai: kita nemokama gyvybė po %s", ap.fmt_duration(wait - ap.COOLDOWN_BUFFER_SEC))
        return wait
    start = len(spy.items)
    ap.open_page(page, path, quiet=True)
    new = _blocks_info(spy, start, "BlocksEventData")
    if not new or int((new.get("enter_zone_info") or {}).get("lives_amount") or 0) <= 0:
        return 10 * 60
    return new


def blocks_task(page, path, left_sec=None):
    spy = ap.FmSpy(page, ops=("Blocks", "EnterZone", "ClickBlock", "Live"))
    try:
        return _blocks(page, path, spy)
    finally:
        spy.close()


def _blocks_info(spy, start, op, timeout=15):
    body = spy.wait(op, start, timeout=timeout)
    try:
        return next(iter(body["data"]["blocks"].values()))
    except (TypeError, KeyError, StopIteration, AttributeError):
        return None


def _blocks(page, path, spy):
    start = len(spy.items)
    ap.open_page(page, path, quiet=True)
    info = _blocks_info(spy, start, "BlocksEventData")
    if not info:
        ap.log.info("Langeliai: puslapio duomenų negauta – bandysiu po 30 min.")
        ap.want_html()
        return 30 * 60
    if info.get("is_event_completed"):
        ap.log.info("Langeliai: renginys užbaigtas.")
        return 12 * 3600
    credits0 = ap.fm_credits(page)
    lives = info.get("enter_zone_info") or {}
    zi = info.get("zone_info") if info.get("active_zone_id") else None
    if zi and zi.get("map") and int(zi.get("available_clicks") or 0) <= 0:
        # ankstesnis žaidimas be ėjimų: pirma bandoma užbaigti turimais priedais, paskui išeinama ir pradedamas naujas
        if ap.wait_for(page, BLOCKS_SQ_SEL, timeout=15):
            blocks_close_buy_popup(page)
            zi = _blocks_use_boosters(page, spy, zi, credits0)
            if zi is False:
                return 12 * 3600
        if not blocks_need(zi):
            return 5 * 60
        if (lives.get("lives_amount") or 0) <= 0:
            res = _blocks_no_lives(page, spy, path, info, credits0, "ėjimai baigėsi, gyvybių nėra")
            if not isinstance(res, dict):
                return res
            info, lives = res, res.get("enter_zone_info") or {}
            ap.wait_for(page, BLOCKS_SQ_SEL, timeout=15)
        if not _blocks_leave(page):
            ap.log.info("Langeliai: iš baigto žaidimo išeiti nepavyko.")
            ap.want_html()
            return 30 * 60
        zi = None
    if not zi or not zi.get("map"):
        if (lives.get("lives_amount") or 0) <= 0:
            res = _blocks_no_lives(page, spy, path, info, credits0, "gyvybių nėra")
            if not isinstance(res, dict):
                return res
            info, lives = res, res.get("enter_zone_info") or {}
        if not ap.wait_for(page, ".blocks-zones-map-item.active", timeout=10):
            ap.log.info("Langeliai: aktyvaus lygio nerasta (gal visi baigti).")
            ap.want_html()
            return 6 * 3600
        start = len(spy.items)
        page.evaluate("""() => { const e = document.querySelector('.blocks-zones-map-item.active');
            (e.querySelector('.zone-image') || e).click(); }""")
        d = _blocks_info(spy, start, "EnterZone")
        if not d or not (d.get("zone_info") or {}).get("map"):
            ap.log.info("Langeliai: į lygį įeiti nepavyko (%s).", (d or {}).get("message"))
            ap.want_html()
            return 30 * 60
        credits = (d.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            ap.log.warning("Langeliai: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
            ap.notify_problem(ap.MSG_TASK_FAILING, task="langeliai (deimantai)", n=1)
            return 12 * 3600
        zi = d["zone_info"]
        if zi.get("available_clicks"):
            ap.state["blocks_clicks"] = int(zi["available_clicks"])
        ap.count("blocks_games", note=f"gyvybių liko {(d.get('enter_zone_info') or {}).get('lives_amount', '?')}")
    if not ap.wait_for(page, BLOCKS_SQ_SEL, timeout=15):
        ap.log.info("Langeliai: lenta neatsidarė.")
        ap.want_html()
        return 30 * 60
    ap.nap(2)
    ap.close_deal_popup(page)
    steps = retries = 0
    while steps < BLOCKS_MAX_STEPS:
        clicks = int(zi.get("available_clicks") or 0)
        need = blocks_need(zi)
        if clicks <= 0 or not need or not zi.get("map"):
            break
        zi = blocks_sync_dom(page, zi)
        grid = zi.get("map") or []
        mv = blocks_best_move(grid, blocks_focus_need(zi) or need)
        if not mv:
            ap.log.info("Langeliai: lentoje nebėra ką paspausti.")
            break
        r, c, col, size = mv
        d = _blocks_click(page, spy, zi, r, c)
        if d is False:
            return 12 * 3600
        if d == BLOCKS_NO_RESPONSE and retries < 2:
            retries += 1  # lenta galėjo persipiešti – perskaitoma iš naujo ir bandoma kitas ėjimas
            ap.nap(2)
            continue
        if d == BLOCKS_NO_RESPONSE:
            ap.log.warning("Langeliai: atsakymo negauta %d k. iš eilės – stabdoma.", retries + 1)
            ap.want_html()  # puslapis išsaugomas į „klaidos“ – kad būtų matyti, kas trukdo
            break
        if not d:
            break
        retries = 0
        steps += 1
        got = blocks_gain(col, size, need)
        ap.count("blocks_taps", quiet=True)
        if got:
            ap.count("blocks_collected", got, quiet=True)
        zi = _blocks_after(d, zi)
    if zi and blocks_need(zi) and int(zi.get("available_clicks") or 0) <= 0:
        ap.nap(1.5)
        blocks_close_buy_popup(page)  # „Gauti daugiau ėjimų“ (už deimantus) – tik uždaroma
        zi = _blocks_use_boosters(page, spy, zi, credits0)
        if zi is False:
            return 12 * 3600
    need = blocks_need(zi) if zi else {}
    ap.log.info("Langeliai: ėjimų %d, dar reikia: %s.", steps,
             ", ".join(f"{k} {v}" for k, v in need.items()) or "nieko (lygis baigtas)")
    for _ in range(3):
        if not (blocks_close_buy_popup(page) or ap.dice_close_info_popup(page)):
            break
        ap.nap(1)
    return 5 * 60  # po 5 min. – kitas žaidimas, jei liko gyvybių (kitaip palaukiama nemokamos)


def _blocks_click(page, spy, zi, r, c, booster=None):
    """Vienas ėjimas (arba priedas). Grąžina ClickBlock atsakymą, None (nepavyko), BLOCKS_NO_RESPONSE (žaidimas
    neišsiuntė užklausos – dažniausiai paspaustas langelis neturi kaimyno ta pačia spalva) arba False (sumažėjo deimantų)."""
    grid = zi.get("map") or []
    n = len(grid[0]) if grid else 0
    squares = page.query_selector_all(BLOCKS_SQ_SEL)
    if not n or len(squares) != len(grid) * n:
        ap.log.info("Langeliai: lentos langelių %d, o duomenyse %d – stabdoma.", len(squares), len(grid) * n)
        return None
    ap.close_deal_popup(page)  # pasiūlymo langas gali iššokti bet kada ir uždengti lentą
    credits0 = ap.fm_credits(page)
    start = len(spy.items)
    idx = r * n + c
    d = None
    for attempt in range(2):  # lenta po kritimo animacijos gali persipiešti – tada bandoma dar kartą
        if booster:
            btn = page.query_selector(f".blocks-booster.{booster}")
            if not btn:
                return None
            ap.mouse_click(btn)
            page.wait_for_timeout(800)
        ap.mouse_click(page.query_selector_all(BLOCKS_SQ_SEL)[idx])  # pirmas paspaudimas pažymi (priedui – gali iškart suveikti)
        d = _blocks_info(spy, start, "ClickBlock", timeout=2.5)
        if d:
            break
        marked = page.evaluate("(a) => { const s = document.querySelectorAll(a.sel)[a.i];"
                               " return !!s && s.className.replace('square', '').trim().split(/\\s+/).length > 1; }",
                               {"sel": BLOCKS_SQ_SEL, "i": idx})
        if marked or booster:
            ap.mouse_click(page.query_selector_all(BLOCKS_SQ_SEL)[idx])  # antras – patvirtina
            d = _blocks_info(spy, start, "ClickBlock", timeout=10)
            if d:
                break
        page.wait_for_timeout(1500)
    if not d:
        cls = page.evaluate("(a) => (document.querySelectorAll(a.sel)[a.i] || {}).className || ''",
                            {"sel": BLOCKS_SQ_SEL, "i": idx})
        # kas iš tikrųjų yra virš langelio (gal jį dengia koks langas) – kad būtų aišku, kodėl žaidimas neatsako
        top = page.evaluate("""(a) => { const s = document.querySelectorAll(a.sel)[a.i]; if (!s) return 'langelio nėra';
            const r = s.getBoundingClientRect(); if (!r.width) return 'langelis nematomas';
            const e = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            if (!e) return 'už ekrano ribų'; if (e === s || s.contains(e)) return '';
            return (e.id ? '#' + e.id : '') + '.' + String(e.className || e.tagName).trim().split(/\\s+/).join('.'); }""",
                            {"sel": BLOCKS_SQ_SEL, "i": idx})
        ap.log.warning("Langeliai: atsakymo negauta (langelis %d,%d „%s“, duomenyse „%s“%s%s).", r, c, cls.strip(),
                    grid[r][c], f", priedas {booster}" if booster else "", f", ant viršaus: {top}" if top else "")
        return BLOCKS_NO_RESPONSE
    credits = (d.get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        ap.log.warning("Langeliai: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        ap.notify_problem(ap.MSG_TASK_FAILING, task="langeliai (deimantai)", n=1)
        return False
    if d.get("status") != 1 or not d.get("zone_info"):
        ap.log.info("Langeliai: ėjimas nepriimtas (%s).", d.get("message"))
        blocks_close_buy_popup(page) or ap.dice_close_info_popup(page)
        return None
    return d


def _blocks_after(d, zi):
    for rw in (d.get("rewards") or {}).get("regular") or []:
        ap.count("blocks_items", note=rw.get("name") or "daiktas")
    if (d.get("rewards") or {}).get("final"):
        ap.count("blocks_levels", note="lygis baigtas")
    ap.nap(2.2)  # langelių kritimo animacija
    new = d.get("zone_info") or zi
    if "lady_boosters" not in new and zi.get("lady_boosters"):
        new = dict(new, lady_boosters=zi["lady_boosters"])
    return new


def blocks_owned_boosters(page, zi):
    owned = dict(zi.get("lady_boosters") or {})
    if not owned:
        try:
            owned = page.evaluate("""() => { const o = {}; document.querySelectorAll('.blocks-booster').forEach(b => {
                const k = (b.className.match(/blocks-booster (\\w+)/) || [])[1];
                if (k) o[k] = parseInt((b.textContent || '').replace(/\\D/g, '')) || 0; }); return o; }""")
        except PlaywrightError:
            owned = {}
    return {k: int(v or 0) for k, v in owned.items() if k in ("hammer", "bomb", "color_bomb")}


def blocks_booster_cells(grid, kind, r, c):
    n, m = len(grid), len(grid[0]) if grid else 0
    if kind == "color_bomb":
        return [(y, x) for y in range(n) for x in range(m) if grid[y][x] == grid[r][c]]
    if kind == "bomb":
        return [(y, x) for y in range(r - 1, r + 2) for x in range(c - 1, c + 2) if 0 <= y < n and 0 <= x < m]
    return [(r, c)]


def blocks_boosters_enough(grid, owned, need):
    """Ar turimi priedai (be naujų, dar nežinomų langelių) surinktų viską, ko trūksta daiktui. Jei ne – priedai pasaugomi,
    nes nebaigto daikto progresas žaidimui pasibaigus dingsta."""
    need, g = Counter(need), [row[:] for row in grid]
    for kind in ("color_bomb", "bomb", "hammer"):
        for _ in range(owned.get(kind, 0)):
            if not +need:
                return True
            t = blocks_booster_target(g, kind, +need)
            if not t:
                break
            cells = blocks_booster_cells(g, kind, t[0], t[1])
            for col, k in Counter(g[y][x] for y, x in cells if g[y][x]).items():
                need[col] = max(0, need[col] - k)
            g = blocks_remove(g, cells)
    return not +need


def _blocks_use_boosters(page, spy, zi, credits0):
    """Kai ėjimų nebėra: turimi priedai (spalvų bomba, bomba, plaktukas) – ten, kur surinks daugiausiai reikalingų."""
    owned = blocks_owned_boosters(page, zi)
    focus = blocks_focus_need(zi)
    if not focus:
        return zi
    if not blocks_boosters_enough(zi.get("map") or [], owned, focus):
        ap.log.info("Langeliai: priedų neužtektų baigti daiktą (trūksta %d) – jie pasaugomi.", sum(focus.values()))
        return zi
    for kind in ("color_bomb", "bomb", "hammer"):
        while owned.get(kind, 0) > 0:
            need = blocks_focus_need(zi)
            if not need:
                return zi
            zi = blocks_sync_dom(page, zi)
            target = blocks_booster_target(zi.get("map") or [], kind, need)
            if not target:
                break
            r, c, gain = target
            blocks_close_buy_popup(page)
            ap.nap(0.5)
            d = _blocks_click(page, spy, zi, r, c, booster=kind)
            if d is False:
                return False
            if not d or d == BLOCKS_NO_RESPONSE:
                return zi
            owned[kind] -= 1
            ap.count("blocks_boosters", note={"color_bomb": "spalvų bomba", "bomb": "bomba", "hammer": "plaktukas"}[kind]
                                           + f" (+{gain})")
            zi = _blocks_after(d, dict(zi, lady_boosters=owned))
    return zi


def _blocks_leave(page):
    """Išeina iš baigto žaidimo į lygių žemėlapį (patvirtinant „Ar tikrai nori išeiti...“)."""
    back = page.query_selector(".event-header-back-button")
    if not back:
        return False
    blocks_close_buy_popup(page)
    ap.press(back)
    ap.nap(2)
    page.evaluate("""() => { const p = document.querySelector('#popup.react-popup');
        if (!p || !p.getClientRects().length || p.querySelector('[class*="price"]')) return;
        const msg = ((p.querySelector('#popupMessage') || {}).textContent || '');
        if (!/i.eiti/i.test(msg)) return;
        const ok = [...p.querySelectorAll('#confirm-buttons-container button')].find(b => /^ok$/i.test(b.textContent.trim()));
        if (ok) ok.click(); }""")
    return bool(ap.wait_for(page, ".blocks-zones-map-item.active", timeout=10))
