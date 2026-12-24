"""
Mados mašina (machine.php): sukama, o iškritę skaičiai pažymimi lentoje
"""

import random
import time

import autopanele as ap   # bendros roboto funkcijos ir būsena


MM_MODE_TEXT = {"nemokamai": "tik nemokami sukimai", "doleriai": "nemokami ir už dolerius",
                "energija": "nemokami, už dolerius ir už arenos energiją"}
MM_ALLOWED = {"nemokamai": {"free"}, "doleriai": {"free", "dollars"}, "energija": {"free", "dollars", "energy"}}
MM_DAILY_DOLLARS = 30000         # mados mašina: ne daugiau tiek dolerių per parą sukimams (keičiama „mmlimitas <N>“; 0 – tik nemokami)
MM_MAX_SPINS = 12                # saugiklis – daugiausiai tiek sukimų per kartą
MM_ENERGY_CHANCE = 0.6           # režimuose be energijos: vienas sukimas už energiją, jei tikimybė užbaigti liniją tokia ar didesnė

# 13 linijų (kaip „Kaip žaisti“): 5 eilutės, 5 stulpeliai, 2 įstrižainės, 4 kampai. Langeliai 0–24 (eilutė*5 + stulpelis).
MM_LINES = ([[r * 5 + c for c in range(5)] for r in range(5)] + [[r * 5 + c for r in range(5)] for c in range(5)]
            + [[0, 6, 12, 18, 24], [4, 8, 12, 16, 20], [0, 4, 20, 24]])

MM_STATE_JS = """() => {
    const vis = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'
                     && getComputedStyle(e).display !== 'none';
    const holder = document.querySelector('#randomNumbersHolder');
    let nums = [];
    try { nums = JSON.parse(holder ? holder.dataset.numbers || '[]' : '[]').map(Number); } catch (x) {}
    const cells = [...document.querySelectorAll('.user-numbers > li')].map((li, i) => ({
        i, id: li.id, n: +li.dataset.number || 0,
        marked: li.classList.contains('correct-num'),
        can: li.hasAttribute('onclick'),
        active: li.classList.contains('active'),
        blink: li.classList.contains('hit-blink')}));
    const box = document.querySelector('.act-btn-holder');
    const boxCls = box ? box.className : '';
    document.querySelectorAll('[data-ap-spin]').forEach(a => a.removeAttribute('data-ap-spin'));
    const spins = [...document.querySelectorAll('.act-btn-holder a')].filter(vis).map((a, i) => {
        const cls = a.className, price = a.querySelector('.price');
        let kind;
        if (/diamond|credit/i.test(cls + a.innerHTML)) kind = 'diamonds';
        else if (/\\bmoney\\b|dollar/i.test(cls)) kind = 'dollars';
        else if (/\\benergy\\b/.test(cls)) kind = 'energy';
        else if (/btn-free/.test(cls)) kind = /\\bfree\\b/.test(boxCls) ? 'free' : 'used';
        else kind = 'unknown';
        a.setAttribute('data-ap-spin', String(i));
        return {i, kind, inactive: /\\binactive\\b/.test(cls), onclick: a.getAttribute('onclick') || '',
                price: price ? parseInt(price.textContent.replace(/[^\\d]/g, '')) || 0 : 0,
                counter: parseInt(((a.querySelector('.counter') || {}).textContent || '').trim()) || 0,
                text: (a.textContent || '').trim().replace(/\\s+/g, ' ')};
    });
    const ng = document.querySelector('.ng-holder a.new-game');
    const lines = [...document.querySelectorAll('#machineGameLines li')].map(li => li.classList.contains('current'));
    return {nums, cells, spins, boxCls, sig: holder ? holder.dataset.numbers || '' : '', lines,
            newGame: ng && vis(ng) ? {inactive: /\\binactive\\b/.test(ng.className),
                free: !ng.querySelector('.price, img[src*="diamond"], [class*="diamond"], [class*="credit"]')} : null,
            diamonds: (document.querySelector('#player-credits') || {}).textContent || ''};
}"""


def mm_cell_value(marked, cell):
    """Kiek vertas langelis: kuo daugiau jau pažymėta jo nebaigtose linijose, tuo vertingesnis (užbaigia linijas)."""
    value = 0
    for line in MM_LINES:
        if cell in line:
            have = sum(1 for x in line if x in marked)
            if have < len(line):
                value += 4 ** have
    return value


# Juokdariai žaidime yra, bet per 132 įrašytus sukimus (660 skaičių) neiškrito nė vienas. Anksčiau manyta, kad jų – 2 iš 17,
# todėl tikimybės buvo išpūstos (63 % vietoj 28 %) ir veltui leista arenos energija.
MM_ROLLS_KNOWN = 660


def mm_joker_rate():
    n, jokers = ap.state.get("mm_rolls") or (0, 0)
    return (jokers + 1) / (n + MM_ROLLS_KNOWN + 2)


def mm_note_rolls(shown):
    """Įsimena, kiek skaičių ir juokdarių iškrito – iš to skaičiuojamos tikimybės."""
    n, jokers = ap.state.get("mm_rolls") or (0, 0)
    ap.state["mm_rolls"] = [n + len(shown), jokers + sum(x < 0 for x in shown)]
    ap.save_state()


def mm_line_chance(cells, samples=3000):
    """Simuliacija: tikimybė, kad vienas sukimas užbaigs bent vieną naują liniją (stulpelyje 15 skaičių, retkarčiais juokdarys)."""
    marked0 = {c["i"] for c in cells if c["marked"]}
    nums = {c["i"]: c["n"] for c in cells if not c["marked"]}
    done0 = sum(all(x in marked0 for x in ln) for ln in MM_LINES)
    hit, joker = 0, mm_joker_rate()
    for _ in range(samples):
        marked = set(marked0)
        jokers = []
        for col in range(5):
            if random.random() < joker:
                jokers.append(random.choice((col, None)))   # sidabrinis – tik šiame stulpelyje, auksinis – bet kur
            else:
                n = col * 15 + 1 + random.randrange(15)
                marked |= {i for i, v in nums.items() if v == n and i % 5 == col}
        for j in sorted(jokers, key=lambda x: x is None):
            cand = [i for i in range(25) if i not in marked and (j is None or i % 5 == j)]
            if cand:
                marked.add(max(cand, key=lambda i: mm_cell_value(marked, i)))
        if sum(all(x in marked for x in ln) for ln in MM_LINES) > done0:
            hit += 1
    return hit / samples


def mm_pending(st):
    """Ką po sukimo reikia pažymėti: iškritę skaičiai lentoje (dar nepažymėti) ir ar iškrito juokdarių."""
    nums = [n for n in st["nums"] if n]
    hits = [c for c in st["cells"] if not c["marked"] and c["can"] and c["n"] in nums and c["n"] > 0]
    return hits, any(n < 0 for n in nums)


def mm_resolve(page, wait=12):
    """
    Po sukimo: pažymi iškritusius skaičius (privaloma, jokio pasirinkimo), o juokdariams (sidabrinis – bet kuris
    to stulpelio langelis, auksinis – bet kuris langelis) parenka langelį, kuris labiausiai artina prie linijų.
    Žaidimas langelius paruošia paspaudimui tik pasibaigus sukimo animacijai, todėl iš pradžių laukiama (iki `wait` s).
    Grąžina (pažymėta skaičių, panaudota juokdarių).
    """
    for _ in range(int(wait / 0.5)):
        st = page.evaluate(MM_STATE_JS)
        hits, joker = mm_pending(st)
        if any(c["active"] and not c["marked"] and c["can"] for c in st["cells"]):
            break  # langeliai paruošti
        if not hits and not joker:
            return 0, 0  # nėra ką žymėti
        ap.nap(0.5)
    marked_n = jokers = 0
    for _ in range(30):
        st = page.evaluate(MM_STATE_JS)
        cells = st["cells"]
        marked = {c["i"] for c in cells if c["marked"]}
        open_ = [c for c in cells if not c["marked"] and c["can"] and c["active"]]
        hits = [c for c in open_ if not c["blink"] and c["n"] in st["nums"]]
        if not open_:
            # langeliai nepažymėti kaip „active“, bet skaičius iškrito – bandoma spausti tiesiai
            hits = mm_pending(st)[0]
            if not hits:
                break
            open_ = hits
        if hits:
            c = hits[0]
        else:
            # juokdarys: renkamas vertingiausias mirksintis langelis (lygiu atveju – esantis daugiausiai linijų)
            c = max((c for c in open_ if c["blink"]) or open_,
                    key=lambda c: (mm_cell_value(marked, c["i"]), sum(c["i"] in ln for ln in MM_LINES)))
        ap.click(page, f'#{c["id"]}')
        ok = False
        for _ in range(8):  # iki 4 s laukiama, kol langelis pasižymės
            ap.nap(0.5)
            if page.evaluate(MM_STATE_JS)["cells"][c["i"]]["marked"]:
                ok = True
                break
        if not ok:
            ap.log.info("Mados mašina: langelis %s nepasižymėjo – sustojama.", c["n"] or c["id"])
            ap.want_html()
            break
        if c["blink"] and not hits:
            jokers += 1
            ap.log.info("Mados mašina: juokdarys – pažymėtas %s (%d eil., %d stulp.)", c["n"], c["i"] // 5 + 1, c["i"] % 5 + 1)
        else:
            ap.log.info("Mados mašina: pažymėtas %s", c["n"])
        marked_n += 1
        ap.count("mm_marked", quiet=True)
        ap.random_delay()
    return marked_n, jokers


def mm_wait_ready(page, timeout=12):
    """Palaukia, kol sukimo mygtukai vėl aktyvūs (animacija ir pasirinkimai baigti)."""
    for _ in range(int(timeout / 0.5)):
        st = page.evaluate(MM_STATE_JS)
        if not any(c["active"] and not c["marked"] for c in st["cells"]) and not all(x["inactive"] for x in st["spins"]):
            return st
        ap.nap(0.5)
    return page.evaluate(MM_STATE_JS)


def mm_spent_today():
    st = ap.state.get("mm_spent")
    return st["n"] if isinstance(st, dict) and st.get("day") == ap.game_day() else 0


def mm_daily_limit():
    v = ap.state.get("mm_daily_dollars", MM_DAILY_DOLLARS)
    return v if isinstance(v, int) and v >= 0 else MM_DAILY_DOLLARS


def mm_add_spent(n):
    ap.state["mm_spent"] = {"day": ap.game_day(), "n": mm_spent_today() + int(n)}
    ap.save_state()


def fashion_machine_task(page):
    """
    Mados mašina: suka (pagal nustatymą „mm“: nemokamai / + doleriai / + arenos energija), pažymi iškritusius skaičius,
    juokdariams parenka geriausią langelį linijoms. Deimantų sukimų ir mokamos naujos lentos niekada nespaudžia;
    jei deimantų sumažėtų – užduotis išjungiama ir pranešama.
    """
    mode = ap.state.get("mm_mode", "nemokamai")
    allowed = MM_ALLOWED.get(mode, {"free"})
    ap.open_page(page, "/machine.php", quiet=True)
    if not ap.wait_for(page, ".act-btn-holder, #randomNumbersHolder", timeout=15):
        ap.log.info("Mados mašinos puslapis nepasirodė – bandysiu po valandos.")
        ap.want_html()
        return 3600
    st = page.evaluate(MM_STATE_JS)
    start_diamonds = ap.parse_int(st["diamonds"])
    lines_before = sum(st["lines"])
    marked, jokers = mm_resolve(page)  # gal liko nepažymėtų po ankstesnio sukimo
    spins = spent = 0
    dead = set()
    bonus_used = False
    for _ in range(MM_MAX_SPINS + 3):
        if spins >= MM_MAX_SPINS:
            break
        st = mm_wait_ready(page)
        usable = [x for x in st["spins"] if x["kind"] in allowed and not x["inactive"] and x["onclick"] not in dead]
        room = mm_daily_limit() - mm_spent_today()
        capped = [x for x in usable if x["kind"] == "dollars" and (not x["price"] or x["price"] > room)]
        if capped:
            usable = [x for x in usable if x not in capped]
            if not ap.state.get("mm_cap_logged") == ap.game_day():
                ap.state["mm_cap_logged"] = ap.game_day()
                ap.log.info("Mados mašina: dienos dolerių riba (%s/%s) – mokami sukimai šiandien nespaudžiami.",
                         ap.fmt(mm_spent_today()), ap.fmt(mm_daily_limit()))
        unknown = [x for x in st["spins"] if x["kind"] == "unknown"]
        if unknown and not ap.state.get("mm_unknown_seen"):
            ap.state["mm_unknown_seen"] = True
            ap.log.warning("Mados mašina: neatpažintas mygtukas „%s“ – nespaudžiamas.", unknown[0]["text"] or unknown[0]["onclick"])
        if not usable and mode != "energija" and not bonus_used:
            # vienas sukimas už energiją, jei labai tikėtina užbaigti liniją
            energy = [x for x in st["spins"] if x["kind"] == "energy" and not x["inactive"] and x["counter"] > 0
                      and x["onclick"] not in dead]
            if energy:
                bonus_used = True
                chance = mm_line_chance(st["cells"])
                if chance >= MM_ENERGY_CHANCE:
                    ap.log.info("Mados mašina: tikimybė užbaigti liniją %d%% – sukama už energiją.", round(chance * 100))
                    usable = energy
                elif chance >= 0.3:
                    ap.log.info("Mados mašina: tikimybė užbaigti liniją %d%% – per maža energijai (reikia %d%%).",
                             round(chance * 100), round(MM_ENERGY_CHANCE * 100))
        if not usable:
            break
        order = {"free": 0, "dollars": 1, "energy": 2}
        btn = min(usable, key=lambda x: order.get(x["kind"], 9))
        before = st["sig"]
        ap.click(page, f'[data-ap-spin="{btn["i"]}"]')
        new = None
        for _ in range(24):  # iki 12 s laukiama naujų skaičių
            ap.nap(0.5)
            new = page.evaluate(MM_STATE_JS)
            if new["sig"] != before:
                break
        if not new or new["sig"] == before:
            ap.log.info("Mados mašina: „%s“ nieko nedavė – bandomas kitas sukimo būdas.", btn["text"] or btn["kind"])
            dead.add(btn["onclick"])
            continue
        ap.nap(3)  # sukimo animacija
        now_d = ap.parse_int(page.evaluate(MM_STATE_JS)["diamonds"])
        if start_diamonds is not None and now_d is not None and now_d < start_diamonds:
            mm_diamond_alarm(start_diamonds, now_d)
            return 12 * 3600
        spins += 1
        if btn["kind"] == "dollars" and btn["price"]:
            spent += btn["price"]
            mm_add_spent(btn["price"])
            ap.count("mm_dollars", btn["price"], quiet=True)
        shown = [n for n in new["nums"] if n]
        mm_note_rolls(shown)
        ap.count("mm_spins", note=f'{ {"free": "nemokamas", "dollars": "už dolerius", "energy": "už energiją"}[btn["kind"]] }: '
                               + ", ".join("sidabrinis juokdarys" if n == -1 else "auksinis juokdarys" if n == -2 else str(n)
                                           for n in shown))
        m, j = mm_resolve(page)
        marked += m
        jokers += j
        ap.random_delay()
    # patikrinimas po perkrovimo: deimantai neturi būti sumažėję
    ap.open_page(page, "/machine.php", quiet=True)
    m, j = mm_resolve(page, wait=4)  # po perkrovimo gal liko nepažymėtų
    marked += m
    jokers += j
    end = page.evaluate(MM_STATE_JS)
    end_d = ap.parse_int(end["diamonds"])
    if start_diamonds is not None and end_d is not None and end_d < start_diamonds:
        mm_diamond_alarm(start_diamonds, end_d)
        return 12 * 3600
    lines_now = sum(end["lines"])
    if lines_now > lines_before:
        ap.count("mm_lines", lines_now - lines_before)
    left, fresh = sum(1 for c in end["cells"] if not c["marked"]), False
    ng = end["newGame"]
    # nauja lenta – tik nemokama ir tik kai nemokami (ir, jei leista, doleriniai) sukimai išnaudoti
    spins_left = [x for x in end["spins"] if x["kind"] == "free" or (x["kind"] == "dollars" and "dollars" in allowed
                                                                      and x["counter"] > 0)]
    if ng and ng["free"] and not ng["inactive"] and not spins_left:
        old = [c["n"] for c in end["cells"]]
        ap.log.info("Mados mašina: sukimai išnaudoti, nauja lenta nemokama – pradedama.")
        ap.click(page, ".ng-holder a.new-game")
        changed = confirmed = False
        for _ in range(16):  # iki 8 s: galimas patvirtinimas („Ar tikrai…?“ → Ok) ir naujos lentos laukimas
            ap.nap(0.5)
            if not confirmed and (page.evaluate(ap.SOL_NEWGAME_CONFIRM_JS) or page.evaluate(ap.CARD_CONFIRM_JS)):
                confirmed = True
                ap.click(page, "[data-ap-confirm]")
            if [c["n"] for c in page.evaluate(MM_STATE_JS)["cells"]] != old:
                changed = True
                break
        if changed:
            ap.count("mm_boards")
            fresh = True
        else:
            ap.log.warning("Mados mašina: nauja lenta neprasidėjo.")
    board = page.evaluate(MM_STATE_JS) if fresh else end
    ap.note_board("mados_masina", width=5, grid="".join("x" if c["marked"] else "." for c in board["cells"]),
                  have=sum(board["lines"]), total=len(MM_LINES))
    ap.log.info("Mados mašina: sukimų %d%s, pažymėta %d (juokdarių %d), linijų %d/13, nepažymėtų langelių %d (%s).",
             spins, f" (išleista ${ap.fmt(spent)})" if spent else "", marked, jokers, lines_now, left,
             MM_MODE_TEXT.get(mode, mode))
    if fresh:
        return 90   # sukimai gaunami su nauja lenta – sukama iš karto (anksčiau laukta 4 val., ir išjungus kompiuterį jie dingdavo)
    # nemokami sukimai greičiausiai atsinaujina kartą per parą – grįžtama po paros pradžios (bet ne vėliau nei po 4 val.)
    return max(60, min(ap.next_reset_ts() - time.time(), 4 * 3600))


def mm_diamond_alarm(before, after):
    """Saugiklis: jei po sukimo sumažėjo deimantų – užduotis išjungiama ir pranešama."""
    if "mados_masina" in ap.ctl.enabled:
        ap.ctl.enabled.remove("mados_masina")
        ap.state["enabled"] = list(ap.ctl.enabled)
        ap.save_state()
    msg = (f"Mados mašina: deimantų sumažėjo ({before} → {after})! Užduotis išjungta – "
           "patikrink, kas nutiko, ir atsiųsk aplanko „klaidos“ failą.")
    ap.log.warning(msg)
    ap.want_html()
    ap.notify("⚠️ " + msg, ping=True)
