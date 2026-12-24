"""
Kalendorius (renginys „calendar“, pvz. „Kalėdinių eglučių ūkis“): 25 dienų, kasdien atsidaro vienas langelis
su prizu. Atidaroma tik tai, ką žaidimas leidžia nemokamai (kaina be deimantų ir be smaragdų). Kai kurioms
dienoms rodomas žaidimo vaizdo įrašas – paspaudus „Atsiimti“ palaukiama, kol diena atsidarys.
Kalendorius neturi atskiro puslapio – atsidaro langu iš viršutinės renginių juostos.
"""

from playwright.sync_api import Error as PlaywrightError

import autopanele as ap   # bendros roboto funkcijos ir būsena


CAL_DAY_SEL = ".days-grid .award-calendar-day"


def calendar_task(page, event_id):
    spy = ap.FmSpy(page, ops=("AwardCalendar",))
    try:
        return _calendar(page, event_id, spy)
    finally:
        spy.close()
        try:
            page.keyboard.press("Escape")
        except PlaywrightError:
            pass


def _calendar(page, event_id, spy):
    ap.open_page(page, "/welcome.php", quiet=True)
    start = len(spy.items)
    if not page.evaluate("id => { const a = document.querySelector('#event-' + id + '-notification');"
                         " if (!a) return false; a.click(); return true; }", str(event_id)):
        ap.log.info("Kalendorius: renginio mygtuko nerasta.")
        return 3600
    body = spy.wait("GetAwardCalendarData", start, timeout=15)
    try:
        info = body["data"]["awardcalendar"]["EventInfo"]
        days = info["zone_info"]["days"]
    except (TypeError, KeyError):
        ap.log.info("Kalendorius: duomenų negauta – bandysiu po valandos.")
        ap.want_html()
        return 3600
    ap.wait_for(page, CAL_DAY_SEL, timeout=10)
    credits0 = ap.fm_credits(page)
    title = info.get("title") or "Kalendorius"
    opened = []
    for d in days:
        if d.get("open") or not d.get("can_be_open"):
            continue
        price = d.get("price") or {}
        if price.get("credits") or price.get("emeralds") or price.get("dollars"):
            ap.log.info("Kalendorius: %d diena kainuoja (%s) – neatidaroma.", d["id"],
                     ", ".join(f"{v} {k}" for k, v in price.items() if v and k != "__typename"))
            continue
        video = (d.get("ads_required") or 0) > (d.get("ads_watched") or 0)  # žaidimo vaizdo įrašas – palaukiama, kol baigsis
        tile = page.evaluate_handle("""(a) => [...document.querySelectorAll(a.sel)].find(t =>
            ((t.querySelector('.day-number') || {}).textContent || '').trim() === String(a.day)) || null""",
                                    {"sel": CAL_DAY_SEL, "day": d["id"]}).as_element()
        btn = tile.query_selector(".claim-button") if tile else None
        if not btn or tile.query_selector('[class*="price"], [class*="credit"], [class*="diamond"]'):
            ap.log.info("Kalendorius: %d dienos mygtukas „Atsiimti“ nerastas arba su kaina – neatidaroma.", d["id"])
            ap.want_html()
            continue
        start = len(spy.items)
        ap.press(btn)
        r = spy.wait("AwardCalendarOpenDay", start, timeout=120 if video else 12)
        try:
            m = r["data"]["awardcalendar"]["OpenDayMutation"]
        except (TypeError, KeyError):
            ap.log.info("Kalendorius: %d dienos atsakymo negauta.", d["id"])
            continue
        credits = (m.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            ap.log.warning("Kalendorius: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
            ap.notify_problem(ap.MSG_TASK_FAILING, task="kalendorius (deimantai)", n=1)
            return 12 * 3600
        if m.get("status") != 1:
            ap.log.info("Kalendorius: %d diena neatsidarė (%s).", d["id"], m.get("message"))
            continue
        rw = (m.get("rewards") or {})
        names = [x.get("tooltip") or x.get("type_name") or x.get("name") or "?" for x in
                 (rw.get("regular") or []) + (rw.get("final") or [])]
        amounts = [f"{x.get('name') or x.get('type_name') or x.get('tooltip') or 'prizas'} {x['amount']}" for x in rw.get("regular") or [] if x.get("amount")]
        d["open"] = True
        opened.append(f"{d['id']} d.: " + ", ".join(amounts or names or ["prizas"]))
        ap.count("calendar_days", note=f"„{title}“ {d['id']} diena")
        if rw.get("final"):
            ap.count("calendar_final", note=title)
        ap.nap(2)
    if opened:
        ap.log.info("Kalendorius „%s“: atidaryta – %s.", title, "; ".join(opened))
    ap.note_board("calendar", have=sum(bool(d.get("open")) for d in days), total=len(days), width=5,
                  grid="".join("x" if d.get("open") else "." for d in days))
    soon = [int(d["time_to_free_open"]) for d in days if not d.get("open") and (d.get("time_to_free_open") or 0) > 0]
    return (min(soon) + ap.COOLDOWN_BUFFER_SEC) if soon else 6 * 3600
