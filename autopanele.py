"""
AutoPanele by J — žaidimo robotas (versija 5.0).
Paleidimas: python autopanele.py   (komandos – „?“)

Paruošimas (vieną kartą):
    pip install playwright
    playwright install chromium

Prisijungimas:
    Pirmą kartą robotas paprašys el. pašto ir slaptažodžio ir (jei sutiksi) išsaugos juos
    faile autopanele-prisijungimas.json. Toliau jis jungiasi pats – ir paleidžiant,
    ir kai sesija baigiasi (ladypopular.com/?session_expired=true).
    Pakeisti duomenis: ištrink tą failą ir paleisk iš naujo.

Užduotys įjungiamos / išjungiamos komanda „u“, visos komandos – „?“ (paaiškinimai – instrukcijoje).
Failai: autopanele-busena.json (būsena ir nustatymai), autopanele-statistika.json, autopanele-dienos.csv.
"""

import argparse
import getpass
import json
import csv
import logging
import os
import random
import re
import sys
import threading
import math
import time
from datetime import date, datetime, timedelta
from logging.handlers import RotatingFileHandler
from pathlib import Path
import urllib.request
import queue
from collections import Counter, deque
import functools
import itertools
from urllib.parse import urlparse



# Aplankas su duomenų failais: „duomenys“ šalia AutoPanele.exe (ir kai paleidžiama iš aplanko „kodas“)
from autopanele_keliai import DATA_DIR as APP_DIR  # noqa: E402


def load_local_env(path=APP_DIR / ".env"):
    """Neprivalomas .env šalia failo (KEY=reikšmė). Nereikia jokio papildomo paketo; jau nustatyti kintamieji nekeičiami."""
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_local_env()

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright


# ===== Embedded Drama Club private task feed =====
"""Private, task-level AutoPanelė telemetry for Discord Drama Club.

One report per completed task scheduler pass, never one per click. Uses the game
script's existing authenticated webhook and exact per-player username. Only
verified counter differences are reported. This module has no credentials.
"""


# Inlined task reporting, formerly drama_task_feed.py

# Underlying game counters, not invented prose. These are used only in #bot.
LABELS = {
    'fm_figures': 'Mados žurnalo figūros (drabužiai)', 'fm_zone_done': 'Užbaigtos mados žurnalo zonos',
    'fm_stars': 'Mados žurnalo žvaigždės', 'fm_opened': 'Mados žurnalo langeliai',
    'arena': 'Arenos dvikovos', 'arena_wins': 'Arenos pergalės', 'arena_losses': 'Arenos pralaimėjimai',
    'bp_judge': 'BP vertinimai', 'bp_compete': 'BP dalyvavimai', 'bp_wins': 'BP pergalės',
    'quests': 'Dienos užduočių prizai', 'quests_auto': 'Atliktos dienos užduotys',
    'achievements': 'Pasiekimų prizai', 'season_claims': 'Sezono prizai', 'season_items': 'Sezono daiktai',
    'apartment': 'Buto pajamos paimtos', 'pets': 'Žaidimai su augintiniu',
    'kisses': 'Bučiniai', 'bf_calls': 'Skambučiai vaikinui', 'car_bonus': 'Mašinos priedai',
    'ladygram': 'Ladygram įvertinimai', 'judge_friend': 'BP balsai už drauges',
    'judge_lt': 'BP balsai už lietuves', 'judge_random': 'Kiti BP balsai',
    'wheel_spins': 'Dienos rato sukimai', 'seven_day': 'Savaitės atlygiai',
    'grid_opened': 'Renginio langeliai', 'grid_found': 'Rasti daiktai',
    'map_opened': 'Žemėlapio langeliai', 'map_found': 'Rasti daiktai žemėlapyje',
    'map_zones': 'Užbaigtos žemėlapio zonos', 'teleport_trips': 'Teleportacijos',
    'daily_chests': 'Dienos skrynios', 'gifts_bought': 'Nupirktos dovanos', 'gifts_opened': 'Atidarytos dovanos',
    'flashbacks': 'Pasirinkti kartojami renginiai', 'earn_cupcakes': 'Gauti keksiukai',
    'sol_cards': 'Soliterio kortos', 'sol_draws': 'Soliterio traukimai',
    'sol_gifts': 'Soliterio dovanos', 'sol_games': 'Nauji soliterio žaidimai',
    'mm_spins': 'Mados mašinos sukimai', 'mm_lines': 'Užbaigtos mados mašinos linijos',
    'cards_opened': 'Atverstos laimingosios kortos', 'cards_items': 'Laimėti drabužiai',
    'fp_spent': 'Išleisti mados taškai', 'fp_gained': 'Gauti mados taškai',
    'earn_dollars': 'Gauti doleriai', 'earn_emerald': 'Gauti smaragdai',
    'earn_exp': 'Gauti taškai', 'earn_keys': 'Gauti raktai', 'earn_diamonds': 'Gauti deimantai',
    'pets_spent': 'Augintiniams išleisti doleriai',
    'mm_dollars': 'Mados mašinai išleisti doleriai',
    'cards_dollars': 'Kortoms išleisti doleriai',
    'map_emeralds': 'Žemėlapiui išleisti smaragdai',
    'dice_emeralds': 'Kauliukams išleisti smaragdai', 'dice_combos': 'Kauliukų kombinacijos',
    'dice_games': 'Kauliukų žaidimai', 'dice_zones': 'Užbaigtos kauliukų zonos',
    'blocks_items': 'Langelių daiktai', 'blocks_levels': 'Baigti langelių lygiai',
    'slot_emeralds': 'Lošimų automatui išleisti smaragdai', 'slot_spins': 'Lošimų automato sukimai',
    'slot_coins': 'Lošimų automato monetos', 'slot_items': 'Lošimų automato daiktai', 'slot_zones': 'Lošimų automato zonos',
    'board_emeralds': 'Lentelei išleisti smaragdai', 'board_squares': 'Lentelės dėžutės',
    'board_items': 'Lentelės daiktai', 'board_zones': 'Lentelės zonos',
    'memory_emeralds': 'Atminties žaidimui išleisti smaragdai', 'memory_pairs': 'Atminties žaidimo poros',
    'memory_items': 'Atminties žaidimo prizai', 'memory_zones': 'Atminties žaidimo zonos',
    'calendar_days': 'Kalendoriaus dienos', 'calendar_final': 'Kalendoriaus finalinis prizas',
    'boost_used': 'Panaudoti populiarumo priedai', 'boost_bought': 'Nupirkti populiarumo priedai',
    'boost_dollars': 'Populiarumo priedams išleisti doleriai',
    'grid_emeralds': 'Renginiui išleisti smaragdai',
    'sol_emeralds': 'Soliteriui išleisti smaragdai',
    'bf_call_emeralds': 'Skambučiams išleisti smaragdai',
    'clicks': 'Paspaudimai', 'pages': 'Atidaryti puslapiai',
}
# These are important enough to show before bookkeeping counts.
HIGH_SIGNAL = ('arena_wins', 'arena_losses', 'arena', 'bp_wins', 'bp_compete',
               'achievements', 'map_zones', 'quests', 'season_claims', 'wheel_spins',
               'earn_dollars', 'earn_emerald', 'earn_exp', 'earn_keys', 'earn_diamonds',
               'apartment', 'kisses', 'sol_gifts', 'cards_items', 'fp_spent',
               'daily_chests', 'gifts_opened', 'gifts_bought', 'flashbacks', 'fm_figures', 'fm_zone_done', 'dice_combos', 'dice_zones')
# Clicks and loaded pages are bookkeeping, not standalone interesting activities.
NOISE_ONLY = {'clicks', 'pages', 'rounds', 'energy_wasted_arena', 'energy_wasted_bp',
              'arena_boost', 'arena_boost_wins', 'arena_noboost', 'arena_noboost_wins'}


def counter_changes(before, after):
    """Return positive measured deltas for known counters; never invent task outcomes."""
    out = {}
    if not isinstance(before, dict) or not isinstance(after, dict):
        return out
    for key in LABELS:
        a, b = before.get(key, 0), after.get(key, 0)
        if type(a) not in (int, float) or type(b) not in (int, float):
            continue
        diff = round(b - a, 2)
        if 0 < diff <= 1_000_000_000:
            out[key] = diff
    return out


def is_substantive(changes):
    return any(k not in NOISE_ONLY for k in changes)


def format_report(task, status, changes):
    title = {'worked': '✅ Atlikta', 'failed': '⚠️ Nepavyko', 'checked': '🔎 Patikrinta'}[status]
    if changes:
        order = list(HIGH_SIGNAL) + [k for k in LABELS if k not in HIGH_SIGNAL]
        chunks = [f'{LABELS[k]} +{changes[k]:g}' for k in order if k in changes and k not in NOISE_ONLY]
        if not chunks:
            chunks = ['tik techniniai veiksmai']
        description = ', '.join(chunks)
        if len(description) > 1450:
            description = description[:1446] + '…'
        return f'📡 {title}: **{task}**\n{description}'
    return f'📡 {title}: **{task}** · pokyčių neužfiksuota.'


class TaskFeed:
    """Serialized background sender; does not delay gameplay or block its main thread."""

    def __init__(self, notify, env=None, clock=None, sleeper=None):
        self.notify = notify
        self.env = env if env is not None else os.environ
        self.clock = clock or time.time
        self.sleeper = sleeper or time.sleep
        self.mode = self.env.get('AUTOPANELE_TASK_FEED', 'all').strip().lower()
        if self.mode not in ('off', 'actions', 'all'):
            raise ValueError('AUTOPANELE_TASK_FEED must be off, actions or all')
        self.quiet_seconds = max(60, int(self.env.get('AUTOPANELE_TASK_FEED_IDLE_MIN', '120')) * 60)
        self.max_per_hour = max(1, min(300, int(self.env.get('AUTOPANELE_TASK_FEED_MAX_PER_HOUR', '90'))))
        self.last_quiet = {}
        self.accepted = deque()
        self.q = queue.Queue(maxsize=256)
        self._thread = None
        self._lock = threading.RLock()
        self.skipped = 0

    def report(self, *, task, before, after, game_day, success=True, failed=False, daily=None):
        if self.mode == 'off':
            return False
        changed = counter_changes(before, after)
        substantive = is_substantive(changed)
        status = 'failed' if failed or not success else 'worked' if substantive else 'checked'
        if self.mode == 'actions' and status == 'checked':
            return False
        now = self.clock()
        with self._lock:
            while self.accepted and self.accepted[0] <= now - 3600:
                self.accepted.popleft()
            if len(self.accepted) >= self.max_per_hour:
                self.skipped += 1
                return False
            if status == 'checked' and now - self.last_quiet.get(task, -1e20) < self.quiet_seconds:
                return False
            facts = {'task': str(task)[:40], 'status': status, 'day': str(game_day)[:10],
                     'changes': dict(changed)}
            # Current *daily totals*, not this task's deltas: required for accurate
            # SuperPanelė Times "today's arena" wording in existing 4.0.
            if task == 'dvikovos' and isinstance(daily, dict):
                fights, wins = daily.get('arena'), daily.get('arena_wins')
                if type(fights) in (int, float) and type(wins) in (int, float) and 0 <= wins <= fights:
                    facts.update(fights=int(fights), wins=int(wins))
            try:
                self.q.put_nowait((format_report(task, status, changed), facts))
            except queue.Full:
                self.skipped += 1
                return False
            self.accepted.append(now)
            if status == 'checked':
                self.last_quiet[task] = now
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._worker, daemon=True, name='drama-task-feed')
                self._thread.start()
            return True

    def _worker(self):
        while True:
            # Keep the empty-check and worker shutdown atomic with report().
            # Otherwise a newly queued final report could be left without a worker.
            with self._lock:
                try:
                    message, facts = self.q.get_nowait()
                except queue.Empty:
                    self._thread = None
                    return
            try:
                self.notify(message, wait=True, event='task', facts=facts)
            except Exception:
                # The game script's existing notify() logs network failures.
                pass
            finally:
                self.q.task_done()
            self.sleeper(1.3)  # pace requests from the shared Discord source webhook

    def flush(self, timeout=15):
        """Use at --once exit to allow queued source events to reach Discord."""
        end = self.clock() + timeout
        while self.q.unfinished_tasks and self.clock() < end:
            self.sleeper(.1)
        return self.q.unfinished_tasks == 0

# ===== End embedded private task feed =====

# ----------------------------------------------------------------------------
# Nustatymai – keisk drąsiai
# ----------------------------------------------------------------------------
VERSION = "5.3"                   # didinti, kai siunčiama nauja versija

BASE_URL = "https://v3.g.superpanele.draugas.lt"
LOGIN_URL = "https://superpanele.draugas.lt/"   # čia jungiamasi prie paskyros
# Laikas: robotas nebeina ratais – kiekviena užduotis turi savo „kitą kartą“
ENERGY_CHECK_MIN = 30            # kas kiek minučių tyliai tikrinti arenos / BP energiją
ENERGY_POINT_MIN = 15            # energija atsistato po 1 kas 15 min.
BP_JUDGE_COST = 2                # vienas BP vertinimas kainuoja 2 energijos
BP_PASS_CHECK_MIN = 120          # BP leidimus tikrinti bent kas tiek, net jei energijos nėra
HEADER_MAX_AGE = 20 * 60          # užduočių / sezono / mados taškų ženkliukai: tikti viršaus info iš bet kurio puslapio, jei ne senesnė
CLOSING_TASKS = ["dvikovos", "konkursas"]  # q: prieš išeinant dar kartą atliekamos šios užduotys (energija neprapuola)
CLOSING_MAX_MIN = 6              # ...bet ne ilgiau nei tiek minučių, paskui išeinama bet kokiu atveju
ENERGY_MAX_WAIT_MIN = 60         # arena ir BP: ateiti ne rečiau nei kas tiek minučių – kad prizų energijai liktų vietos
ENERGY_GAP = 2                   # arena ir BP: ateiti, kai energijos bus maks. − tiek (jei tai anksčiau nei ENERGY_MAX_WAIT_MIN)
ENERGY_WATCH_SHARE = 0.75        # jei viršuje matoma energijos ≥ 75 % maks. (pvz. gauta prizų) – arena / BP iškart
                                 # (maks. be priedo 10 → nuo 8; su priedu 20 → nuo 15)
ENERGY_REWARD_TASKS = {"sezonas", "kortos", "dienos_prizai", "prizai", "dienos_uzduotys"}  # po jų energija perskaitoma
ACHIEVEMENTS_CHECK_H = 24        # pasiekimai: kas tiek valandų tikrinti, ar yra atsiimamų prizų (jie atsiranda retai)
APARTMENT_COLLECT_H = 22         # butas kaupia pajamas iki 24 val. – surinkti kas tiek valandų (tiek pat dolerių, mažiau apsilankymų)
BP_PRIZES_FALLBACK_H = 12        # konkurso prizai atsiranda tik po dalyvavimo; be jo tikrinti tik kas tiek valandų
COOLDOWN_BUFFER_SEC = 60         # pasibaigus laikmačiui, palaukti dar tiek
ERROR_RETRY_MIN = 10             # jei užduotis nepavyko dėl klaidos
TASK_INTERVAL_MIN = {            # kas kiek minučių tikrinti, kai laikmačio perskaityti nepavyksta
    "dvikovos": ENERGY_CHECK_MIN, "konkursas": ENERGY_CHECK_MIN, "prizai": BP_PRIZES_FALLBACK_H * 60,
    "dienos_uzduotys": 30, "sezonas": 60, "renginys": 30, "mados_masina": 60, "mados_taskai": 60, "kortos": 120,
    "augintiniai": 60, "vaikinas": 60, "butas": APARTMENT_COLLECT_H * 60, "klubo_sou": 60, "masina": 60,
    "priedai": 60,
}
TASK_JITTER_SEC = (30, 240)      # kiekviena užduotis atidedama atsitiktinai 0,5–4 min. po jos laiko
DELAY_MIN, DELAY_MAX = 0.5, 5.0  # atsitiktinė pauzė tarp veiksmų (sekundėmis)
ELEMENT_TIMEOUT = 30             # kiek laukti puslapio elemento (sekundėmis)

BP_ENERGY_KEEP = 1               # vertinti, kol BP energija > šio skaičiaus (0 – išnaudoti visą)
BP_PASS_START = 80               # pradėti dalyvauti, kai leidimų yra tiek ar daugiau (maks. 99 – virš jo prarandama)
BP_PASS_KEEP = 60                # ...ir dalyvauti, kol leidimų liks tiek
BP_PASS_FULL = 95                # vertinant: kiekvienas balsas duoda +2 leidimus – pasiekus tiek, pirma dalyvaujama
DUEL_SEARCH_QUIET = 20           # „Ieškoma dvikova“ turi būti dingusi tiek sekundžių
DUEL_SEARCH_MAX_WAIT = 10 * 60   # ilgiausiai tiek laukti, kol ji dings (sekundėmis)
FINAL_IMAGE_MAX_WAIT = 2 * 60    # ilgiausiai tiek ieškoti nuotraukos paspaudimui (sekundėmis)

LADYGRAM_STAR = 3                # kurią žvaigždutę spausti (star-3 – aukščiausias įvertinimas)

# BP vertinimas: pirmiausia balsuojama už drauges, tada už lietuves (LT serveris), kitaip – atsitiktinai.
# Draugių ID robotas išsiaiškina pats per Ladygram; jei nepavyktų, galima įrašyti ranka: {"465116": "Rosemarie"}
FRIEND_IDS = {}

# Kasdienės užduotys atliekamos kartą per žaidimo parą, kuri prasideda DAILY_RESET (šio kompiuterio laiku).
# Kas jau atlikta, saugoma faile autopanele-busena.json.
DAILY_TASKS = {"ladygram", "dienos_prizai"}
DAILY_RESET = (1, 1)             # 01:01
DAILY_MAX_TRIES = 3              # jei nepavyksta – tiek bandymų per parą, paskui laukiama kitos

# Renginiai (išjungta pagal nutylėjimą; įjungiama komanda „u renginys“). Kuris renginys vyksta ir jo adresas
# nustatomi automatiškai pagal viršutinę renginių juostą.
GRID_EVENT_PATH = "/events/teleport.php?event_id=565"   # teleportacijos renginio puslapis (atnaujinamas automatiškai)
GRID_MAX_PRICE = 1               # mokėti ne daugiau tiek smaragdų už langelį
GRID_MAX_PER_ROUND = 5           # ne daugiau tiek langelių per vieną kartą
TELEPORT_ZONE = "lygiai"         # kur keliauti: "lygiai" – mažiausiai surinkta zona (joje daugiausia dar nerastų daiktų), "pirma" – pirma nesurinkta
TELEPORT_TRAVEL_AFTER = 0        # nemokamai keliauti tik po tiek valandos (kad 8 val. zonoje būtų, kai kompiuteris įjungtas)
MAP_DAILY_EMERALDS = 300         # žemėlapis: ne daugiau tiek smaragdų per parą (keičiama komanda „zemelapis <N>“; 0 – nežaisti)
MAP_MAX_PRICE = 2                # žemėlapis: langelis – ne brangiau nei tiek smaragdų (be bandymų kaina būna deimantais – tada nespaudžiama)
MAP_TRY_SEC = 600                # žemėlapis: bandymas atsistato kas 10 min. (daugiausiai 5)
SOL_MAX_STEPS = 150              # soliteris: saugiklis – daugiausiai tiek veiksmų per kartą
SOL_FREE_DRAW_MIN = 15           # soliteris: nemokamas traukimas kas tiek minučių
SOL_DRAW_MAX_PRICE = 2           # soliteris: mokamas traukimas – ne brangiau nei tiek smaragdų
GIFTS_DAILY_EMERALDS = 200       # dovanos: ne daugiau tiek smaragdų per parą dovanoms pirkti / atidaryti (keičiama „dovanos <N>“; 0 – nepirkti)
EMERALD_RESERVE = 500           # bendras smaragdų rezervas: renginiai ir skambučiai neišleidžia žemiau šios ribos („rezervas <N>“)
GIFTS_KEEP_EMERALDS = 300        # dovanos: pirkti tik jei po pirkimo liks bent tiek smaragdų
GIFTS_LAST_HOURS = 6             # dovanos: paskutinėmis renginio valandomis likusius keksiukus išleisti mažesnei dovanai
FLASHBACK_PLAYABLE = ("teleport", "map", "solitaire", "gifts", "fashion_magazine", "dice", "blocks", "slot", "board", "memory")  # kartojami renginiai, kuriuos robotas moka žaisti
SOL_DAILY_EMERALDS = 300         # soliteris: saugiklis – ne daugiau tiek smaragdų per parą (traukimai + papildomos kortos)
SOL_SEARCH_LIMIT = 20000        # soliteris: saugiklis – daugiausiai tiek padėčių perrenkama vienam ėjimui (kad nepakibtų)
SOL_ROLLOUTS = 300               # soliteris: kiek kartų simuliuoti, vertinant papildomų kortų pirkimą
CARDS_NIGHT_END = 9               # laimingosios kortos: naktį (iki tiek val.) tikrinti kas 2 val., dieną – laukti vidurnakčio
CARDS_MAX_PER_VISIT = 20         # saugiklis: daugiausiai tiek kortų per vieną kartą
BF_CALL_EMERALDS_PER_DAY = 0     # vaikinas: numatyta – neskambinti; keičiama komanda „vaikinas <smaragdų per parą>“ (10 = 1 širdelė)
BF_CALL_MIN_EMERALDS = 500       # ...ir skambinti tik tada, kai smaragdų yra bent tiek (kitaip žaidimas siūlytų trūkstamus deimantais)
CAR_AUTO_ACTIVATE = True         # mašinos priedą (Pasitikėjimas +40 %, Ištikimybė +10 %, 3 val.) aktyvuoti pačiam
CAR_BANK_ARENA = True            # ...ir prieš tai susitaupyti arenos energijos, kad priedo metu būtų daugiau kovų
CAR_READY_CHECK_MIN = 180        # kai mašinos priedas paruoštas – kas tiek tikrinti (ir priminti terminale)
TASK_FAIL_ALERT = 3              # Discord: pažymėti, kai ta pati užduotis nepavyksta tiek kartų iš eilės
STUCK_ALERT_HOURS = 6            # Discord: pažymėti, kai tiek valandų nėra nei taškų, nei išleistos energijos

STALL_LIMIT = 5                  # kiek paspaudimų iš eilės be pokyčio, kol perkraunama / nutraukiama
MAX_CLICKS = 300                 # saugiklis – daugiausiai paspaudimų viename cikle

# Selektoriai
SEL_ARENA_ENERGY = ".energy-arena-value"
SEL_CHALLENGE = "#challengeLady"
SEL_BP_ENERGY = ".energy-bp-value"
SEL_JUDGE = "#judgeButton"
SEL_JUDGE_PROMPT = ".judge-bottom"
JUDGE_PROMPT_TEXT = "Kurios stilius geresnis"
SEL_RIGHT_IMAGE = "div[style*='600px; height: 800px'] img"
SEL_BP_PASS = ".bp-pass-amount"
SEL_COMPETE = "#competeInDuel"
SEL_SEARCHING_DUEL = "[data-tag='searching_duel_to_judge']"
SEARCHING_DUEL_TEXT = "Ieškoma dvikova"
SEL_APARTMENT_INCOME = "#apartment-income-amount"
SEL_GUILD_COOLDOWN = "#showCooldownTimer"
SEL_GUILD_BUTTON = "[shape='poly'], [shape='circle']"
SEL_ARENA_REWARDS = "#rewardItems"
SEL_ARENA_AWARD = "#rewardItems .award-element"
SEL_BP_REWARDS_OPEN = "#open-duels-list-btn"
SEL_BP_UNCLAIMED = "#unclaimed-rewards-indicator"
SEL_BP_CLAIM_ALL = "#claim-all-bp-rewards"
SEL_PET_NEXT = "button.scroll-control-next[onclick*='PetsController.nextPage']"
SEL_LOGIN_OPEN = "#login-btn"
SEL_LOGIN_POPUP = "#login"
SEL_LOGIN_USER = "#login-username-field"
SEL_LOGIN_PASS = "#login input[name='pass']"
SEL_LOGIN_REMEMBER = "#remember_me"
SEL_LOGIN_SUBMIT = "#loginSubmit"
SEL_LOGIN_ERROR = "#wrongInfoLogin"
SEL_KISS_BUTTON = "button[onclick*='kissBoyfriend']"
SEL_CALL_BUTTON = ".action-wrapper.call button[onclick*='callBoyfriend']"
SEL_ACH_OPEN = "button[data-perm='achievements_reward']"
SEL_ACH_CLAIM = "article.single-achievement:not(.dummy-achievement-tile) button.achievement-action-button:not(.btn-disabled)"
ACH_GROUPS = ["main", "items", "limited", "social"]
SEL_KISS_TIMER_BOX = ".action-timer-kiss-js"
SEL_KISS_TIMER = ".action-timer-kiss-js .timer"
KISS_BUTTON_TEXT = "Nemokamai"   # spaudžiamas tik nemokamas bučinys
SEL_LG_MY_PROFILE = ".menu-item .profile-avatar-border"
SEL_FOLLOWING = ".following"
SEL_FOLLOWING_COUNT = ".following .count"
SEL_LG_NAMES = ".lg-socials-list .lg-lady-card .name"
SEL_DAILY_BTN = "button[data-perm='rewards_daily']"
SEL_DAILY_INDICATOR = "button[data-perm='rewards_daily'] .claim-rewards-indicator"
SEL_TAB_WHEEL = ".tab-js[data-tab='daily-wheel']"
SEL_TAB_SEVEN_DAY = ".tab-js[data-tab='seven-day']"
SEL_WHEEL_SPIN = "#claimReward"
SEL_WHEEL_FREE_TEXT = "#free-daily-wheel-spin-text"
SEL_WHEEL_EXTRA_TEXT = "#extra-daily-wheel-spin-text"
SEL_WHEEL_DONE = "#closeReward"
SEL_WHEEL_REWARD = "#wheelRewardWrapper"
SEL_SEVEN_DAY_COLLECT = "#collect-seven-day-reward"
SEL_QUESTS_BTN = "button[data-perm='daily_quests']"
SEL_QUEST_BOX = "li.fs-daily-task-box"
SEL_QUEST_CLAIM = "li.fs-daily-task-box.unclaimed .claim-btn"
SEL_SEASON_BTN = "button[data-perm='fashion_seasons']"
SEL_SEASON_REWARD = ".fashion-season-rewards-container .thumbnail-container-js"
SEL_TP_ZONE = ".teleport-zones-list-item"
SEL_FP_OPEN = "#open-popularity-popup"
SEL_FP_SPEND_ALL = "#distribute-all-fp-js"
FP_MIN_SPEND = 100               # kol patobulinimo kaina dar nežinoma (robotas ją sužino pats)
# Mados taškų skirstymas: "sim" – „Išleisk viską“ (žaidimas paskirsto pats), "asim" – tik į pasirinktus status
# (komanda „mados_taskai“). Statai: style – Elegancija, creativity – Kūrybiškumas, devotion – Pasitikėjimas,
# beauty – Gracija, generosity – Malonė (Ištikimybė kyla tik iš augintinių ir klubo).
FP_STATS = {"elegancija": "style", "kurybiskumas": "creativity", "pasitikejimas": "devotion",
            "gracija": "beauty", "malone": "generosity"}
FP_STAT_NAMES = {v: k.capitalize() for k, v in FP_STATS.items()}
FP_STAT_NAMES.update({"devotion": "Pasitikėjimas", "generosity": "Malonė", "creativity": "Kūrybiškumas"})
FP_ASYM_DEFAULT = ["generosity", "beauty", "devotion"]   # Malonė, Gracija, Pasitikėjimas
FP_MAX_CLICKS = 60               # saugiklis – daugiausiai tiek patobulinimų per kartą
KEEP_AWAKE_MAX_IDLE_HOURS = 12   # neleisti kompiuteriui užmigti, nebent jis nenaudotas ilgiau nei tiek valandų
SEL_GRID_PRICE = ".square-price-tag"
SEL_GRID_SQUARE = ".zone-grid .inside .square"
SEL_STAR = f".star.star-{LADYGRAM_STAR}"
SEL_CAR_BONUS = "#bonusCar"
SEL_CAR_STATS = ".car-stats"

HERE = APP_DIR
STATE_FILE = HERE / "autopanele-busena.json"
DAYS_FILE = HERE / "autopanele-dienos.csv"
STATS_FILE = HERE / "autopanele-statistika.json"
CREDENTIALS_FILE = HERE / "autopanele-prisijungimas.json"
log = logging.getLogger("autopanele")
_file_lock = threading.RLock()  # būseną / statistiką rašo ir pagrindinė gija, ir komandų gija


def write_file_safely(path, text, private=False):
    """
    Įrašo failą saugiai: pirma į laikiną failą, tada pakeičia senąjį. Jei kompiuteris užges rašant,
    senas failas liks sveikas (o ne pusiau įrašytas). private=True – failą skaityti gali tik šis vartotojas.
    """
    tmp = path.with_name(path.name + ".tmp")
    with _file_lock:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if private and os.name != "nt":
            os.chmod(tmp, 0o600)
        for attempt in range(5):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:  # Windows: failą trumpam gali laikyti antivirusinė ar kita programa
                if attempt == 4:
                    raise
                time.sleep(0.2)


def read_json_file(path):
    """Perskaito JSON failą. Jei jis sugadintas – pasilieka kopiją (…sugadintas) ir grąžina None."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        return json.loads(text)
    except ValueError:
        backup = path.with_name(path.name + ".sugadintas")
        try:
            os.replace(path, backup)
            print(f"Dėmesio: failas {path.name} sugadintas – pradedama iš naujo, senas išsaugotas kaip {backup.name}.")
        except OSError:
            pass
        return None


# ----------------------------------------------------------------------------
# Pauzė / iš naujo / išeiti (komandos terminale)
# ----------------------------------------------------------------------------
class ResetRequested(Exception):
    pass


class QuitRequested(Exception):
    pass


class SessionExpired(Exception):
    pass


class LoginFailed(Exception):
    def __init__(self, message, wrong_password=False):
        super().__init__(message)
        self.wrong_password = wrong_password


class RelaunchRequested(Exception):
    pass


class TakeoverRequested(ResetRequested):
    """Žaidėja nori pati valdyti naršyklę – dabartinė užduotis nutraukiama ir vėliau kartojama."""


class Control:
    paused = False
    reset = False
    quit = False
    relaunch = False      # h – paleisti naršyklę iš naujo (su langu / be lango)
    closing = False       # q – prieš išeinant išnaudojama arenos ir BP energija
    run_all = False       # n – atlikti visas užduotis dabar
    headless = False
    has_credentials = False
    enabled = []          # įjungtos užduotys
    status = "paleidžiama"
    dump_html = False     # html – išsaugoti dabar rodomą puslapį
    page = None           # dabartinis naršyklės puslapis (HTML išsaugojimui)
    takeover = None       # None | "request" | "active" – „Perimti kontrolę“
    takeover_end = False  # „Grąžinti robotui“
    takeover_left = 0     # kiek sekundžių liko iki automatinio grąžinimo (neveiklumas)
    takeover_restore_headless = False
    can_takeover = False  # tik kai veikia tvarkaraštis (ne prisijungiant)
    ask_dialog = None     # GUI: (rūšis, tekstas, numatytas) -> True / False / tekstas – žaidėjos atsakymas


ctl = Control()

schedule = {}   # užduotis -> kada kitą kartą (time.time())
STARTED_AT = time.time()  # Drama Club: kiek valandų veikia ši sesija
header = {}     # paskutinį kartą puslapio viršuje matyta: energija, lygis, valiutos

HELP_TEXT = f"""
AutoPanelė v{VERSION}
Komandos (kol robotas veikia, įrašyk ir spausk Enter):
    p   – pauzė / tęsti
    n   – patikrinti visas užduotis dabar, nelaukiant jų laiko
    b   – būsena: energija, lygis, pinigai ir kada kokia užduotis bus daroma
    h   – parodyti / paslėpti naršyklės langą
    u   – užduočių sąrašas;  u 3 – įjungti / išjungti 3-ią užduotį
    s   – statistika;  v – visa statistika;  e – ekonomika (uždirbta / išleista, rekordai, tendencijos)
    dienos – paskutinių dienų suvestinė;  savaite – savaitės suvestinė
    kortos <numeriai> – iš kurių laimingųjų kortų kaladžių traukti (pvz. kortos 3 6 8 – paeiliui)
    soliteris – soliterio nustatymai (nemokamai / smaragdai, pranešti / pirkti <N>)
    mados_taskai – kaip skirstyti mados taškus (sim – visi po lygiai, asim – tik į pasirinktus status)
    mm – Mados mašinos nustatymai (mm nemokamai / doleriai / energija); mmlimitas <N> – dienos dolerių riba
    vaikinas <N> – kiek smaragdų per parą leisti skambučiams vaikinui (vaikinas 0 – neskambinti)
    priedai – populiarumo priedai: rezervas kiekvienai rūšiai, pirkimas už dolerius, ar jie padeda arenoje
    rezervas <N> – bendras smaragdų rezervas: žemiau jo smaragdų neišleidžiama (numatyta 500)
    automatas <N> – lošimų automatas: kiek smaragdų per parą leisti sukimams (automatas 0 – nesukti)
    lentele <N> – lentelės renginys: kiek smaragdų per parą leisti dėžutėms (lentele 0 – nežaisti)
    atmintis <N> – atminties žaidimas: kiek smaragdų per parą leisti kortelėms (atmintis 0 – tik nemokami bandymai)
    langeliai <N> – langelių renginys: kiek smaragdų per parą leisti gyvybėms (tik kai verta; 0 – tik nemokamos)
    kauliukai <N> – kauliukų renginys: kiek smaragdų per parą leisti ridenimams (kauliukai 0 – nežaisti)
    zemelapis <N> – žemėlapio renginys: kiek smaragdų per parą leisti langeliams (zemelapis 0 – nežaisti)
    dovanos <N> / dovanos dabar|veliau – dovanų renginys: smaragdų per parą; atidaryti iškart (už smaragdus) ar laukti nemokamo
    kartojami on|off – ar pačiam rinktis nemokamą kartojamą renginį
    html – išsaugoti dabar rodomą puslapį (aplankas „klaidos“), kad būtų ką atsiųsti
    d   – Discord pranešimai:  d <webhook nuoroda> – įjungti,  d off – išjungti,  d – išbandyti,
          d user <Discord ID arba vardas> – ką pažymėti, kai kas nors negerai (d user – nebežymėti)
    q   – išeiti (prieš tai išnaudojama arenos ir BP energija; q dar kartą arba „q !“ – iš karto)
    ?   – šis sąrašas
"""


TASK_NOTES = {"sezonas": "  (mados sezono + pasiekimų prizai)", "vaikinas": "  (bučinys; skambučiai – komanda „vaikinas“)",
              "renginys": "  (žemėlapis / soliteris / teleportas / kauliukai / atmintis ...)", "mados_masina": "  (bingo)",
              "priedai": "  (turimi populiarumo priedai; nustatymai – komanda „priedai“)"}


def print_tasks():
    print("\nUžduotys:")
    for i, name in enumerate(TASKS, 1):
        mark = "įjungta" if name in ctl.enabled else "išjungta"
        print(f"  {i}. {name:<15} {mark}{TASK_NOTES.get(name, '')}")
    print("Įjungti / išjungti: u ir numeris arba pavadinimas, pvz. u 3")


def when(ts):
    left = ts - time.time()
    if left <= 0:
        return "dabar"
    at = datetime.fromtimestamp(ts)
    days = (at.date() - datetime.now().date()).days
    names = ["pirmadienį", "antradienį", "trečiadienį", "ketvirtadienį", "penktadienį", "šeštadienį", "sekmadienį"]
    day = "" if days == 0 else "rytoj " if days == 1 else "poryt " if days == 2 else \
        (names[at.weekday()] + " " if days < 7 else f"{at:%m-%d} ")
    return f"{day}{at:%H:%M} (po {fmt_duration(left)})"


def estimated_energy(kind):
    """Energija dabar, skaičiuojant nuo paskutinio matymo (+1 kas ENERGY_POINT_MIN)."""
    e = header.get(kind)
    if not e:
        return None
    elapsed = time.monotonic() - header.get("t", 0)
    gained = 0
    if e["now"] < e["max"] and elapsed >= (e.get("next") or 0):
        gained = 1 + int((elapsed - (e.get("next") or 0)) // (ENERGY_POINT_MIN * 60))
    return min(e["max"], e["now"] + gained), e["max"]


def print_status():
    lines = [f"\nBūsena: {ctl.status}" + (" (PRISTABDYTA)" if ctl.paused else "")]
    lines.append("Naršyklės langas: " + ("paslėptas" if ctl.headless else "matomas"))
    if header:
        parts = []
        for kind, name in (("arena", "Arenos energija"), ("bp", "BP energija")):
            est = estimated_energy(kind)
            if est:
                parts.append(f"{name} ~{est[0]}/{est[1]}")
        if parts:
            lines.append(", ".join(parts))
        money = [f"{n} {header[k]}" for k, n in (("emeralds", "smaragdai"), ("dollars", "doleriai"),
                                                    ("diamonds", "deimantai")) if header.get(k)]
        if money:
            lines.append("Turi: " + ", ".join(money))
        extra = []
        if header.get("season"):
            extra.append(f"sezonas {header['season']['now']}/{header['season']['need']}")
        if header.get("season_claim"):
            extra.append(f"sezono prizų atsiimti: {header['season_claim']}")
        if header.get("quests"):
            extra.append(f"atliktų dienos užduočių: {header['quests']}")
        if extra:
            lines.append(", ".join(extra).capitalize())
    summary = level_summary()
    if summary:
        lines.append(summary)
    car = car_state()
    if car:
        lines.append("Mašinos priedas: " + ("galima aktyvuoti!" if car[0] == "ready" else f"galėsi aktyvuoti {when(car[1])}"))
    if schedule:
        lines.append("Kada kas bus daroma:")
        for name in TASKS:
            if name in ctl.enabled:
                lines.append(f"  {name:<14}{when(schedule.get(name, 0))}")
        off = [n for n in TASKS if n not in ctl.enabled]
        if off:
            lines.append("  išjungtos: " + ", ".join(off))
    print("\n".join(lines))


SOL_PROFILE_DEFAULT = {"draws": "smaragdai", "packs": "pirkti", "gift_value": 100}


def sol_profile():
    prof = dict(SOL_PROFILE_DEFAULT)
    saved = state.get("sol_profile") or {}
    if saved.get("gift_value") == 50 and not saved.get("gift_value_set"):
        saved = {k: v for k, v in saved.items() if k != "gift_value"}  # senas numatytasis 50 → naujas 100
    prof.update(saved)
    return prof


def sol_profile_text():
    prof = sol_profile()
    draws = ("tik nemokamai" if prof["draws"] == "nemokamai"
             else "nemokamai, o likusias – už smaragdus tiek, kad kaladė baigtųsi iki kito nemokamo žaidimo")
    packs = ("pranešti tau" if prof["packs"] == "pranesti"
             else f"pirkti pačiam, jei viena dovana vidutiniškai kainuoja ne daugiau nei {prof['gift_value']} smaragdų")
    return f"traukimas – {draws}; kaladei baigusis – {packs}"


SOL_QUESTION = """Soliteris – kaip žaisti? Dabar: {now}.
    soliteris nemokamai   – traukti tik nemokamai (kas ~15 min.)
    soliteris smaragdai   – traukti nemokamai, o kortas, kurių nespėtų iki kito nemokamo žaidimo, – po 2 smaragdus
    soliteris pirkti 100  – kaladei baigusis, kol dovanos nesurinktos, pirkti papildomų kortų (5 už 15, 10 už 25),
                            jei pagal skaičiavimą viena dovana vidutiniškai kainuoja ne daugiau nei 100 smaragdų
    soliteris pranešti    – vietoj pirkimo pranešti tau (Discord ir terminale)"""


def sol_question():
    return SOL_QUESTION.format(now=sol_profile_text())


def force_exit():
    try:
        save_stats()
        save_state()
        log.info("Naršyklė neužsidarė – programa baigiama priverstinai.")
    finally:
        os._exit(0)


def command_listener():
    print("Komandos: p – pauzė, n – viską dabar, b – būsena ir tvarkaraštis, h – langas, u – užduotys, "
          "s/v – statistika, q – išeiti, ? – visos komandos")
    while True:
        try:
            line = input().strip()
        except (EOFError, KeyboardInterrupt):
            return  # terminalo įvesties nėra; Ctrl+C vis tiek sustabdo robotą
        cmd, _, arg = line.partition(" ")
        cmd, arg = cmd.lower(), arg.strip()
        if not cmd:
            continue
        if cmd == "p":
            ctl.paused = not ctl.paused
            log.info("Pristabdyta (p – tęsti)." if ctl.paused else "Tęsiama.")
        elif cmd in ("n", "r"):
            ctl.run_all = True
            ctl.paused = False
            log.info("Visos įjungtos užduotys bus patikrintos dabar (kasdienės – tik jei šiandien dar neatliktos).")
        elif cmd == "b":
            print_status()
        elif cmd == "h":
            if ctl.takeover:
                print("Kol valdai tu, naršyklė rodoma – grąžinus robotui ji grįš į ankstesnę būseną.")
                continue
            if not ctl.headless and not ctl.has_credentials:
                print("Be išsaugotų prisijungimo duomenų langą slėpti rizikinga – nebūtų kaip prisijungti iš naujo.")
                continue
            ctl.headless = not ctl.headless
            ctl.relaunch = True
            ctl.paused = False
            log.info("Naršyklė bus paleista iš naujo %s.", "be lango" if ctl.headless else "su langu")
        elif cmd == "u":
            if not arg:
                print_tasks()
                continue
            names = list(TASKS)
            name = names[int(arg) - 1] if arg.isdigit() and 1 <= int(arg) <= len(names) else TASK_ALIASES.get(arg, arg)
            if name not in TASKS:
                print(f"Tokios užduoties nėra: {arg}")
                continue
            if name in ctl.enabled:
                ctl.enabled.remove(name)
                log.info("Užduotis „%s“ išjungta.", name)
            else:
                ctl.enabled.append(name)
                log.info("Užduotis „%s“ įjungta.", name)
                if name == "kortos" and not cards_decks():
                    print("Kurias kalades naudoti? Įrašyk: kortos <numeriai>, pvz. kortos 6 8 "
                          "(galimos tik tos, kurias leidžia tavo lygis).")
            state["enabled"] = list(ctl.enabled)
            save_state()
        elif cmd == "dienos":
            print(days_report())
        elif cmd in ("savaite", "savaitė"):
            print(weeks_report())
        elif cmd == "d":
            discord_command(arg)
        elif cmd == "kortos":
            nums = [int(x) for x in re.split(r"[\s,]+", arg) if x.isdigit() and 1 <= int(x) <= 20]
            if nums:
                set_cards_decks(nums)
                log.info("Laimingosios kortos: kaladės %s (traukiama paeiliui).", ", ".join(map(str, cards_decks())))
                if "kortos" in ctl.enabled:
                    schedule["kortos"] = 0
            else:
                print(f"Kaladės: {', '.join(map(str, cards_decks())) or 'nepasirinktos'}. "
                      "Pakeisti: kortos <numeriai>, pvz. kortos 3 6 8")
        elif cmd in ("soliteris", "sol"):
            words = arg.lower().split()
            if not words or words[0] not in ("nemokamai", "0", "smaragdai", "smaragdais", "pranešti", "pranesti", "pirkti"):
                print(sol_question())
                continue
            prof = state.setdefault("sol_profile", {})
            if words[0] in ("nemokamai", "0"):
                prof["draws"] = "nemokamai"
            elif words[0] in ("smaragdai", "smaragdais"):
                prof["draws"] = "smaragdai"
            elif words[0] in ("pranešti", "pranesti"):
                prof["packs"] = "pranesti"
            else:
                prof["packs"] = "pirkti"
                if len(words) > 1 and words[1].isdigit():
                    prof["gift_value"] = int(words[1])
                    prof["gift_value_set"] = True
            save_state()
            log.info("Soliteris: %s.", sol_profile_text())
            if "renginys" in ctl.enabled:
                schedule["renginys"] = 0
        elif cmd in ("mados_taskai", "mt", "fp"):
            words = [w for w in re.split(r"[\s,]+", strip_accents(arg.lower())) if w]
            if words and words[0] in ("sim", "simetriskai"):
                state["fp_mode"] = "sim"
            elif words and words[0] in ("asim", "asimetriskai"):
                chosen = [FP_STATS[w] for w in words[1:] if w in FP_STATS]
                state["fp_mode"] = "asim"
                if chosen:
                    state["fp_stats"] = chosen
            else:
                print(f"Mados taškai dabar: {fp_mode_text()}.\n"
                      "    mados_taskai sim   – „Išleisk viską“ (žaidimas paskirsto pats)\n"
                      "    mados_taskai asim  – tik į pasirinktus status, visada į pigiausią iš jų\n"
                      "    mados_taskai asim malone gracija pasitikejimas – pasirinkti status\n"
                      "    (statai: elegancija, kurybiskumas, pasitikejimas, gracija, malone)")
                continue
            state.pop("fp_min_cost", None)  # kaina priklauso nuo režimo – bus sužinota iš naujo
            save_state()
            log.info("Mados taškai: %s.", fp_mode_text())
            if "mados_taskai" in ctl.enabled:
                schedule["mados_taskai"] = 0
        elif cmd in ("mm", "mados_masina"):
            modes = {"nemokamai": "nemokamai", "0": "nemokamai", "doleriai": "doleriai", "energija": "energija"}
            if arg.lower() in modes:
                state["mm_mode"] = modes[arg.lower()]
                save_state()
                log.info("Mados mašina: %s.", MM_MODE_TEXT[state["mm_mode"]])
                if "mados_masina" in ctl.enabled:
                    schedule["mados_masina"] = 0
            else:
                print(f"Mados mašina dabar: {MM_MODE_TEXT[state.get('mm_mode', 'nemokamai')]}.\n"
                      "    mm nemokamai – tik nemokami sukimai\n"
                      "    mm doleriai  – nemokami, tada už dolerius\n"
                      "    mm energija  – nemokami, už dolerius ir už arenos energiją\n"
                      "Deimantų sukimų ir mokamo naujo žaidimo robotas niekada nespaudžia.")
        elif cmd in ("mmlimitas", "mmlimit", "mmriba"):
            if arg.isdigit():
                state["mm_daily_dollars"] = int(arg)
                save_state()
                log.info("Mados mašina: per parą iki %s dolerių sukimams%s.", arg, " (tik nemokami)" if arg == "0" else "")
            else:
                print(f"Mados mašina: per parą iki {fmt(mm_daily_limit())} dolerių, šiandien išleista {fmt(mm_spent_today())}.\n"
                      "    mmlimitas 30000 – dienos riba mokamiems sukimams (0 – tik nemokami)")
        elif cmd in ("zurnalas", "žurnalas", "fm"):
            if arg.isdigit():
                state["fm_daily_emeralds"] = int(arg)
                save_state()
                log.info("Mados žurnalas: per parą iki %s smaragd.%s", arg, " (nežaisti)" if arg == "0" else "")
                if int(arg) and "renginys" in ctl.enabled:
                    schedule["renginys"] = 0
            else:
                print(f"Mados žurnalas: per parą iki {fm_daily_limit()} smaragd., šiandien išleista {fm_spent_today()}.\n"
                      "    zurnalas 250 – per parą leisti iki 250 smaragdų (langelis 3, laiko pratęsimas 10)\n"
                      "    zurnalas 0   – nežaisti\n"
                      "Deimantais robotas niekada nemoka; nemokami priedai naudojami patys.")
        elif cmd in ("priedai", "priedas", "boost"):
            parts = arg.split()
            st = state.get("boost") if isinstance(state.get("boost"), dict) else {}
            kinds = {"30": "30_8", "30_8": "30_8", "15_8": "15_8", "8": "15_8", "4": "15_4", "15_4": "15_4"}
            if len(parts) == 3 and parts[0] == "rezervas" and parts[1] in kinds and parts[2].isdigit():
                st.setdefault("reserve", {})[kinds[parts[1]]] = int(parts[2])
            elif len(parts) == 2 and parts[0] == "pirkti" and parts[1] in ("on", "off"):
                st["buy"] = parts[1] == "on"
            elif len(parts) == 2 and parts[0] in ("doleriai", "doleriu") and parts[1].isdigit():
                st["dollar_reserve"] = int(parts[1])
            elif arg:
                print("Nesupratau. Pvz.: priedai rezervas 30 2 | priedai pirkti on | priedai doleriai 1000000")
            if parts and arg:
                state["boost"] = st
                save_state()
                if "priedai" in ctl.enabled:
                    schedule["priedai"] = 0
            print(boost_report())
        elif cmd in ("rezervas", "reserve"):
            if arg.isdigit():
                state["emerald_reserve"] = int(arg)
                state.pop("reserve_noted", None)
                save_state()
                log.info("Smaragdų rezervas: %s (žemiau jo renginiai ir skambučiai smaragdų neleidžia).", arg)
                if "renginys" in ctl.enabled:
                    schedule["renginys"] = 0
            else:
                print(f"Smaragdų rezervas: {emerald_reserve()} – žemiau jo robotas smaragdų neleidžia "
                      "(renginiai, dovanos, soliteris, skambučiai vaikinui).\n"
                      "    rezervas 500 – pakeisti (rezervas 0 – be rezervo, lieka tik dienos ribos)")
        elif cmd in ("automatas", "slot"):
            if arg.isdigit():
                state["slot_daily_emeralds"] = int(arg)
                save_state()
                log.info("Lošimų automatas: per parą iki %s smaragd.%s", arg, " (nesukti)" if arg == "0" else "")
                if int(arg) and "renginys" in ctl.enabled:
                    schedule["renginys"] = 0
            else:
                print(f"Lošimų automatas: per parą iki {slot_daily_limit()} smaragd., šiandien išleista {slot_spent_today()}.\n"
                      "    automatas 180 – per parą iki 180 smaragdų (sukimas 3; gyvybė atsistato kas ~25 min.)\n"
                      "    automatas 0   – nesukti\n"
                      "Už monetas atidaromos pigiausios dėžės; deimantais robotas niekada nemoka.")
        elif cmd in ("lentele", "lentelė", "board"):
            if arg.isdigit():
                state["board_daily_emeralds"] = int(arg)
                save_state()
                log.info("Lentelė: per parą iki %s smaragd.%s", arg, " (nežaisti)" if arg == "0" else "")
                if int(arg) and "renginys" in ctl.enabled:
                    schedule["renginys"] = 0
            else:
                print(f"Lentelė: per parą iki {board_daily_limit()} smaragd., šiandien išleista {board_spent_today()}.\n"
                      "    lentele 100 – per parą iki 100 smaragdų (dėžutė 1; lentelėje 9)\n"
                      "    lentele 0   – nežaisti\n"
                      "„Pradėti žaidimą“ už deimantus robotas nespaudžia – laukia nemokamos lentelės.")
        elif cmd in ("atmintis", "memory"):
            if arg.isdigit():
                state["memory_daily_emeralds"] = int(arg)
                save_state()
                log.info("Atmintis: per parą iki %s smaragd.%s", arg, " (tik nemokami bandymai)" if arg == "0" else "")
                if "renginys" in ctl.enabled:
                    schedule["renginys"] = 0
            else:
                print(f"Atminties žaidimas: per parą iki {memory_daily_limit()} smaragd., šiandien išleista {memory_spent_today()}.\n"
                      "    atmintis 100 – per parą iki 100 smaragdų (kortelė 2; nemokami bandymai – pirmiau)\n"
                      "    atmintis 0   – tik nemokami bandymai\n"
                      "Robotas įsimena pamatytas korteles ir pirma atverčia žinomas poras. „Pradėti žaidimą“ už deimantus nespaudžia.")
        elif cmd in ("langeliai", "blocks"):
            if arg.isdigit():
                state["blocks_daily_emeralds"] = int(arg)
                save_state()
                log.info("Langeliai: gyvybėms per parą iki %s smaragd.%s", arg, " (tik nemokamos)" if arg == "0" else "")
            else:
                print(f"Langeliai: gyvybėms per parą iki {blocks_daily_limit()} smaragd., šiandien išleista {blocks_spent_today()}.\n"
                      "    langeliai 150 – riba (gyvybės perkamos tik jei papildomas tikėtinas daiktas kainuoja ≤ 30 smaragd.)\n"
                      "    langeliai 0   – tik nemokamos gyvybės\n"
                      "Ėjimai, plaktukai ir spalvų bombos kainuoja deimantus – robotas jų niekada neperka.")
        elif cmd in ("kauliukai", "kauliukas", "dice"):
            if arg.isdigit():
                state["dice_daily_emeralds"] = int(arg)
                save_state()
                log.info("Kauliukai: per parą iki %s smaragd.%s", arg, " (nežaisti)" if arg == "0" else "")
                if int(arg) and "renginys" in ctl.enabled:
                    schedule["renginys"] = 0
            else:
                print(f"Kauliukai: per parą iki {dice_daily_limit()} smaragd., šiandien išleista {dice_spent_today()}.\n"
                      "    kauliukai 300 – per parą leisti iki 300 smaragdų (ridenimas 2, žaidime iki 3 ridenimų)\n"
                      "    kauliukai 0   – nežaisti\n"
                      "Žaidžiama tik nemokamai pradėtais žaidimais (kas 40 min.); deimantais robotas niekada nemoka.")
        elif cmd in ("zemelapis", "žemėlapis", "zemelapiai"):
            if arg.isdigit():
                state["map_daily_emeralds"] = int(arg)
                save_state()
                log.info("Žemėlapis: per parą iki %s smaragd.%s", arg, " (išjungta)" if arg == "0" else "")
                if int(arg) and "renginys" in ctl.enabled:
                    schedule["renginys"] = 0
            else:
                print(f"Žemėlapis: per parą iki {map_daily_limit()} smaragd., šiandien išleista {map_spent_today()}.\n"
                      "    zemelapis 300 – per parą leisti iki 300 smaragdų (1 langelis = 2 smaragdai + bandymas)\n"
                      "    zemelapis 0   – žemėlapio nežaisti\n"
                      "Deimantais robotas niekada nemoka: kai bandymų nelieka, kaina tampa deimantais – tada laukiama.")
        elif cmd in ("dovanos", "dovana"):
            if arg.isdigit():
                state["gifts_daily_emeralds"] = int(arg)
                log.info("Dovanos: per parą iki %s smaragd.%s", arg, " (nepirkti)" if arg == "0" else "")
            elif arg in ("dabar", "veliau", "vėliau"):
                state["gifts_open_now"] = arg == "dabar"
                log.info("Dovanos: %s.", "atidaryti iš karto (už smaragdus)" if arg == "dabar" else "laukti nemokamo atidarymo")
            else:
                print(f"Dovanos: per parą iki {gifts_daily_limit()} smaragd., šiandien išleista {gifts_spent_today()}; "
                      f"atidaryti {'iš karto' if state.get('gifts_open_now') else 'kai bus nemokama'}.\n"
                      "    dovanos 200   – per parą leisti iki 200 smaragdų (0 – dovanų nepirkti)\n"
                      "    dovanos dabar – nupirktą dovaną atidaryti iš karto (kainuoja smaragdų)\n"
                      "    dovanos veliau – laukti, kol atidaryti bus nemokama (numatyta)\n"
                      "Perkama didžiausia dovana už keksiukus + smaragdus; deimantais robotas niekada nemoka.")
            save_state()
            if "renginys" in ctl.enabled:
                schedule["renginys"] = 0
        elif cmd in ("kartojami", "kartojamas", "flashback"):
            if arg in ("on", "off"):
                state["flashback_auto"] = arg == "on"
                save_state()
                log.info("Kartojami renginiai: %s.", "renkamasi automatiškai" if arg == "on" else "nesirenkama")
            else:
                print(f"Kartojami renginiai: {'renkamasi automatiškai' if state.get('flashback_auto', True) else 'išjungta'}"
                      f" (moka: {', '.join(FLASHBACK_PLAYABLE)}).  kartojami on / kartojami off")
        elif cmd in ("vaikinas", "bf"):
            if arg.isdigit():
                state["bf_call_limit"] = int(arg)
                save_state()
                log.info("Vaikinas: %s.", bf_call_text())
                if int(arg) and "vaikinas" in ctl.enabled:
                    schedule["vaikinas"] = 0
            else:
                print(f"Vaikinas dabar: {bf_call_text()}.\n"
                      "    vaikinas 30 – per parą skambučiams išleisti iki 30 smaragdų (10 smaragdų = 1 skambutis = +1 širdelė)\n"
                      "    vaikinas 0  – neskambinti (tik nemokamas bučinys)\n"
                      f"Skambinama tik kai smaragdų yra bent {BF_CALL_MIN_EMERALDS} – kitaip žaidimas siūlytų "
                      "trūkstamus mokėti deimantais.")
        elif cmd == "html":
            ctl.dump_html = True
            print("Dabar rodomas puslapis bus išsaugotas aplanke „klaidos“ (veikia ir per pauzę – gali pati "
                  "atsidaryti puslapį roboto naršyklėje).")
        elif cmd == "s":
            print(stats_report())
        elif cmd == "v":
            print(full_report())
        elif cmd in ("e", "ekonomika"):
            print(economy_report())
        elif cmd == "q" and not ctl.closing and arg not in ("!", "dabar") \
                and any(t in ctl.enabled for t in CLOSING_TASKS):
            ctl.closing = True
            log.info("Prieš išeinant išnaudojama arenos ir BP energija (~1–3 min.). "
                     "Išeiti iš karto – dar kartą q.")
            timer = threading.Timer(CLOSING_MAX_MIN * 60, force_exit)
            timer.daemon = True
            timer.start()
        elif cmd == "q":
            ctl.quit = True
            log.info("Išeinama...")
            # jei naršyklė neužsidaro (pvz. užstrigusi navigacija), po 20 s programa baigiama priverstinai
            timer = threading.Timer(20, force_exit)
            timer.daemon = True  # jei programa baigiasi pati – nelaukia
            timer.start()
            return
        elif cmd in ("?", "help", "pagalba"):
            print(HELP_TEXT)
        else:
            print("Nežinoma komanda. ? – visų komandų sąrašas")


def nap(seconds):
    """Miegas, kuris paiso komandų. Pauzės laikas neskaičiuojamas."""
    remaining = seconds
    while remaining > 0 or ctl.paused:
        if ctl.quit:
            raise QuitRequested
        if ctl.reset:
            ctl.reset = False
            raise ResetRequested
        if ctl.relaunch:
            ctl.relaunch = False
            raise RelaunchRequested
        if ctl.takeover == "request" and ctl.can_takeover:
            raise TakeoverRequested
        if ctl.dump_html:
            ctl.dump_html = False
            path = save_debug_html(ctl.page, "rankinis")
            log.info("Puslapis išsaugotas: %s", path or "nepavyko")
        step = 0.25
        time.sleep(step)
        if not ctl.paused:
            remaining -= step


# ----------------------------------------------------------------------------
# Puslapio HTML išsaugojimas (kai kas nors nepavyksta arba komanda „html“) – kad būtų ką atsiųsti
# ----------------------------------------------------------------------------
DEBUG_DIR = APP_DIR / "klaidos"
DEBUG_KEEP = 30                  # kiek daugiausiai failų laikyti aplanke „klaidos“

# Puslapio kopija be skriptų, stilių, paveikslėlių duomenų ir slaptų laukų (tokenų) – mažesnė ir saugesnė siųsti
CLEAN_HTML_JS = """() => {
    const doc = document.documentElement.cloneNode(true);
    doc.querySelectorAll('script, style, noscript, iframe, link[rel=stylesheet], svg defs, path').forEach(e => {
        if (e.tagName === 'SCRIPT' && e.src) { e.textContent = ''; } else { e.remove(); } });
    doc.querySelectorAll('input[type=hidden], input[type=password]').forEach(e => e.setAttribute('value', ''));
    doc.querySelectorAll('meta[name*=csrf], meta[name*=token]').forEach(e => e.setAttribute('content', ''));
    doc.querySelectorAll('[src^="data:"]').forEach(e => e.setAttribute('src', 'data:'));
    doc.querySelectorAll('*').forEach(e => { for (const a of [...e.attributes]) {
        if (/token|csrf|session/i.test(a.name)) e.removeAttribute(a.name); } });
    return '<!-- ' + location.href.replace(/([?&](token|sid|session)[^=]*=)[^&]*/gi, '$1…') + ' -->\\n' + doc.outerHTML;
}"""


def clean_html(page):
    return page.evaluate(CLEAN_HTML_JS)


def save_debug_html(page, label):
    """Išsaugo dabartinį puslapį į aplanką „klaidos“. Grąžina failo kelią arba None."""
    if page is None or page.is_closed():
        return None
    try:
        html = clean_html(page)
        DEBUG_DIR.mkdir(exist_ok=True)
        safe = re.sub(r"[^\w-]+", "_", label)[:40]
        path = DEBUG_DIR / f"{datetime.now():%Y%m%d-%H%M%S}-{safe}.html"
        path.write_text(html, encoding="utf-8")
        old = sorted(DEBUG_DIR.glob("*.html"))
        for f in old[:-DEBUG_KEEP]:
            f.unlink(missing_ok=True)
        return path
    except Exception as e:
        log.info("Puslapio išsaugoti nepavyko: %s", str(e).splitlines()[0] if str(e) else e)
        return None


def want_html():
    """Užduotis praneša, kad jos puslapį verta išsaugoti (pvz. nežinomas renginys)."""
    global html_wanted
    html_wanted = True


html_wanted = False


def random_delay():
    nap(random.uniform(DELAY_MIN, DELAY_MAX))


# ----------------------------------------------------------------------------
# Būsena (kada paskutinį kartą atlikta užduotis)
# ----------------------------------------------------------------------------
def load_state():
    data = read_json_file(STATE_FILE)
    return data if isinstance(data, dict) else {}


state = load_state()


def save_state():
    try:
        text = json.dumps(state)  # RuntimeError, jei kita gija tuo metu keičia – tada įrašoma kitą kartą
        write_file_safely(STATE_FILE, text)
    except (OSError, RuntimeError) as e:
        log.warning("Nepavyko išsaugoti būsenos: %s", e)


def next_reset_ts():
    now = datetime.now()
    reset = now.replace(hour=DAILY_RESET[0], minute=DAILY_RESET[1], second=30, microsecond=0)
    return (reset if now < reset else reset + timedelta(days=1)).timestamp()


def parse_timer(text):
    """„01:51:49“ -> 6709 s, „51:49“ -> 3109 s, „1d 02:03:04“ -> ... ; None, jei laiko nėra."""
    nums = [int(x) for x in re.findall(r"\d+", text or "")]
    if len(nums) < 2:
        return None
    nums = nums[-4:]
    weights = [86400, 3600, 60, 1][-len(nums):]
    return sum(n * w for n, w in zip(nums, weights))


def parse_duration(text):
    """„2 dienos 19 val.“, „19 val. 5 min.“, „5 min.“ arba „01:51:49“ -> sekundės; None, jei nepavyko."""
    text = (text or "").strip().lower()
    if ":" in text:
        return parse_timer(text)
    total, found = 0, False
    for pattern, mult in ((r"(\d+)\s*(?:d\b|d\.|dien)", 86400), (r"(\d+)\s*(?:val|h\b)", 3600),
                          (r"(\d+)\s*min", 60), (r"(\d+)\s*(?:sek|s\b)", 1)):
        m = re.search(pattern, text)
        if m:
            total += int(m.group(1)) * mult
            found = True
    return total if found else None


def game_day():
    """Žaidimo para: diena keičiasi DAILY_RESET (01:01), o ne vidurnaktį."""
    return (datetime.now() - timedelta(hours=DAILY_RESET[0], minutes=DAILY_RESET[1])).date().isoformat()


def daily_state(name):
    st = state.get(name)
    if not isinstance(st, dict) or st.get("day") != game_day():
        st = {"day": game_day(), "done": False, "tries": 0}
    return st


def is_due(name, quiet=False):
    if name not in DAILY_TASKS:
        return True
    st = daily_state(name)
    say = (lambda *a: None) if quiet else log.info
    if st["done"]:
        say("%s: šiandien jau atlikta (kitas kartas po %02d:%02d).", name, *DAILY_RESET)
        return False
    if st["tries"] >= DAILY_MAX_TRIES:
        say("%s: šiandien nepavyko %d kartus, kitas bandymas po %02d:%02d.", name, st["tries"], *DAILY_RESET)
        return False
    return True


def record_daily(name, ok):
    if name not in DAILY_TASKS:
        return
    st = daily_state(name)
    st["tries"] += 1
    st["done"] = bool(ok)
    state[name] = st
    save_state()


# ----------------------------------------------------------------------------
# Statistika (šios sesijos ir visų laikų)
# ----------------------------------------------------------------------------
STAT_LABELS = {
    "arena": "Arenos dvikovos (arenos energija)",
    "bp_judge": "Grožio konkurso vertinimai (BP energija)",
    "bp_compete": "Grožio konkurso dalyvavimai (leidimai)",
    "pets": "Žaidimai su augintiniu",
    "pets_spent": "Augintiniams išleista dolerių",
    "kisses": "Bučiniai",
    "bf_calls": "Skambučiai vaikinui",
    "car_bonus": "Aktyvuoti mašinos priedai",
    "quests_auto": "Robotas atliko dienos užduočių",
    "map_found": "Žemėlapis: rasta daiktų",
    "map_opened": "Žemėlapis: langelių be daikto",
    "map_boosters": "Žemėlapis: gauta priedų",
    "map_emeralds": "Žemėlapis: išleista smaragdų",
    "map_zones": "Žemėlapis: baigtų zonų",
    "energy_wasted_arena": "Arenos energijos prarasta (pilna)",
    "energy_wasted_bp": "BP energijos prarasta (pilna)",
    "bf_call_emeralds": "Skambučiams išleista smaragdų",
    "achievements": "Atsiimti pasiekimų prizai",
    "apartment": "Buto pajamų surinkimai",
    "guild": "Klubo šou šviesos įjungtos",
    "ladygram": "Ladygram įvertinimai",
    "wheel_spins": "Dienos rato sukimai",
    "seven_day": "Atsiimti dienos atlygiai",
    "grid_opened": "Atidaryta renginio langelių",
    "grid_emeralds": "Langeliams išleista smaragdų",
    "grid_found": "Rasta daiktų langeliuose",
    "fm_opened": "Mados žurnalas: atidaryta langelių",
    "fm_stars": "Mados žurnalas: rasta žvaigždžių",
    "fm_figures": "Mados žurnalas: užbaigta figūrų (drabužių)",
    "fm_boosters": "Mados žurnalas: panaudota nemokamų priedų",
    "fm_emeralds": "Mados žurnalas: išleista smaragdų",
    "fm_zones": "Mados žurnalas: zonos",
    "fm_zone_done": "Mados žurnalas: užbaigtos zonos",
    "fm_extended": "Mados žurnalas: pratęstas laikas",
    "dice_games": "Kauliukai: nemokami žaidimai",
    "dice_combos": "Kauliukai: atsiimta kombinacijų",
    "dice_lost": "Kauliukai: žaidimai be kombinacijos",
    "dice_emeralds": "Kauliukai: išleista smaragdų",
    "dice_zones": "Kauliukai: užbaigtos zonos",
    "slot_spins": "Lošimų automatas: sukimai",
    "slot_items": "Lošimų automatas: daiktai",
    "slot_emeralds": "Lošimų automatas: išleista smaragdų",
    "board_squares": "Lentelė: atidaryta dėžučių",
    "board_items": "Lentelė: daiktai",
    "board_emeralds": "Lentelė: išleista smaragdų",
    "memory_flips": "Atmintis: atversta kortelių",
    "memory_pairs": "Atmintis: rasta porų",
    "memory_items": "Atmintis: prizai",
    "memory_games": "Atmintis: nemokamos naujos lentelės",
    "memory_emeralds": "Atmintis: išleista smaragdų",
    "calendar_days": "Kalendorius: atidaryta dienų",
    "blocks_games": "Langeliai: žaidimai",
    "blocks_taps": "Langeliai: ėjimai",
    "blocks_collected": "Langeliai: surinkta reikalingų langelių",
    "blocks_items": "Langeliai: laimėti daiktai",
    "blocks_levels": "Langeliai: baigti lygiai",
    "blocks_boosters": "Langeliai: panaudota turimų priedų",
    "blocks_lives_bought": "Langeliai: nupirkta gyvybių",
    "blocks_emeralds": "Langeliai: išleista smaragdų",
    "calendar_final": "Kalendorius: finalinis prizas",
    "boost_used": "Panaudota populiarumo priedų",
    "boost_bought": "Nupirkta populiarumo priedų (už dolerius)",
    "boost_dollars": "Populiarumo priedams išleista dolerių",
    "quests": "Atsiimta dienos užduočių",
    "season_claims": "Atsiimta sezono prizų",
    "season_items": "Sezono daiktai (drabužiai ir kt.)",
    "teleport_trips": "Nemokamos kelionės į zonas",
    "daily_chests": "Dienos užduočių skrynios",
    "gifts_bought": "Dovanos: nupirkta",
    "gifts_opened": "Dovanos: atidaryta",
    "gifts_emeralds": "Dovanoms išleista smaragdų",
    "flashbacks": "Pasirinkti kartojami renginiai",
    "sol_cards": "Soliteris: paimta kortų nuo stalo",
    "sol_gifts": "Soliteris: surinkta dovanų",
    "sol_games": "Soliteris: nemokami nauji žaidimai",
    "sol_draws": "Soliteris: ištraukta kortų",
    "sol_emeralds": "Soliteris: išleista smaragdų",
    "sol_packs": "Soliteris: nupirkta papildomų kortų paketų",
    "mm_spins": "Mados mašina: sukimai",
    "mm_marked": "Mados mašina: pažymėta skaičių",
    "mm_lines": "Mados mašina: užbaigta linijų",
    "mm_dollars": "Mados mašina: išleista dolerių",
    "mm_boards": "Mados mašina: nemokamos naujos lentos",
    "judge_friend": "BP balsai už drauges",
    "judge_lt": "BP balsai už lietuves",
    "judge_random": "BP balsai atsitiktinai",
    "fp_gained": "Gauta mados taškų",
    "fp_spent": "Išleista mados taškų",
    "cards_opened": "Atverstos laimingosios kortos",
    "cards_dollars": "Kortoms išleista dolerių",
    "cards_items": "Kortose laimėti drabužiai",
    "cards_bp_energy": "Kortose laimėta BP energijos",
    "arena_wins": "Arenos pergalės",
    "arena_losses": "Arenos pralaimėjimai",
    "bp_claims": "Atsiimta konkurso prizų",
    "bp_wins": "BP pergalės",
    "bp_wr_wins": "BP pergalės (iš žinomų dalyvavimų)",
    "bp_wr_entries": "BP dalyvavimai su žinomu rezultatu",
    "earn_exp": "Uždirbta taškų",
    "earn_emerald": "Uždirbta smaragdų",
    "earn_keys": "Uždirbta raktų",
    "earn_dollars": "Uždirbta dolerių",
    "earn_diamonds": "Uždirbta deimantų",
    "rounds": "Užbaigta ratų",
    "pages": "Atidaryta puslapių",
    "clicks": "Paspaudimų",
}


# Ką rašyti terminale iškart po kiekvieno veiksmo
LIVE_LABELS = {
    "arena": "Arenos energija panaudota",
    "bp_judge": "BP įvertinta (2 energijos)",
    "bp_compete": "BP leidimai panaudoti",
    "pets": "Pažaista su augintiniu",
    "pets_spent": "Augintiniams išleista $",
    "kisses": "Pabučiuotas vaikinas",
    "bf_calls": "Paskambinta vaikinui (10 smaragdų)",
    "car_bonus": "Aktyvuotas mašinos priedas",
    "map_found": "Žemėlapis: rastas daiktas",
    "map_boosters": "Žemėlapis: gautas priedas",
    "map_zones": "Žemėlapis: zona baigta",
    "apartment": "Surinktos buto pajamos",
    "guild": "Klubo šou šviesos įjungtos",
    "ladygram": "Ladygram įvertinimai",
    "wheel_spins": "Dienos ratas pasuktas",
    "seven_day": "Dienos atlygis atsiimtas",
    "grid_opened": "Atidarytas langelis",
    "grid_emeralds": "Langeliams išleista smaragdų",
    "grid_found": "Rastas daiktas langelyje",
    "fm_opened": "Mados žurnalas: langelis",
    "fm_figures": "Mados žurnalas: FIGŪRA BAIGTA, gautas drabužis",
    "fm_boosters": "Mados žurnalas: nemokamas priedas",
    "fm_zones": "Mados žurnalas: nauja zona",
    "fm_zone_done": "Mados žurnalas: ZONA BAIGTA",
    "fm_extended": "Mados žurnalas: pratęstas zonos laikas",
    "dice_games": "Kauliukai: pradėtas nemokamas žaidimas",
    "dice_combos": "Kauliukai: KOMBINACIJA ATSIIMTA",
    "dice_zones": "Kauliukai: ZONA BAIGTA",
    "calendar_days": "Kalendorius: atidaryta diena",
    "memory_games": "Atmintis: pradėta nauja lentelė",
    "memory_zones": "Atmintis: ZONA BAIGTA",
    "blocks_games": "Langeliai: pradėtas žaidimas",
    "blocks_items": "Langeliai: LAIMĖTAS DAIKTAS",
    "blocks_levels": "Langeliai: LYGIS BAIGTAS",
    "blocks_boosters": "Langeliai: panaudotas priedas",
    "blocks_lives_bought": "Langeliai: nupirkta gyvybių",
    "calendar_final": "Kalendorius: FINALINIS PRIZAS",
    "boost_bought": "Nupirktas populiarumo priedas",
    "season_claims": "Atsiimtas sezono prizas",
    "judge_friend": "BP: balsuota už draugę",
    "judge_lt": "BP: balsuota už lietuvę",
    "judge_random": "BP: balsuota atsitiktinai",
    "fp_spent": "Mados taškai išleisti populiarumui",
    "cards_opened": "Atversta laimingoji korta",
    "cards_items": "Kortose laimėtas drabužis",
    "season_items": "Sezone gautas daiktas",
    "teleport_trips": "Nukeliauta į zoną",
    "daily_chests": "Atidaryta dienos užduočių skrynia",
    "gifts_bought": "Nupirkta dovana",
    "gifts_opened": "Atidaryta dovana",
    "flashbacks": "Pasirinktas kartojamas renginys",
    "sol_gifts": "Soliteris: surinkta dovana",
    "mm_spins": "Mados mašina: sukimas",
    "mm_lines": "Mados mašina: užbaigta linija",
    "sol_games": "Soliteris: pradėtas nemokamas žaidimas",
}


def load_stats():
    data = read_json_file(STATS_FILE)
    if isinstance(data, dict) and isinstance(data.get("total"), dict):
        return data
    return {"since": time.strftime("%Y-%m-%d"), "total": {}}


stats = load_stats()
stats.setdefault("by_source", {})
session_stats = {}
session_by_source = {}
session_started = time.monotonic()
_runtime_mark = time.monotonic()

EARN_SOURCES = {
    "arena_win": "Arena (pergalės)",
    "arena_loss": "Arena (pralaimėjimai)",
    "bp_rewards": "Konkurso prizai",
    "quests": "Dienos užduotys",
    "season": "Mados sezonas",
    "cards": "Laimingosios kortos",
    "apartment": "Butas",
    "achievements": "Pasiekimai",
    "map": "Žemėlapio langeliai",
}
# senesnėje versijoje buto pajamos buvo skaičiuojamos atskirai – perkeliamos į uždirbtus dolerius
if "apartment_income" in stats["total"]:
    stats["total"]["earn_dollars"] = stats["total"].get("earn_dollars", 0) + stats["total"].pop("apartment_income")

# Prizų rūšys pagal klasę „award-...“ (nežinomos rūšys irgi skaičiuojamos, pagal klasės pavadinimą)
AWARD_KINDS = {
    "award-exp": "earn_exp",
    "award-emerald": "earn_emerald",
    "award-gifts-keys": "earn_keys",
    "award-gifts-currency": "earn_cupcakes",
    "award-dollars": "earn_dollars",
    "award-money": "earn_dollars",
    "award-diamonds": "earn_diamonds",
}
EARN_SHORT = {
    "earn_cupcakes": "keksiukai",
    "earn_exp": "taškai",
    "earn_emerald": "smaragdai",
    "earn_keys": "raktai",
    "earn_dollars": "doleriai",
    "earn_diamonds": "deimantai",
    "earn_fashion_points": "mados taškai",
}


EMERALD_DUST_RATE = 0.1          # smaragdų dulkės: viena dulkė = tiek smaragdo (įskaitoma kaip smaragdų dalis)
DUST_KEYS = ("earn_emerald-dust", "earn_emerald_dust")


def dust_to_emeralds(earned):
    """Smaragdų dulkės įskaitomos kaip smaragdų dalis (EMERALD_DUST_RATE), o ne atskira valiuta."""
    out = dict(earned)
    dust = sum(out.pop(k, 0) for k in DUST_KEYS)
    if dust:
        out["earn_emerald"] = round(out.get("earn_emerald", 0) + dust * EMERALD_DUST_RATE, 2)
    return out


def migrate_dust(book):
    """Seną atskirai skaičiuotą „emerald-dust“ perkelia į smaragdus (vieną kartą)."""
    if not isinstance(book, dict):
        return
    dust = sum(book.pop(k, 0) for k in DUST_KEYS)
    if dust:
        book["earn_emerald"] = round(book.get("earn_emerald", 0) + dust * EMERALD_DUST_RATE, 2)


migrate_dust(stats["total"])
for _d in stats.get("days", {}).values():
    migrate_dust(_d)
for _b in stats.get("by_source", {}).values():
    migrate_dust(_b)


def count(key, n=1, note="", quiet=False):
    rnd = (lambda x: round(x, 2)) if isinstance(n, float) else (lambda x: x)
    session_stats[key] = rnd(session_stats.get(key, 0) + n)
    stats["total"][key] = rnd(stats["total"].get(key, 0) + n)
    day = stats.setdefault("days", {}).setdefault(game_day(), {})
    day[key] = rnd(day.get(key, 0) + n)
    if key in LIVE_LABELS and not quiet:
        log.info("%s +%s%s | šią sesiją %s | iš viso %s", LIVE_LABELS[key], fmt(n),
                 f" ({note})" if note else "", fmt(session_stats[key]), fmt(stats["total"][key]))


def count_earnings(source, earned, src):
    """Įskaito uždarbį ir parašo vieną eilutę: šaltinis: raktai +15 [šią sesiją | iš viso], ..."""
    earned = dust_to_emeralds(earned)
    parts = []
    for key, n in earned.items():
        if n <= 0:
            continue
        count(key, n, quiet=True)
        for book in (session_by_source, stats["by_source"]):
            book.setdefault(src, {})
            book[src][key] = round(book[src].get(key, 0) + n, 2)
        name = EARN_SHORT.get(key, key.replace("earn_", ""))
        parts.append(f"{name} +{fmt(n)} [{fmt(session_stats[key])} | {fmt(stats['total'][key])}]")
    log.info("%s: %s   [šią sesiją | iš viso]", source, ", ".join(parts) if parts else "nieko")


def save_stats():
    global _runtime_mark
    now = time.monotonic()
    stats["total"]["runtime_sec"] = round(stats["total"].get("runtime_sec", 0) + now - _runtime_mark)
    _runtime_mark = now
    try:
        text = json.dumps(stats, ensure_ascii=False, indent=1)  # RuntimeError, jei kita gija tuo metu keičia – tada įrašoma kitą kartą
        write_file_safely(STATS_FILE, text)
    except (OSError, RuntimeError) as e:
        log.warning("Nepavyko išsaugoti statistikos: %s", e)


def fmt_dec(x):
    return f"{x:,.1f}".replace(",", " ").replace(".", ",")


def fmt_duration(sec):
    h, m = divmod(int(sec) // 60, 60)
    d, h = divmod(h, 24)
    if d:
        return f"{d} d. {h} val."
    return f"{h} val. {m} min." if h else f"{m} min."


# ----------------------------------------------------------------------------
# Dienos suvestinė (žaidimo para keičiasi 01:01)
# ----------------------------------------------------------------------------
DAY_ROWS = [
    ("earn_exp", "Taškai"), ("earn_emerald", "Smaragdai"), ("earn_keys", "Raktai"),
    ("earn_dollars", "Doleriai"), ("fp_gained", "Mados taškai (gauta)"), ("arena", "Arenos dvikovos"),
    ("arena_wins", "Arenos pergalės"), ("bp_judge", "BP vertinimai"), ("bp_compete", "BP dalyvavimai"),
    ("ladygram", "Ladygram įvertinimai"), ("quests", "Dienos užduotys"), ("saved", "Sutaupyta paspaudimų"),
]


CSV_ROWS = list(DAY_ROWS)  # CSV stulpeliai nekeičiami (senas failas lieka tvarkingas)


def day_value(day, key):
    if key == "saved":
        return day.get("clicks", 0) + day.get("pages", 0)
    return day.get(key, 0)


def day_summary(day_name):
    days = stats.get("days", {})
    day = days.get(day_name, {})
    earlier = [d for name, d in sorted(days.items()) if name < day_name and d][-30:]
    lines = [f"Dienos suvestinė – {day_name}"]
    for key, label in DAY_ROWS:
        value = day_value(day, key)
        avg = sum(day_value(d, key) for d in earlier) / len(earlier) if earlier else None
        if not value and not avg:
            continue
        text = f"  {label:<24}{fmt(value):>10}"
        if avg:
            diff = round(100 * (value - avg) / avg)
            text += f"   (vidurkis {fmt(round(avg))}, {'+' if diff >= 0 else ''}{diff} %)"
        lines.append(text)
    wasted = round(day.get("energy_wasted_arena", 0) + day.get("energy_wasted_bp", 0))
    if wasted:
        lines.append(f"  {'Prarasta energijos':<24}{fmt(wasted):>10}   (stovėjo pilna – arena {fmt(round(day.get('energy_wasted_arena', 0)))}, "
                     f"BP {fmt(round(day.get('energy_wasted_bp', 0)))})")
    for cur, label in (("earn_emerald", "Smaragdai (grynai)"), ("earn_dollars", "Doleriai (grynai)")):
        spent = sum(day.get(k, 0) for k, _ in SPEND_KEYS[cur])
        if spent:
            net = round(day.get(cur, 0) - spent, 1)
            lines.append(f"  {label:<24}{('+' if net >= 0 else '') + fmt(net):>10}   (išleista {fmt(round(spent, 1))})")
    if day.get("bp_wr_entries"):
        w, n = day.get("bp_wr_wins", 0), day["bp_wr_entries"]
        lines.append(f"  {'BP pergalės':<24}{str(round(100 * w / n)) + ' %':>10}   ({fmt(w)} iš {fmt(n)})")
    if not earlier:
        lines.append("  (palyginimui dar nėra ankstesnių dienų)")
    else:
        lines.append(f"  (vidurkis – iš {len(earlier)} ankstesnių d.)")
    return "\n".join(lines)


def write_day_csv(day_name):
    day = stats.get("days", {}).get(day_name, {})
    new = not DAYS_FILE.exists()
    try:
        with DAYS_FILE.open("a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            if new:
                w.writerow(["Diena"] + [label for _, label in CSV_ROWS])
            w.writerow([day_name] + [day_value(day, key) for key, _ in CSV_ROWS])
    except OSError as e:
        log.warning("Nepavyko įrašyti dienos suvestinės: %s", e)


def check_new_day():
    """Kai prasideda nauja žaidimo para – parodo vakar dienos suvestinę ir palygina su vidurkiu."""
    today = game_day()
    last = stats.get("last_day")
    if last == today:
        return
    stats["last_day"] = today
    if last and stats.get("days", {}).get(last):
        summary = day_summary(last)
        car = car_state()
        car_line = ("  Mašinos priedą jau galima aktyvuoti (cars.php)." if car and car[0] == "ready" else
                    f"  Mašinos priedą galėsi aktyvuoti {when(car[1])}." if car and car[1] - time.time() < 24 * 3600
                    else "")
        log.info("\n%s", summary + ("\n" + car_line if car_line else ""))
        write_day_csv(last)
        broken = update_records(last)
        notify(daily_discord_message(last, summary, broken), event="daily", facts=daily_facts(last, broken))
    # nauja savaitė (pirmadienio 01:01 arba vėliau, jei robotas tuo metu neveikė) – praėjusios savaitės suvestinė
    if last and monday_of(last) < monday_of(today):
        week = monday_of(last)
        if stats.get("last_week_report") != week.isoformat() and week_totals(week)[1]:
            stats["last_week_report"] = week.isoformat()
            summary = week_summary(week)
            log.info("\n%s", summary)
            notify(weekly_discord_message(week, summary))
    stats["days"] = dict(sorted(stats.get("days", {}).items())[-90:])
    save_stats()


def days_report():
    days = stats.get("days", {})
    if not days:
        return "Dienų duomenų dar nėra."
    out = [day_summary(name) for name in sorted(days)[-3:]]
    return "\n\n".join(out)


# ----------------------------------------------------------------------------
# Savaitės suvestinė (pirmadienis–sekmadienis, žaidimo paromis)
# ----------------------------------------------------------------------------
WEEKDAYS_LT = ["pirmadienis", "antradienis", "trečiadienis", "ketvirtadienis", "penktadienis",
               "šeštadienis", "sekmadienis"]
WEEK_ROWS = [
    ("earn_exp", "Taškai"), ("earn_emerald", "Smaragdai"), ("earn_keys", "Raktai"),
    ("earn_dollars", "Doleriai"), ("fp_gained", "Mados taškai (gauta)"), ("arena", "Arenos dvikovos"),
    ("bp_judge", "BP vertinimai"), ("bp_compete", "BP dalyvavimai"), ("quests", "Dienos užduotys"),
    ("saved", "Sutaupyta paspaudimų"),
]


def monday_of(day_name):
    d = date.fromisoformat(day_name)
    return d - timedelta(days=d.weekday())


def week_totals(monday):
    """Savaitės sumos ir dienos, už kurias yra duomenų."""
    days = stats.get("days", {})
    names = [n for n in ((monday + timedelta(days=i)).isoformat() for i in range(7)) if days.get(n)]
    keys = [k for k, _ in WEEK_ROWS] + ["arena_wins", "arena_losses", "levels", "bp_wr_wins", "bp_wr_entries"]
    return {k: sum(day_value(days[n], k) for n in names) for k in keys}, names


def week_best_day(monday):
    days = stats.get("days", {})
    names = week_totals(monday)[1]
    best = max(names, key=lambda n: days[n].get("earn_exp", 0), default=None)
    if not best or not days[best].get("earn_exp"):
        return None
    return WEEKDAYS_LT[date.fromisoformat(best).weekday()], days[best]["earn_exp"]


def week_summary(monday):
    tot, names = week_totals(monday)
    prev, prev_names = week_totals(monday - timedelta(days=7))
    lines = [f"Savaitės suvestinė – {monday} … {monday + timedelta(days=6)}"]
    for key, label in WEEK_ROWS:
        value, before = tot[key], prev[key]
        if not value and not before:
            continue
        text = f"  {label:<24}{fmt(value):>10}"
        if before:
            diff = round(100 * (value - before) / before)
            text += f"   (praeita sav. {fmt(before)}, {'+' if diff >= 0 else ''}{diff} %)"
        lines.append(text)
    fights = tot["arena_wins"] + tot["arena_losses"]
    if fights:
        lines.append(f"  {'Arenos pergalės':<24}{str(round(100 * tot['arena_wins'] / fights)) + ' %':>10}"
                     f"   ({fmt(tot['arena_wins'])} iš {fmt(fights)})")
    if tot["bp_wr_entries"]:
        lines.append(f"  {'BP pergalės':<24}{str(round(100 * tot['bp_wr_wins'] / tot['bp_wr_entries'])) + ' %':>10}"
                     f"   ({fmt(tot['bp_wr_wins'])} iš {fmt(tot['bp_wr_entries'])})")
    if tot["levels"]:
        lines.append(f"  {'Pasiekta naujų lygių':<24}{fmt(tot['levels']):>10}")
    best = week_best_day(monday)
    if best:
        lines.append(f"  {'Geriausia diena':<24}{best[0]} ({fmt(best[1])} "
                     f"{lt_plural(best[1], 'taškas', 'taškai', 'taškų')})")
    note = f"  (duomenų yra už {len(names)} d. iš 7"
    lines.append(note + (f"; praeitą savaitę – už {len(prev_names)} d.)" if prev_names else ")"))
    return "\n".join(lines)


def weekly_discord_message(monday, summary):
    tot, _ = week_totals(monday)
    prev, _ = week_totals(monday - timedelta(days=7))
    parts = [random.choice(MSG_WEEK_HEAD), "```\n" + summary + "\n```"]
    exp = tot["earn_exp"]
    if exp:
        text = f"{fmt(exp)} {lt_plural(exp, 'taškas', 'taškai', 'taškų')}"
        if prev["earn_exp"]:
            diff = round(100 * (exp - prev["earn_exp"]) / prev["earn_exp"])
            parts.append((MSG_WEEK_UP if diff >= 0 else MSG_WEEK_DOWN).format(exp=text, diff=abs(diff)))
        else:
            parts.append(MSG_WEEK_FIRST.format(exp=text))
    best = week_best_day(monday)
    if best:
        parts.append(MSG_WEEK_BEST.format(day=best[0], exp=f"{fmt(best[1])} {lt_plural(best[1], 'tašku', 'taškais', 'taškų')}"))
    return "\n".join(parts)


def weeks_report():
    """Komanda „savaite“: ši savaitė (iki dabar) ir praėjusi."""
    if not stats.get("days"):
        return "Dienų duomenų dar nėra."
    this = monday_of(game_day())
    out = []
    for monday, title in ((this - timedelta(days=7), "Praėjusi savaitė"), (this, "Ši savaitė (iki dabar)")):
        if week_totals(monday)[1]:
            out.append(f"{title}\n{week_summary(monday)}")
    return "\n\n".join(out) or "Šios ir praėjusios savaitės duomenų dar nėra."


# ----------------------------------------------------------------------------
# Discord pranešimai (per serverio webhook)
# ----------------------------------------------------------------------------
# Siunčiama tik tai, kas svarbu: nauji lygiai, sezono prizai, dienos suvestinė ir problemos.
# Apie problemas pažymima (d user ...). Tikrai pažymėti (kad Discord praneštų) galima tik pagal
# skaitinį Discord ID – pagal vardą webhook pažymėti negali, tada „@vardas“ būna tik tekstas.
# Numatytasis kanalas – naudojamas, kol nenurodytas kitas (d <nuoroda>) arba neišjungta (d off).
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK_URL", "")


def webhook_url():
    return state.get("discord_webhook", DISCORD_WEBHOOK)


DISCORD_ID_RE = re.compile(r"^<?@?!?(\d{17,20})>?$")

# Žinučių tekstai – kiekvieną kartą atsitiktinai parenkamas vienas variantas
MSG_LEVEL = [
    "🎉🎉🎉 **{lvl} LYGIS!!!** 🚀🚀✨💖 Ponios ir ponai, ji TAI PADARĖ!!! "
    "Visa Superpanelė dreba iš susižavėjimo!!! 👑💅🔥🔥🔥",
    "🚨🚨🚨 SKUBI ŽINIA!!! 🚨🚨🚨 Pasiektas **{lvl}** lygis!!! 🥳🎊🎈 Fotografai jau bėga, "
    "raudonas kilimas tiesiamas, mama verkia iš laimės!!! 📸💃😭✨",
    "✨💖✨ **LYGIS {lvl}** ✨💖✨ Tai ne šiaip lygis – tai ISTORIJA!!! 📜🏆 "
    "Mokslininkai tai tyrinės šimtmečius!!! 🔬🤯🎉🎉🎉",
    "👑👑👑 **{lvl}** lygis!!! 👑👑👑 Kitos panelės apalpo, arena ploja atsistojusi, "
    "o vaikinas jau užsakė fejerverkus!!! 🎆🎆💋🥂🍾",
    "📈📈📈 **{lvl} LYGIS!!!** Biržos sustabdė prekybą, nes niekas nebegali konkuruoti!!! 💹🛑 "
    "Investuotojai verkia, stilistai ploja!!! 👏💅✨",
    "🛸👽 NASA patvirtino: **{lvl}** lygis matomas net iš kosmoso!!! 🌍🔭 Ateiviai jau klausia, "
    "kur pirkti tokią suknelę!!! 👗🛸💖",
]
MSG_LEVEL_NEXT = "➡️ Iki **{nxt}** lygio – vos {left}!!! VOS!!! 💪😤🔥"

MSG_SEASON = [
    "🎁🎁🎁 DĖMESIO, DĖMESIO!!! Mados sezone tavęs laukia **{n}** {prizai}!!! 🛍️👗💎 "
    "Jie ten sėdi vieni ir liūdni – SKUBĖK juos išgelbėti!!! 🏃‍♀️💨✨",
    "🛎️✨ Ding ding ding!!! ✨🛎️ Mados sezonas tiesiog SPROGSTA: **{n}** {prizai} ir VISKAS TAVO!!! "
    "💥🎀👠 Atsiimk, kol mados policija nepastebėjo!!! 🚓💅",
    "💌💌💌 Mados sezonas tau rašo: „Čia tavęs laukia **{n}** {prizai}... Ateik, prašau!!!“ "
    "🥺👉👈💖 Negalima taip ilgai laukti!!! 🎁🎁🎁",
    "📦📦📦 Kurjeris skambina jau trečią kartą: **{n}** {prizai} mados sezone!!! 🚚💨 "
    "Jis sako, kad dėžės pradėjo dainuoti!!! 🎶📦😳",
]

MSG_ACHIEVEMENT = [
    "🏆✨🏆 PASIEKIMAS ATRAKINTAS!!! 🏆✨🏆 Robotas atsiėmė **{n}** {prizai}: {names}!!! "
    "Medalių lentyna jau linksta nuo svorio!!! 🥇🥇🥇😤",
    "🎖️🎺 TRŪBOS GROJA!!! 🎺🎖️ {names} – ĮVYKDYTA ir prizai atsiimti (**{n}**)!!! "
    "Garbės ženklą jau kalia, o kalvis verkia iš susižavėjimo!!! 🔨😭💖",
    "🧾✅ Oficialu: {names}!!! Tai ne šiaip pasiekimas – tai **{n}** {prizai} TIESIAI Į KIŠENĘ!!! 💰👛✨ "
    "Mokesčių inspekcija tiesiog žavisi!!! 🕵️‍♀️💅",
]

MSG_MAP_ZONE = [
    "🗺️🏁🗺️ ZONA ĮVEIKTA!!! Visi daiktai surasti, kiekvienas langelis apverstas, kiekvienas akmenėlis apžiūrėtas!!! "
    "🔍💎 Indiana Džounsas skambino – prašo patarimų!!! 🤠✨",
    "🧭🎉 ŽEMĖLAPIS ATSKLEISTAS!!! Zona baigta, finalinis prizas tavo!!! Piratai iš pavydo nuskandino savo laivą!!! "
    "🏴‍☠️⚓😂👑",
]

MSG_RECORD = [
    "🏅🔥 NAUJAS REKORDAS!!! Vakar – **{v}** {what}, o ankstesnis rekordas buvo {old}!!! "
    "Senas rekordas išėjo į pensiją ir augina pomidorus!!! 🍅👵😂",
    "📢🥇 GINESO KNYGA SKAMBINA!!! **{v}** {what} per dieną – daugiau nei bet kada ({old})!!! "
    "Rekordų knyga per plona – užsakėm antrą tomą!!! 📚📚✨",
]

MSG_DAY_HEAD = [
    "☀️🎊 NAUJA DIENA – NAUJI STEBUKLAI!!! 🎊☀️ Štai ką robotas nuveikė vakar "
    "(ir didžiuojasi kiekvienu paspaudimu 🤖💖):",
    "📊✨ VAKARYKŠTĖS DIENOS ATASKAITA TIESIAI IŠ ŠLOVĖS ALĖJOS!!! ✨📊 Pasiruošk – bus įspūdinga!!! 🤩🤩🤩",
    "🗞️🗞️ KARŠTA NAUJIENA!!! 🗞️🗞️ Vakar vėl buvo diena, kurią PRISIMINS ISTORIJA!!! 🏛️✨ Skaičiai kalba patys:",
    "☕🤖 Robotas išgėrė rytinę kavą (alyvos) ir pateikia vakar dienos ataskaitą. Rankos dar dreba iš "
    "susijaudinimo!!! 😵‍💫📋✨",
    "🎻🎻 Prašom atsistoti – skamba vakar dienos statistikos HIMNAS!!! 🎶🇱🇹 Skaičiai:",
]
MSG_DAY_UP = "🚀📈 **{exp}** – net **+{diff} %** virš vidurkio!!! NESUSTABDOMA!!! 🔥🔥🔥"
MSG_DAY_DOWN = ("🌙💤 **{exp}** – {diff} % mažiau nei įprastai, bet net žvaigždės kartais pailsi!!! "
                "Šiandien – PILNU GREIČIU!!! 💪💖")
MSG_DAY_FIRST = "🌟 Surinkta **{exp}**!!! Palyginti dar nėra su kuo, bet akivaizdu – tai REKORDAS!!! 🏆✨"

MSG_CAR_READY = [
    "🚗💨💨 PSST!!! Mašinos priedas jau PARUOŠTAS – lėk į garažą ir aktyvuok!!! 🔑✨🏎️",
    "🏎️🔥 Mašina stovi, variklis burzgia, priedas laukia!!! VRRRUM VRRRUM!!! 🚗💨 Nepamiršk aktyvuoti!!! 🔑💖",
]
MSG_CAR_SOON = "🚗⏰ Mašinos priedą galėsi aktyvuoti {day} {at}!!! Pasiruošk!!! 🏁✨"

# Problemos (pažymima)
MSG_WRONG_PASSWORD = [
    "🚨🆘🚨 PAGALBOS!!! Prisijungti nepavyko ({err}) ir robotas, graudžiai apsiverkęs, sustojo!!! 😭💔 "
    "Patikrink slaptažodį, prašau prašau PRAŠAU!!! 🙏🙏🙏",
    "😱😱😱 O NE!!! Svetainė sako, kad prisijungimas netinka ({err})!!! 🔐❌ Robotas sustojo ir dabar "
    "sėdi kampe susigūžęs!!! 🥺 Pataisyk duomenis ir paleisk jį iš naujo!!! 🔁💖",
]
MSG_LOGIN_3X = [
    "🆘🆘🆘 Nepavyko prisijungti net **3 kartus iš eilės**!!! 😵‍💫 Robotas padėjo galvą ant klaviatūros "
    "ir sustojo!!! 💻💤 Patikrink internetą ir paleisk jį vėl!!! 📡🙏✨",
]
MSG_SESSION_LOOP = [
    "⚠️🌀⚠️ Sesija baigiasi ir baigiasi ir BAIGIASI!!! 😱😱 Robotas nepasiduoda – laukia ir bandys vėl!!! "
    "💪🤖 Bet gal verta žvilgtelėti?!? 👀👀👀",
]
MSG_MANUAL_LOGIN = [
    "🔑🚪🔑 TUK TUK!!! Sesija baigėsi, o išsaugotų prisijungimo duomenų nėra – robotas stovi prie durų ir "
    "laukia, kol prisijungsi naršyklės lange!!! 🥺🙏 Tikrins kas minutę, ištikimai kaip šuniukas!!! 🐶💖",
]
MSG_NO_CREDS = [
    "⛔🙈 Neprisijungta, o prisijungimo duomenų nėra – be lango robotas bejėgis ir sustojo!!! "
    "Paleisk jį su langu ir prisijunk!!! 🪟✨",
]
MSG_CRASH = [
    "💥💥💥 KATASTROFA!!! 💥💥💥 Robotas sustojo dėl klaidos: `{err}` 😱🔥🧯 Jis tikrai stengėsi, "
    "garbės žodis!!! 🥺 Paleisk jį iš naujo!!! 🔁💖",
    "🚑🚑🚑 Robotas nugriuvo!!! Diagnozė: `{err}` 🩺😵 Gydytojai sako – padės tik paleidimas iš naujo!!! 🔁🙏✨",
]

MSG_TASK_FAILING = [
    "🛠️😵🛠️ Užduotis **{task}** nepavyksta jau **{n} kartus iš eilės**!!! Gal žaidimas persidažė mygtukus?!? "
    "🎨🤔 Robotas bando toliau, bet jam reikia TAVO išminties!!! 🧠🙏 (smulkmenos – autopanele.log)",
    "🚧🚧🚧 Kažkas negerai su **{task}**!!! {n} kartai iš eilės – ir vis NE!!! 😤💢 Gal svetainė pasikeitė? "
    "Žvilgtelėk į autopanele.log!!! 🔍👀",
]
MSG_TASK_OK = "🎉🩹 **{task}** vėl veikia!!! Pasveiko pati, kaip tikra superpanelė!!! 💪✨"
MSG_STUCK = [
    "🧊🤖🧊 Robotas jau **{hours} val.** neuždirbo nė vieno taško ir neišleido nė lašo energijos!!! 😨 "
    "Sustingo kaip ledo skulptūra!!! ❄️🗿 Gal pažiūrėk, kas vyksta?!? 👀🙏",
    "🦥🦥🦥 Jau **{hours} val.** – NIEKO!!! Nei taškų, nei energijos, nei gyvybės ženklų!!! 😱📉 "
    "Robotas arba užstrigo, arba medituoja. Patikrink, prašau!!! 🔍🙏",
    "📺🔇 Jau **{hours} val.** robotas žiūri į ekraną ir NIEKO nedaro!!! 😶 Panašu, kad jis atrado serialus. "
    "Ištrauk jį iš ten!!! 🛋️🍿🙏",
]
MSG_UNSTUCK = "🔥🤖 Robotas ATŠILO ir vėl dirba!!! Panika atšaukta!!! 🎉😮‍💨"

MSG_WEEK_HEAD = [
    "🏆📅🏆 SAVAITĖS SUVESTINĖ!!! 🏆📅🏆 Septynios dienos. Septynios LEGENDOS. Štai jos: 🤩✨",
    "🎬🍿 Ir štai – SAVAITĖS APŽVALGA, kurios laukė visas pasaulis!!! 🌍📺 (Na, bent jau robotas laukė 🤖💖)",
    "📣📣📣 DĖMESIO VISAI GALAKTIKAI!!! 🌌 Savaitė baigta ir ji buvo... NA PAŽIŪRĖK PATI!!! 👇👇👇",
    "🍷🧀 Savaitės degustacija: brandinta 7 dienas, su smaragdų poskoniu ir arenos pergalių aromatu!!! "
    "Sommelier apalpo!!! 🤌✨",
]
MSG_WEEK_UP = "📈🚀 **{exp}** per savaitę – **+{diff} %** daugiau nei praeitą!!! TAI JAU NEBE ŽAIDIMAS, TAI KARJERA!!! 💼🔥👑"
MSG_WEEK_DOWN = ("🐢💖 **{exp}** per savaitę – {diff} % mažiau nei praeitą, bet ir vėžlys kažkada laimėjo lenktynes!!! "
                 "Pirmyn!!! 🏁✨")
MSG_WEEK_FIRST = "🌟 **{exp}** per savaitę!!! Pirmoji savaitė – ir iškart ISTORINĖ!!! 📜🏆"
MSG_WEEK_BEST = "🥇 Savaitės karalienė – **{day}** su {exp}!!! 👑✨"

MSG_CONNECTED = ("🎉🔌✨ **AutoPanelė PRIJUNGTA!!!** ✨🔌🎉\nNuo šiol čia skris patys svarbiausi pranešimai: "
                 "nauji lygiai 🚀, sezono prizai 🎁, dienos suvestinės 📊 ir (tfu tfu tfu 🤞) bėdos 🆘!!! "
                 "Laikykis!!! 🥳📣💖")
MSG_TEST_HEAD = [
    "🧪✨ Bandomoji žinutė!!! Išminties akimirka: ✨🧪",
    "📣🎤 Bandom bandom, vienas du trys!!! 🎤📣 Šios dienos išmintis:",
    "📜🕯️ Iš senovinių Superpanelės rankraščių (rasta po sofa): 🕯️📜",
]
MSG_TEST_PING = "🔔 Žymėjimo bandymas: {who} – jei suskambėjo, viskas veikia!!! 🎉🎉"
ABSURD_QUOTES = [
    ("Arenos energija neatsistato. Ji tiesiog grįžta, kai pamato, kad tu vėl graži.",
     "Senovės panelių patarlė, apie 2009 m."),
    ("Pabučiavau vaikiną nemokamai ir dabar jaučiuosi turtingesnė už visą Šveicariją.",
     "Nežinoma panelė, dar prieš kavą"),
    ("Mano augintinis pasiekė maksimalią ištikimybę. Dabar jis ištikimas net tada, kai manęs nėra.",
     "Augintinių filosofė, 3 kačių savininkė"),
    ("Nėra blogų drabužių. Yra tik per mažai smaragdų.", "Mados sezonas, asmeniškai"),
    ("Robotas spaudžia mygtukus, kad tau nereikėtų. Tai ir yra tikroji meilė.", "AutoPanelė apie save, kukliai"),
    ("Klubo šou šviesas įjungiau trečią nakties. Niekas nematė. Bet šviesos žinojo.", "Klubo naktinė sargė"),
    ("Lygis – tai tik skaičius. Bet labai, LABAI svarbus skaičius.", "Kiekviena panelė, 4 val. ryto"),
    ("Laimingųjų kortų aš nerenku. Jos renka mane.", "Kortų pranašė iš Ukmergės"),
    ("Buto pajamos – vienintelė nuoma, kurią man moka sienos.", "Nekilnojamojo turto magnatė, 12 lygis"),
    ("Mano mašina turi priedą. Priedas turi laikmatį. Laikmatis turi mane.", "Garažo poetė"),
    ("Ladygram žvaigždutė – kaip apkabinimas, tik su daugiau taškų.", "Socialinių tinklų mokslų daktarė"),
    ("Teleportavausi į zoną ir pamiršau, kodėl atėjau. Bet langelį vis tiek atidariau.", "Pasimetusi keliautoja"),
    ("Grožio konkurse balsavau už lietuvę. Lietuva man padėkojo. Bent jau taip pasirodė.", "Patriotiška stilistė"),
    ("Kai išleidau visus mados taškus, pasaulis trumpam tapo šiek tiek madingesnis.", "Mokslininkai (neįrodyta)"),
    ("Paskambinau vaikinui už 10 smaragdų. Jis neatsiliepė, bet širdelę vis tiek gavau. Meilė – tai investicija.",
     "Romantiška finansininkė"),
    ("Pasiekimą „Prisijunk 150 d.“ įvykdžiau. Dabar žaidimas prisijungia prie manęs.", "Ištikima žaidėja, 151 diena"),
    ("Mano balansas teigiamas. Mano nuotaika – irgi. Sutapimas? Nemanau.", "Ekonomikos ataskaita, eilutė „Grynai“"),
    ("Pirkau suknelę už 425 dolerius, kad įvykdyčiau užduotį. Užduotis neįvyko. Suknelė graži.", "Robotas, sąžiningai"),
]


def lt_plural(n, one, few, many):
    """1 prizas, 2 prizai, 10 prizų, 21 prizas..."""
    if n % 10 == 1 and n % 100 != 11:
        return one
    if n % 10 == 0 or 11 <= n % 100 <= 19:
        return many
    return few


def short_error(e):
    lines = str(e).strip().splitlines()
    return (lines[0] if lines else type(e).__name__)[:300].replace("`", "'")


def discord_mention():
    """<@ID> – tikras pažymėjimas; @vardas – tik tekstas."""
    if state.get("discord_user_id"):
        return f"<@{state['discord_user_id']}>"
    if state.get("discord_user"):
        return f"@{state['discord_user']}"
    return ""


def event_footer(event, facts=None):
    """Drama Club: mašinai skaitoma eilutė žinutės apačioje (tik įvykio tipas ir skaičiai – jokių slaptų duomenų)."""
    data = {"e": event}
    data.update({k: v for k, v in (facts or {}).items() if v not in (None, "", [], {})})
    text = "autopanele:event:v2:" + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    if len(text) > 2000:  # Discord riba – vardai nebūtini
        data.pop("names", None)
        data.pop("records", None)
        data.pop("looks", None)
        text = "autopanele:event:v2:" + json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text[:2048]


def notify(text, wait=False, ping=False, event=None, facts=None):
    """Siunčia žinutę į Discord. ping=True – pažymi naudotoją (d user ...), naudojama problemoms."""
    url = webhook_url()
    if not url:
        return
    mention = discord_mention() if ping else ""
    if mention and mention not in text:
        text = f"{mention} {text}"
    user_id = state.get("discord_user_id") if ping else None

    def send():
        try:
            who = state.get("discord_name") or state.get("lady_name")
            name = "AutoPanelė" + (f" – {who}" if who else "")
            # pažymima tik nurodyta naudotoja – jokių @everyone, net jei toks tekstas pakliūtų į klaidą
            payload = {"content": text[:1990], "username": name[:80],
                       "allowed_mentions": {"parse": [], "users": [user_id] if user_id else []}}
            if event:
                payload["embeds"] = [{"footer": {"text": event_footer(event, facts)}}]
            req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={
                "Content-Type": "application/json", "User-Agent": "AutoPanele/1.0"})
            urllib.request.urlopen(req, timeout=15).read()
        except Exception as e:
            log.warning("Discord pranešimo išsiųsti nepavyko: %s", e)

    if wait:
        send()
    else:
        threading.Thread(target=send, daemon=True).start()


# Lazy startup: same existing webhook, usernames and allowed_mentions as other game reports.
_drama_task_feed = None

def emit_task_report(task, before_stats, completed, failed):
    """Does not affect task execution if Discord or the telemetry queue fails."""
    global _drama_task_feed
    if not webhook_url():
        return
    try:
        if _drama_task_feed is None:
            _drama_task_feed = TaskFeed(notify)
        _drama_task_feed.report(
            task=task, before=before_stats, after=dict(session_stats),
            game_day=game_day(), success=completed, failed=failed,
            daily=dict(stats.get("days", {}).get(game_day(), {})))
    except Exception as exc:
        log.warning("Drama task feed unavailable (%s)", type(exc).__name__)

def notify_problem(pool, wait=False, **kw):
    """Problema: atsitiktinis tekstas iš sąrašo + pažymėjimas."""
    notify(random.choice(pool).format(**kw), wait=wait, ping=True)


def test_message():
    quote, author = random.choice(ABSURD_QUOTES)
    text = f"{random.choice(MSG_TEST_HEAD)}\n> „{quote}“\n> — *{author}*"
    who = discord_mention()
    if state.get("discord_user_id"):
        text += "\n" + MSG_TEST_PING.format(who=who)
    elif who:
        text += f"\n🔕 {who} – pagal vardą Discord nepažymi, todėl nesuskambės. Reikia ID: d user <ID> 🙏"
    return text


def set_discord_user(value):
    value = value.strip()
    if not value or value.lower() == "off":
        state.pop("discord_user", None)
        state.pop("discord_user_id", None)
        save_state()
        print("Discord žymėjimas išjungtas – apie problemas bus pranešama be @.")
        return
    m = DISCORD_ID_RE.match(value)
    if m:
        state["discord_user_id"] = m.group(1)
        state.pop("discord_user", None)
        save_state()
        print(f"Apie problemas Discord'e bus pažymima <@{m.group(1)}> (tikras pažymėjimas). Išbandyti: d")
        return
    name = value.lstrip("@")
    state["discord_user"] = name
    state.pop("discord_user_id", None)
    save_state()
    print(f"Problemų pranešimuose bus rašoma @{name}.")
    print("Dėmesio: pagal vardą webhook pažymėti negali – Discord apie tai nepraneš. Kad tikrai pažymėtų,\n"
          "įrašyk savo Discord ID: Discord nustatymai → Advanced → Developer Mode (įjungti), tada dešiniu\n"
          "pelės mygtuku ant savo vardo → Copy User ID, ir čia: d user <ID>")


def ask_discord_user():
    """Po webhook prijungimo paklausia, ką žymėti (komandos skaitomos tame pačiame sraute)."""
    if state.get("discord_user_id") or state.get("discord_user"):
        return
    print("Ką pažymėti Discord'e, kai kas nors negerai? Įrašyk savo Discord ID (arba vardą), Enter – praleisti.\n"
          "  ID: Discord nustatymai → Advanced → Developer Mode, tada dešiniu pelės mygtuku ant savo vardo → Copy User ID")
    try:
        answer = input("Discord ID: ").strip()
    except (EOFError, KeyboardInterrupt):
        return
    if answer:
        set_discord_user(answer)
    else:
        print("Gerai, be žymėjimo. Vėliau galima: d user <ID>")


def discord_command(arg):
    sub, _, rest = arg.partition(" ")
    sub = sub.lower()
    if sub == "vardas":
        name = rest.strip()
        if name:
            state["discord_name"] = name
            print(f"Discord žinutės bus nuo „AutoPanelė – {name}“.")
        else:
            state.pop("discord_name", None)
            print("Discord žinutėse vėl rodomas panelės vardas iš žaidimo.")
        save_state()
        return
    if sub == "user":
        set_discord_user(rest)
        return
    if sub == "off":
        state["discord_webhook"] = ""  # tuščia – išjungta (numatytasis kanalas nebenaudojamas)
        save_state()
        print("Discord pranešimai išjungti. Vėl įjungti: d <nuoroda>")
    elif arg:
        if not arg.startswith("http") or "/api/webhooks/" not in arg:
            print("Tai neatrodo kaip Discord webhook nuoroda (turi būti .../api/webhooks/...).")
            return
        state["discord_webhook"] = arg
        save_state()
        print("Discord pranešimai įjungti – siunčiama bandomoji žinutė.")
        notify(MSG_CONNECTED)
        ask_discord_user()
    elif webhook_url():
        who = discord_mention()
        print("Discord pranešimai įjungti – siunčiama bandomoji žinutė. "
              + (f"Žymima: {who}" if who else "Žymėjimas neįjungtas (d user <ID>)."))
        notify(test_message(), ping=True)
    else:
        print("Discord pranešimai neįjungti. Discord: kanalo nustatymai → Integrations → Webhooks → "
              "New Webhook → Copy Webhook URL, tada čia: d <nuoroda>")


def day_hype(day_name):
    """Viena linksma eilutė apie vakar surinktus taškus, palyginus su vidurkiu."""
    days = stats.get("days", {})
    exp = days.get(day_name, {}).get("earn_exp", 0)
    if not exp:
        return ""
    earlier = [d for name, d in sorted(days.items()) if name < day_name and d][-30:]
    avg = sum(d.get("earn_exp", 0) for d in earlier) / len(earlier) if earlier else 0
    text = f"{fmt(exp)} {lt_plural(exp, 'taškas', 'taškai', 'taškų')}"
    if not avg:
        return MSG_DAY_FIRST.format(exp=text)
    diff = round(100 * (exp - avg) / avg)
    return (MSG_DAY_UP if diff >= 0 else MSG_DAY_DOWN).format(exp=text, diff=abs(diff))


def daily_facts(day_name, broken=()):
    """Drama Club: dienos skaičiai įvykio eilutei (tik žaidimo statistika – jokių prisijungimo duomenų)."""
    try:
        day = stats.get("days", {}).get(day_name) or {}
        total = stats.get("total", {})
        facts = {"day": day_name}
        for key, short in (("earn_exp", "exp"), ("earn_emerald", "emeralds"), ("earn_dollars", "dollars"),
                           ("earn_keys", "keys"), ("arena_wins", "wins"), ("arena_losses", "losses"),
                           ("quests", "quests")):
            if day.get(key):
                facts[short] = round(day[key])
        if "wins" in facts or "losses" in facts:
            facts.setdefault("wins", 0)
            facts.setdefault("losses", 0)
            facts["fights"] = facts["wins"] + facts["losses"]
        if saved_presses(day):
            facts["clicks"] = saved_presses(day)
        earlier = [d for name, d in sorted(stats.get("days", {}).items()) if name < day_name and d][-30:]
        if earlier:  # palyginimui: ankstesnių dienų mediana (ne išgalvotas „įprastas“ lygis)
            facts["base_days"] = len(earlier)
            for key, short in (("earn_dollars", "med_dollars"), ("earn_exp", "med_exp")):
                values = sorted(d.get(key, 0) for d in earlier)
                facts[short] = round(values[len(values) // 2])
        streak = (state.get("arena_streak") or {}).get("days", {}).get(day_name) or {}
        for key in ("best_win", "worst_loss", "comebacks", "comeback_after", "night"):
            if streak.get(key):
                facts[key] = streak[key]
        if header.get("level"):
            facts["level"] = header["level"]
        if state.get("league_pos"):
            facts["league_pos"] = state["league_pos"]
        facts["tot_wins"] = round(total.get("arena_wins", 0))
        facts["tot_clicks"] = round(saved_presses(total))
        facts["tot_dollars"] = round(total.get("earn_dollars", 0))
        facts["uptime_h"] = round((time.time() - STARTED_AT) / 3600, 1)
        if broken:
            facts["records"] = [label for label, _, _ in broken[:3]]
        return facts
    except Exception as e:
        log.debug("Dienos įvykio eilutė nesudaryta: %s", e)
        return {"day": day_name}


def daily_discord_message(day_name, summary, broken=()):
    records = [random.choice(MSG_RECORD).format(what=label, v=fmt(v), old=fmt(old)) for label, v, old in broken[:2]]
    parts = [random.choice(MSG_DAY_HEAD), "```\n" + summary + "\n```", day_hype(day_name), *records, car_reminder()]
    return "\n".join(p for p in parts if p)


# ----------------------------------------------------------------------------
# Ar viskas gerai: užduotys, kurios vis nepavyksta, ir robotas, kuris nieko neveikia
# ----------------------------------------------------------------------------
class WarningCounter(logging.Handler):
    """Skaičiuoja užduočių įspėjimus (tik pagrindinėje gijoje – ne Discord ar kitų gijų)."""
    def __init__(self):
        super().__init__(logging.WARNING)
        self.n = 0

    def emit(self, record):
        if record.threadName == "MainThread":
            self.n += 1


warn_counter = WarningCounter()
task_fails = {}            # užduotis -> kiek kartų iš eilės nepavyko
progress = {"t": time.time()}   # kada paskutinį kartą gauta taškų ar išleista energijos


def note_task_result(name, failed):
    fails = task_fails.get(name, 0) + 1 if failed else 0
    if not failed and task_fails.get(name, 0) >= TASK_FAIL_ALERT:
        log.info("Užduotis „%s“ vėl veikia.", name)
        pass  # tik žurnale – Discord'e pranešama tik apie problemas
    task_fails[name] = fails
    if fails == TASK_FAIL_ALERT:
        log.warning("Užduotis „%s“ nepavyksta jau %d kartus iš eilės – gal pasikeitė žaidimas?", name, fails)
        notify_problem(MSG_TASK_FAILING, task=name, n=fails)


def mark_progress():
    progress["t"] = time.time()


def stuck_watchdog():
    """
    Atskira gija: jei STUCK_ALERT_HOURS val. nėra nei taškų, nei išleistos energijos – pažymi Discord'e
    (veikia ir tada, kai užduotis „pakibo“). Pauzė ir kompiuterio miegas laikas neskaičiuojami.
    """
    last_tick, alerted = time.time(), False
    while not ctl.quit:
        time.sleep(60)
        now = time.time()
        if now - last_tick > 5 * 60 or ctl.paused or not ({"dvikovos", "konkursas"} & set(ctl.enabled)):
            mark_progress()  # kompiuteris miegojo, pristabdyta arba nėra ką stebėti
        last_tick = now
        idle = now - progress["t"]
        if idle >= STUCK_ALERT_HOURS * 3600 and not alerted:
            alerted = True
            log.warning("Jau %d val. nėra nei taškų, nei išleistos energijos – gal kas nors užstrigo?", idle // 3600)
            notify_problem(MSG_STUCK, hours=int(idle // 3600))
        elif idle < STUCK_ALERT_HOURS * 3600 and alerted:
            alerted = False
            log.info("Robotas vėl dirba.")
            pass  # tik žurnale – Discord'e pranešama tik apie problemas


# ----------------------------------------------------------------------------
# Neleisti kompiuteriui užmigti (Windows), kol juo kas nors naudojasi
# ----------------------------------------------------------------------------
def keep_awake_loop():
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    kernel32, user32 = ctypes.windll.kernel32, ctypes.windll.user32
    awake = None
    while not ctl.quit:
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        idle = 0.0
        if user32.GetLastInputInfo(ctypes.byref(info)):
            idle = ((kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000
        want = idle < KEEP_AWAKE_MAX_IDLE_HOURS * 3600
        if want != awake:
            kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if want else 0))
            if awake is not None and not want:
                log.info("Kompiuteris nenaudotas %d val. – jam leidžiama užmigti.", KEEP_AWAKE_MAX_IDLE_HOURS)
            elif awake is not None:
                log.info("Kompiuteris vėl naudojamas – neleidžiama užmigti, kol robotas veikia.")
            awake = want
        time.sleep(60)
    kernel32.SetThreadExecutionState(ES_CONTINUOUS)


def full_report():
    """Išsami statistika: laikas, arena, uždarbis pagal šaltinį, uždarbis per valandą, veiksmai."""
    save_stats()  # atnaujina bendrą veikimo laiką
    total, sess = stats["total"], session_stats
    sess_sec = time.monotonic() - session_started
    total_sec = total.get("runtime_sec", 0)
    w = 42
    head = f"{'':<{w}}{'Šią sesiją':>15}{'Iš viso':>15}"
    line = "-" * len(head)

    def row(label, a, b):
        return f"  {label:<{w - 2}}{a:>15}{b:>15}"

    out = ["", "=" * len(head), "VISA STATISTIKA".center(len(head)), "=" * len(head), head]

    out += ["Laikas", row("Robotas veikė", fmt_duration(sess_sec), fmt_duration(total_sec)),
            row("Skaičiuojama nuo", "", stats.get("since", "?"))]
    summary = level_summary()
    if summary:
        out += ["", "  " + summary]
    out.append(line)

    earn_keys = [k for k in EARN_SHORT] + sorted(
        k for k in total if k.startswith("earn_") and k not in EARN_SHORT)
    earn_name = lambda k: EARN_SHORT.get(k, k[5:])

    # Arena
    fights_s = sess.get("arena_wins", 0) + sess.get("arena_losses", 0)
    fights_t = total.get("arena_wins", 0) + total.get("arena_losses", 0)
    pct = lambda wins, n: f"{round(100 * wins / n)} %" if n else "–"
    out += ["Arena",
            row("Dvikovos (arenos energija)", fmt(sess.get("arena", 0)), fmt(total.get("arena", 0))),
            row("Pergalės", fmt(sess.get("arena_wins", 0)), fmt(total.get("arena_wins", 0))),
            row("Pralaimėjimai", fmt(sess.get("arena_losses", 0)), fmt(total.get("arena_losses", 0))),
            row("Pergalių dalis", pct(sess.get("arena_wins", 0), fights_s),
                pct(total.get("arena_wins", 0), fights_t))]

    def arena_earned(book, key):
        return sum(book.get(src, {}).get(key, 0) for src in ("arena_win", "arena_loss"))
    for key in earn_keys:
        a, b = arena_earned(session_by_source, key), arena_earned(stats["by_source"], key)
        if a or b:
            out.append(row(f"Vidutiniškai per dvikovą: {earn_name(key)}",
                           fmt_dec(a / fights_s) if fights_s else "–",
                           fmt_dec(b / fights_t) if fights_t else "–"))
    out.append(line)

    bw_s, bn_s = sess.get("bp_wr_wins", 0), sess.get("bp_wr_entries", 0)
    bw_t, bn_t = bp_win_rate()
    if bn_t or total.get("bp_wins"):
        out += ["Grožio konkursas",
                row("Dalyvavimai (leidimai)", fmt(sess.get("bp_compete", 0)), fmt(total.get("bp_compete", 0))),
                row("Pergalės", fmt(sess.get("bp_wins", 0)), fmt(total.get("bp_wins", 0))),
                row("Pergalių dalis", pct(bw_s, bn_s) + (f" ({fmt(bw_s)}/{fmt(bn_s)})" if bn_s else ""),
                    pct(bw_t, bn_t) + (f" ({fmt(bw_t)}/{fmt(bn_t)})" if bn_t else ""))]
        out.append(line)

    # Uždarbis pagal šaltinį
    out.append("Uždarbis pagal šaltinį")
    sources = list(EARN_SOURCES) + [s for s in stats["by_source"] if s not in EARN_SOURCES]
    for src in sources:
        a_book, b_book = session_by_source.get(src, {}), stats["by_source"].get(src, {})
        for key in earn_keys:
            a, b = a_book.get(key, 0), b_book.get(key, 0)
            if a or b:
                out.append(row(f"{EARN_SOURCES.get(src, src)}: {earn_name(key)}", fmt(a), fmt(b)))
    out.append(row("", "", ""))
    for key in earn_keys:
        if sess.get(key) or total.get(key):
            out.append(row(f"IŠ VISO {earn_name(key)}", fmt(sess.get(key, 0)), fmt(total.get(key, 0))))
    out.append(line)

    # Per valandą
    out.append("Uždarbis per valandą (kol robotas veikia; rodoma po 10 min.)")
    for key in earn_keys:
        if sess.get(key) or total.get(key):
            out.append(row(earn_name(key),
                           fmt_dec(sess.get(key, 0) * 3600 / sess_sec) if sess_sec >= 600 else "–",
                           fmt_dec(total.get(key, 0) * 3600 / total_sec) if total_sec >= 600 else "–"))
    out.append(line)

    # Veiksmai
    out.append("Veiksmai")
    skip = {"arena", "arena_wins", "arena_losses", "bp_wins", "bp_wr_wins", "bp_wr_entries"}
    for key, label in STAT_LABELS.items():
        if key in skip or key.startswith("earn_"):
            continue
        if total.get(key) or sess.get(key):
            out.append(row(label, fmt(sess.get(key, 0)), fmt(total.get(key, 0))))
    out.append(row("Sutaupyta paspaudimų", fmt(saved_presses(sess)), fmt(saved_presses(total))))
    out.append("=" * len(head))
    return "\n".join(out)


def saved_presses(d):
    """Sutaupyti paspaudimai = mygtukų paspaudimai + puslapių atidarymai."""
    return d.get("clicks", 0) + d.get("pages", 0)


def fmt(n):
    if isinstance(n, float):
        if n == int(n):
            n = int(n)
        else:
            return f"{n:,.1f}".replace(",", " ").replace(".", ",")
    return f"{n:,}".replace(",", " ")


# Kas kur išleidžiama (raktas statistikoje -> valiuta). Uždarbis – earn_* raktai.
SPEND_KEYS = {
    "earn_dollars": [("pets_spent", "Augintiniai"), ("cards_dollars", "Laimingosios kortos"),
                     ("mm_dollars", "Mados mašina"), ("boost_dollars", "Populiarumo priedai")],
    "earn_emerald": [("sol_emeralds", "Soliteris"), ("grid_emeralds", "Renginio langeliai"), ("map_emeralds", "Žemėlapis"),
                     ("bf_call_emeralds", "Skambučiai vaikinui"), ("dice_emeralds", "Kauliukai"),
                     ("blocks_emeralds", "Langeliai"), ("slot_emeralds", "Lošimų automatas"),
                     ("board_emeralds", "Lentelė"), ("memory_emeralds", "Atminties žaidimas")],
}
RECORD_KEYS = [("earn_exp", "taškų"), ("earn_emerald", "smaragdų"), ("earn_dollars", "dolerių"), ("earn_keys", "raktų"),
               ("arena_wins", "arenos pergalių"), ("bp_wins", "BP pergalių")]


def update_records(day_name):
    """Atnaujina visų laikų rekordus (dienos saugomos tik 90 d., rekordai – visam laikui). Grąžina pagerintus."""
    day = stats.get("days", {}).get(day_name) or {}
    rec = stats.setdefault("records", {})
    broken = []
    for key, label in RECORD_KEYS:
        v = day.get(key, 0)
        old = rec.get(key)
        if v and (not old or v > old["v"]):
            if old:  # pirmas įrašas – dar ne rekordas
                broken.append((label, v, old["v"]))
            rec[key] = {"v": v, "day": day_name}
    return broken


def day_streak(days):
    """Kiek dienų iš eilės robotas dirbo (skaičiuojama nuo šiandien, o jei šiandien dar nieko – nuo vakar)."""
    d = datetime.strptime(game_day(), "%Y-%m-%d").date()
    if d.isoformat() not in days:
        d -= timedelta(days=1)
    streak = 0
    while d.isoformat() in days:
        streak += 1
        d -= timedelta(days=1)
    return streak


def economy_report():
    """Ekonomika: kiek uždirbta ir išleista (pagal šaltinį), grynasis balansas, rekordai, tendencijos, efektyvumas."""
    save_stats()
    total = stats["total"]
    days = {k: v for k, v in sorted(stats.get("days", {}).items()) if v}
    try:  # „iš viso“ skaičiuojama nuo stats["since"], todėl ir vidurkis per dieną – nuo tos dienos
        n_days = max(1, (datetime.strptime(game_day(), "%Y-%m-%d") - datetime.strptime(stats["since"], "%Y-%m-%d")).days + 1)
    except (KeyError, ValueError):
        n_days = len(days) or 1
    W = 74
    out = ["", "=" * W, "EKONOMIKA".center(W), "=" * W]

    def row(label, *cols):
        return f"  {label:<38}" + "".join(f"{c:>12}" for c in cols)

    def day_sum(names, key):
        return sum(days[d].get(key, 0) for d in names)
    names = list(days)
    last7, prev7 = names[-7:], names[-14:-7]

    out.append(row("", "Iš viso", "Per dieną", "Pask. 7 d."))
    for cur, label in (("earn_dollars", "Doleriai"), ("earn_emerald", "Smaragdai"), ("earn_keys", "Raktai"),
                       ("earn_exp", "Taškai")):
        earned = total.get(cur, 0)
        spends = SPEND_KEYS.get(cur, [])
        spent = sum(total.get(k, 0) for k, _ in spends)
        out.append(f"{label}")
        out.append(row("uždirbta", fmt(earned), fmt_dec(earned / n_days), fmt(day_sum(last7, cur))))
        for src, book in stats.get("by_source", {}).items():
            if book.get(cur):
                out.append(row(f"  iš jų: {EARN_SOURCES.get(src, src)}", fmt(book[cur]), "", ""))
        if spends:
            for k, name in spends:
                if total.get(k):
                    out.append(row(f"išleista: {name}", fmt(total[k]), fmt_dec(total[k] / n_days),
                                   fmt(day_sum(last7, k))))
            net = earned - spent
            net7 = day_sum(last7, cur) - sum(day_sum(last7, k) for k, _ in spends)
            out.append(row("GRYNAI", ("+" if net >= 0 else "") + fmt(round(net, 1)),
                           ("+" if net >= 0 else "") + fmt_dec(net / n_days), ("+" if net7 >= 0 else "") + fmt(round(net7, 1))))
            if earned and spent:
                out.append(f"    (išleidžiama {round(100 * spent / earned)} % to, kas uždirbama)")
    fp_in, fp_out = total.get("fp_gained", 0), total.get("fp_spent", 0)
    if fp_in or fp_out:
        out += ["Mados taškai", row("gauta / išleista", fmt(fp_in), fmt(fp_out), "")]
    out.append("-" * W)

    # Efektyvumas
    out.append("Efektyvumas")
    fights = total.get("arena_wins", 0) + total.get("arena_losses", 0)
    if fights:
        out.append(row("Arena: pergalių dalis", f"{round(100 * total.get('arena_wins', 0) / fights)} %", "", ""))
    bw, bn = bp_win_rate()
    if bn:
        b7w, b7n = day_sum(last7, "bp_wr_wins"), day_sum(last7, "bp_wr_entries")
        out.append(row("BP: pergalių dalis (viso / 7 d.)", f"{round(100 * bw / bn)} %",
                       f"{round(100 * b7w / b7n)} %" if b7n else "–", ""))
    if total.get("sol_gifts"):
        out.append(row("Soliteris: smaragdų už dovaną", fmt_dec(total.get("sol_emeralds", 0) / total["sol_gifts"]), "", ""))
    if total.get("cards_items"):
        out.append(row("Kortos: dolerių už drabužį", fmt(round(total.get("cards_dollars", 0) / total["cards_items"])), "", ""))
    if total.get("map_found"):
        out.append(row("Žemėlapis: smaragdų už daiktą", fmt_dec(total.get("map_emeralds", 0) / total["map_found"]), "", ""))
    if total.get("mm_lines"):
        out.append(row("Mados mašina: dolerių už liniją", fmt(round(total.get("mm_dollars", 0) / total["mm_lines"])), "", ""))
    if total.get("bf_calls"):
        out.append(row("Vaikinas: širdelių iš skambučių", fmt(total["bf_calls"]), "", ""))
    for kind, label in (("arena", "Arena"), ("bp", "BP")):
        k = f"energy_wasted_{kind}"
        if total.get(k) or day_sum(last7, k):
            out.append(row(f"{label}: prarasta energijos (viso / 7 d.)", fmt(round(total.get(k, 0))),
                           fmt(round(day_sum(last7, k))), ""))
    rt = total.get("runtime_sec", 0)
    if rt >= 3600:
        out.append(row("Robotas veikė", fmt_duration(rt), "", ""))
        out.append(row("Sutaupyta paspaudimų", fmt(saved_presses(total)), "", ""))
    out.append("-" * W)

    # Tendencija: paskutinės 7 d. prieš ankstesnes 7 d.
    if prev7:
        out.append("Tendencija (pask. 7 d. vidurkis prieš ankstesnių 7 d.)")
        for key, label in (("earn_exp", "Taškai"), ("earn_emerald", "Smaragdai"), ("earn_dollars", "Doleriai"),
                           ("earn_keys", "Raktai")):
            a, b = day_sum(last7, key) / len(last7), day_sum(prev7, key) / len(prev7)
            if a or b:
                arrow = "–" if not b else (("▲ +" if a >= b else "▼ ") + f"{round(100 * (a - b) / b)} %")
                out.append(row(label, fmt_dec(a), fmt_dec(b), arrow))
        out.append("-" * W)

    # Rekordai
    rec = stats.get("records", {})
    if days:
        out.append("Geriausios dienos (visų laikų rekordai)")
        for key, label in RECORD_KEYS:
            best = rec.get(key)
            cand = max(((d, v.get(key, 0)) for d, v in days.items()), key=lambda x: x[1])
            if not best or cand[1] > best["v"]:
                best = {"v": cand[1], "day": cand[0]}
            if best["v"]:
                out.append(row(f"Daugiausiai {label}", fmt(best["v"]), best["day"], ""))
        streak = day_streak(days)
        out.append(row("Dienų iš eilės be pertraukos", fmt(streak), "", ""))
        out.append(row(f"Statistika renkama nuo {stats.get('since', '?')}", f"{fmt(n_days)} d.", "", ""))
    out.append("=" * W)
    return "\n".join(out)


def stats_report():
    total = stats["total"]
    head = f"{'Statistika':<42}{'Šią sesiją':>12}{'Iš viso':>12}"
    lines = ["", head, "-" * len(head)]
    extra = {k: f"Uždirbta: {k[5:]}" for k in total if k.startswith("earn_") and k not in STAT_LABELS}
    for key, label in {**STAT_LABELS, **extra}.items():
        if total.get(key) or session_stats.get(key):
            lines.append(f"{label:<42}{fmt(session_stats.get(key, 0)):>12}{fmt(total.get(key, 0)):>12}")
    lines.append("-" * len(head))
    lines.append(f"{'Sutaupyta paspaudimų':<42}{fmt(saved_presses(session_stats)):>12}"
                 f"{fmt(saved_presses(total)):>12}")
    lines.append(f"(„Iš viso“ skaičiuojama nuo {stats.get('since', '?')})")
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# Pagalbinės funkcijos puslapiui
# ----------------------------------------------------------------------------
def open_page(page, path, quiet=False):
    if not quiet:
        log.info("Atidaroma %s", path)
    page.goto(BASE_URL + path, wait_until="domcontentloaded")
    if not on_game_site(page):
        raise SessionExpired(page.url)
    read_header(page)
    if not quiet:
        count("pages")
    random_delay()
    if "/events/" in path or path.startswith("/calendar"):
        close_deal_popup(page)  # renginio pasiūlymo langas uždengia žaidimo lentą


HEADER_JS = """() => {
    const q = s => document.querySelector(s);
    const energy = cls => { const e = q('.icon-energy-wrap.' + cls);
        return e ? {now: +e.dataset.ladyEnergy, max: +e.dataset.maxEnergy, next: +e.dataset.timeFull} : null; };
    const lvl = q('[data-remaining-exp-to-level]'), cur = q('#current-level');
    const txt = s => { const e = q(s); return e ? e.textContent.trim() : null; };
    const badge = s => { const e = q(s); if (!e) return null;
        return /\\b(hidden|display-none)\\b/.test(e.className) ? 0 : (parseInt(e.textContent) || 0); };
    return {arena: energy('energy-arena'), bp: energy('energy-bp'),
            exp_left: lvl ? +lvl.dataset.remainingExpToLevel : null,
            level: cur ? parseInt(cur.textContent) : null,
            name: txt('#lady-name-container'),
            emeralds: txt('#player-emeralds'), dollars: txt('#player-dollars'), diamonds: txt('#player-credits'),
            fp: (() => { const b = q('#open-popularity-popup'); return b ? +b.dataset.fashionPoints : null; })(),
            quests: badge("button[data-perm='daily_quests'] .claim-rewards-indicator"),
            daily: badge("button[data-perm='rewards_daily'] .claim-rewards-indicator"),
            ach: (() => { const b = q("[data-perm='achievements_reward']"); if (!b) return null;
                const i = b.querySelector('[class*=indicator], [class*=badge], [class*=notification]')
                       || (b.parentElement && b.parentElement.querySelector('[class*=indicator], [class*=badge], [class*=notification]'));
                if (!i || !i.getClientRects().length || /\\b(hidden|display-none)\\b/.test(i.className)) return 0;
                return parseInt(i.textContent) || 1; })(),
            season_claim: badge("button[data-perm='fashion_seasons'] .claim-rewards-indicator"),
            season: (() => { const b = q("button[data-perm='fashion_seasons'] .progress-bar");
                             return b ? {now: +b.dataset.currentProgress, need: +b.dataset.progressNeeded} : null; })()};
}"""


def read_header(page):
    """Perskaito puslapio viršų (energija, lygis, valiutos) – jis yra beveik kiekviename puslapyje."""
    try:
        h = page.evaluate(HEADER_JS)
    except PlaywrightError:
        return
    if h.get("level") is None and h.get("arena") is None:
        return
    name = (h.get("name") or "").strip()
    if name and len(name) <= 40 and state.get("lady_name") != name:
        state["lady_name"] = name  # Discord žinutėse rodoma, kieno robotas
        save_state()
    old_level, old_left = header.get("level"), header.get("exp_left")
    lvl, left = h.get("level"), h.get("exp_left")
    if old_level and lvl and lvl > old_level:
        log.info("*** Pasiektas %d lygis! ***", lvl)
        text = random.choice(MSG_LEVEL).format(lvl=lvl)
        if left:
            text += "\n" + MSG_LEVEL_NEXT.format(nxt=lvl + 1,
                                                 left=f"{fmt(left)} {lt_plural(left, 'taškas', 'taškai', 'taškų')}")
        notify(text, event="level", facts={"level": lvl})
        count("levels", lvl - old_level, quiet=True)
        mark_progress()
    elif old_level == lvl and old_left is not None and left is not None and left < old_left:
        exp_log = [x for x in state.get("exp_log", []) if time.time() - x[0] <= 48 * 3600]
        exp_log.append([time.time(), old_left - left])
        state["exp_log"] = exp_log
        save_state()
        mark_progress()
    # Sezono prizai: pranešama tik kai jų padaugėja (įsimenama, todėl nekartojama paleidus iš naujo
    # ar atidarius puslapį be šio ženkliuko); kai atsiimi – skaičius vėl sumažėja ir kitą kartą bus pranešta
    claim = h.get("season_claim")
    if claim is not None and "sezonas" not in ctl.enabled:
        told = state.get("season_notified", 0)
        if claim > told:
            log.info("Sezone galima atsiimti prizų (%d) – atsiimk ranka arba įjunk „u sezonas“.", claim)
            notify(random.choice(MSG_SEASON).format(n=claim, prizai=lt_plural(claim, "prizas", "prizai", "prizų")), event="reward", facts={"count": claim})
        if claim != told:
            state["season_notified"] = claim
            save_state()
    if h.get("fp") is not None and header.get("fp") is not None and h["fp"] > header["fp"]:
        count("fp_gained", h["fp"] - header["fp"], quiet=True)
    try:
        energy_learn_header(h)
        energy_watch(h)
    except Exception as e:  # matavimas – tik pagalba planavimui, klaida neturi trukdyti
        log.debug("energy_learn_header: %s", e)
    h["t"] = time.monotonic()
    header.clear()
    header.update(h)


def fresh_header(page, max_age=90):
    """Naujausia viršaus informacija; jei sena – tyliai atidaromas welcome.php."""
    if not header or time.monotonic() - header.get("t", 0) > max_age:
        open_page(page, "/welcome.php", quiet=True)
    return header


def exp_rate_per_hour():
    """Tikras taškų tempas per paskutines 48 val. (iš lygio juostos, visi šaltiniai kartu)."""
    recent = [x for x in state.get("exp_log", []) if time.time() - x[0] <= 48 * 3600]
    if len(recent) < 3:
        return None
    hours = (recent[-1][0] - recent[0][0]) / 3600
    return sum(g for _, g in recent[1:]) / hours if hours >= 1 else None


def level_summary():
    lvl, left = header.get("level"), header.get("exp_left")
    if lvl is None or left is None:
        return None
    text = f"Lygis {lvl}: iki {lvl + 1} trūksta {fmt(left)} taškų"
    total = stats["total"]
    fights = total.get("arena_wins", 0) + total.get("arena_losses", 0)
    arena_exp = sum(stats["by_source"].get(src, {}).get("earn_exp", 0) for src in ("arena_win", "arena_loss"))
    if fights >= 3 and arena_exp:
        need = math.ceil(left / (arena_exp / fights))
        text += f" ≈ {need} dvikovų (~{fmt_duration(need * ENERGY_POINT_MIN * 60)} vien iš arenos energijos)"
    rate = exp_rate_per_hour()
    if rate:
        text += f"; tikru tempu ({fmt_dec(rate)} taško/val.) ~{fmt_duration(left / rate * 3600)}"
    return text


def on_game_site(page):
    """Ar esame žaidime (o ne, pvz., ladypopular.com/?session_expired=true)."""
    return (urlparse(page.url).hostname == urlparse(BASE_URL).hostname
            and "session_expired" not in page.url)


def wait_for(page, selector, timeout=ELEMENT_TIMEOUT, poll=0.5):
    """Laukia, kol atsiras elementas. Grąžina True/False, o ne kabo amžinai."""
    waited = 0.0
    while waited < timeout:
        if page.query_selector(selector):
            return True
        nap(poll)
        waited += poll
    return page.query_selector(selector) is not None


def number(page, selector):
    """Pirmas skaičius elemento tekste ("5/10" -> 5, "1 234" -> 1234). None, jei elemento nėra."""
    el = page.query_selector(selector)
    if not el:
        return None
    text = re.sub(r"[\s .,]", "", el.text_content() or "")
    m = re.search(r"\d+", text)
    return int(m.group()) if m else 0


def text_of(page, selector):
    el = page.query_selector(selector)
    return (el.text_content() or "").strip() if el else ""


def press(el):
    """Spaudžia kaip originalus skriptas (element.click()), todėl veikia ir paslėpti <area> elementai."""
    el.evaluate("el => el.click()")
    count("clicks")


def playwright_reason(e):
    """Iš Playwright klaidos – paskutinė „laukimo“ eilutė (pvz. „... intercepts pointer events“, „element is not
    stable“), kad žurnale būtų matyti, KAS trukdė, o ne vien „Timeout 30000ms exceeded“."""
    lines = [ln.strip(" -=") for ln in str(e).splitlines()[1:] if ln.strip(" -=")]
    lines = [ln for ln in lines if not ln.lower().startswith("call log")]
    return "; ".join(lines[-2:])[:240] if lines else ""


def mouse_click(el, wait=4000):
    """Tikras pelės paspaudimas (žaidimams, kurie klauso pelės, o ne el.click()). Jei elementas nenustoja judėti
    (pvz. žaidimas jį „pulsuoja“ kaip užuominą) ar jį kažkas dengia, po kelių sekundžių spaudžiama vis tiek –
    vietoje 30 s laukimo ir „Timeout“ klaidos."""
    try:
        el.click(timeout=wait)
    except PlaywrightError as e:
        if "Timeout" not in str(e):
            raise
        try:
            if close_deal_popup(el.owner_frame().page):  # gal elementą dengia pasiūlymo langas
                el.click(timeout=wait)
                return
        except PlaywrightError:
            pass
        el.click(timeout=wait, force=True)


def click(page, selector):
    el = page.query_selector(selector)
    if not el:
        return False
    press(el)
    return True


def mark_existing(page, selector, only_visible=False):
    """Pažymi jau esamus elementus, kad vėliau būtų galima atskirti naujai atsiradusius."""
    page.evaluate(
        """([sel, onlyVisible]) => document.querySelectorAll(sel).forEach(e => {
               if (!onlyVisible || e.getClientRects().length > 0) e.setAttribute('data-ap-old', '1');
           })""",
        [selector, only_visible],
    )


def new_elements(page, selector, timeout=10):
    """Laukia naujai atsiradusių (nepažymėtų) matomų elementų."""
    sel = f"{selector}:not([data-ap-old])"
    waited = 0.0
    while True:
        found = [e for e in page.query_selector_all(sel)
                 if e.evaluate("e => e.getClientRects().length > 0")]
        if found or waited >= timeout:
            return found
        nap(0.5)
        waited += 0.5


def spend(page, counter, button, keep, label, after_click=None, stat=None, before_click=None):
    """
    Spaudžia `button`, kol skaičius `counter` didesnis už `keep`.
    Jei skaičius nustoja keistis – vieną kartą perkrauna puslapį, paskui nutraukia,
    todėl niekada nesisuka amžinai. Grąžina paspaudimų skaičių.
    """
    clicks = stalls = 0
    reloaded = False
    value = number(page, counter) or 0
    while value > keep and clicks < MAX_CLICKS:
        if before_click:
            before_click()
        if not click(page, button):
            log.info("%s: mygtukas nerastas, stabdoma.", label)
            want_html()
            break
        clicks += 1
        if stat:
            count(stat)
        else:
            log.info("%s (%d)", label, clicks)
        random_delay()
        if after_click:
            after_click()
        new_value = number(page, counter)
        if new_value is None:
            new_value = value  # skaičius trumpam dingo – laikoma, kad nepasikeitė
        if new_value < value:
            stalls = 0
            mark_progress()  # energija / leidimai tikrai išleisti
        else:
            stalls += 1
            if stalls >= STALL_LIMIT:
                if reloaded:
                    log.warning("%s: skaičius įstrigo ties %d, šiam ratui baigiama.", label, new_value)
                    break
                log.info("%s: skaičius nesikeičia, perkraunamas puslapis.", label)
                page.reload(wait_until="domcontentloaded")
                wait_for(page, counter)
                reloaded = True
                stalls = 0
                new_value = number(page, counter) or 0
        value = new_value
    return clicks


# ----------------------------------------------------------------------------
# Užduotys
# ----------------------------------------------------------------------------
def energy_wait(snap, left):
    """
    Po kiek sekundžių energijos vėl bus maks. − ENERGY_GAP. snap – viršaus energija apsilankymo pradžioje
    ({now, max, next, t}: next – sekundės iki kito taško tuo metu), left – kiek energijos liko po apsilankymo.
    """
    if not snap or not snap.get("max"):
        return None
    point = regen_sec(snap.get("kind"))
    energy_remember(snap.get("kind"), left)
    target = max(1, snap["max"] - ENERGY_GAP)
    need = target - (left or 0)
    if need <= 0:
        return 60
    # pilna energija – laikmatis pradeda eiti tik išleidus pirmą tašką (apsilankymo pradžioje)
    first = point if snap.get("now", 0) >= snap["max"] or not snap.get("next") else min(snap["next"], point)
    nxt = first - (time.monotonic() - snap.get("t", time.monotonic()))
    while nxt <= 0:
        nxt += point
    # saugiklis: energija gali būti gauta ir kitaip (prizai, pirkiniai, sezono premija) – ne rečiau nei kas tiek
    return max(60, min(ENERGY_MAX_WAIT_MIN * 60, nxt + (need - 1) * point))


ENERGY_NAMES = {"arena": "Arenos", "bp": "BP"}


def regen_sec(kind):
    """Kas kiek sekundžių atsistato 1 energijos taškas – išmokta iš viršaus parodymų (numatyta ENERGY_POINT_MIN)."""
    est = (state.get("regen") or {}).get(kind) or []
    return sorted(est)[len(est) // 2] if est else ENERGY_POINT_MIN * 60


def energy_remember(kind, left):
    """Po apsilankymo energija išleista – atsistatymo matavimas pradedamas iš naujo."""
    energy_track.pop(kind, None)


energy_track = {}   # paskutinis viršaus energijos parodymas: {kind: {now, next, t}}
ENERGY_TASKS = {"arena": "dvikovos", "bp": "konkursas"}
energy_watch_fired = {}


def energy_watch(h):
    """
    Viršus matomas beveik kiekviename puslapyje (o po prizų – perskaitomas specialiai): jei arenos ar BP energijos
    jau ≥ 75 % maks. (be priedo – 8 iš 10, su priedu – 15 iš 20), pvz. gavus prizų ar pasibaigus priedui,
    atitinkama užduotis perkeliama į „dabar“, kad energija neužsistovėtų pilna.
    """
    now = time.time()
    for kind, task in ENERGY_TASKS.items():
        e = h.get(kind)
        if not e or not e.get("max") or e.get("now") is None or task not in ctl.enabled:
            continue
        if kind == "arena" and e["now"] <= arena_keep():
            continue  # taupoma mašinos priedui – arena dabar nekviečiama
        if kind == "arena" and state.get("league_off_since"):
            continue  # lyga nevyksta – arenos neskubinti
        if (e["now"] >= min(e["max"] - ENERGY_GAP, math.ceil(e["max"] * ENERGY_WATCH_SHARE))
                and schedule.get(task, 0) > now + 60
                and now - energy_watch_fired.get(task, 0) > 20 * 60):  # ne dažniau nei kas 20 min.
            energy_watch_fired[task] = now
            schedule[task] = now
            log.info("%s energijos jau %d/%d – %s perkeliama į dabar.", ENERGY_NAMES.get(kind, kind),
                     e["now"], e["max"], task)


def energy_count_waste(kind, last, e, t):
    """
    Kol energijos yra maks. ar daugiau, ji neatsistato – tas laikas „prarastas“. Iš dviejų viršaus parodymų
    įvertinama, kiek taškų taip prarasta (energy_wasted_arena / energy_wasted_bp). Tarp parodymų energija neišleista
    (užduotys po išleidimo pradeda matavimą iš naujo), todėl skaičiuojama tik ramiu laikotarpiu.
    """
    if not last or not e.get("max") or e["now"] < e["max"]:
        return
    point = regen_sec(kind)
    if last["now"] >= e["max"]:
        full_since = last["t"]  # jau anksčiau buvo pilna
    else:  # tarp parodymų pasiekė maksimumą: kito taško laikas + likę taškai
        full_since = last["t"] + (last["next"] or point) + (e["max"] - last["now"] - 1) * point
    lost = min(t - full_since, 12 * 3600) / point
    if lost >= 0.1:
        count(f"energy_wasted_{kind}", round(lost, 1), quiet=True)
        if lost >= 1:
            log.info("%s energija stovėjo pilna (%d/%d) – prarasta ~%s %s atsistatymo.", ENERGY_NAMES.get(kind, kind),
                     e["now"], e["max"], fmt_dec(lost), lt_plural(round(lost), "taškas", "taškai", "taškų"))


def energy_learn_header(h):
    """
    Iš dviejų viršaus parodymų apskaičiuoja, kas kiek atsistato 1 energijos taškas: per dt atsistatė k taškų,
    o data-time-full – sekundės iki kito taško, tad k·I = dt − next₁ + next₂. Matuojama tik kai tarp parodymų
    energija neišleista (užduotys po išleidimo matavimą pradeda iš naujo) ir nepasiekė maksimumo.
    Saugomos 7 paskutinės reikšmės, naudojama mediana – prizai ar pirkiniai (staigus šuolis) jos nesugadina.
    """
    t = time.monotonic()
    for kind in ("arena", "bp"):
        e = h.get(kind)
        if not e or e.get("now") is None:
            continue
        last = energy_track.get(kind)
        energy_count_waste(kind, last, e, t)
        energy_track[kind] = {"now": e["now"], "next": e.get("next") or 0, "t": t}
        if not last or not e.get("max") or e["now"] >= e["max"] or not e.get("next") or not last["next"]:
            continue
        k, dt = e["now"] - last["now"], t - last["t"]
        if k < 1 or dt > 3 * 3600:
            continue
        sec = (dt - last["next"] + e["next"]) / k
        if not 60 <= sec <= 1800:
            continue
        old = regen_sec(kind)
        est = ((state.get("regen") or {}).get(kind) or [])[-6:] + [round(sec)]
        state.setdefault("regen", {})[kind] = est
        save_state()
        new = regen_sec(kind)
        if abs(new - old) >= 60:
            log.info("%s energija atsistato po 1 kas ~%s (maks. %d) – pagal tai planuojami apsilankymai.",
                     ENERGY_NAMES.get(kind, kind), fmt_duration(new), e["max"])


def energy_snapshot(kind):
    e = header.get(kind)
    if not e:
        return None
    return dict(e, t=header.get("t", time.monotonic()), kind=kind)


def arena_keep():
    """
    Kiek arenos energijos palikti nepanaudotos artėjant mašinos priedui. Laikoma tiek, kad iki priedo pradžios
    energija atsistatytų iki maks.−1: (maks.−1) − taškų, kurie dar spės atsistatyti (suapvalinta į viršų). Pvz. maks.
    10, taškas kas 10 min., priedas po 1 val. – laikoma 3, priedo pradžioje bus 9. Taip energija niekada nepasiekia
    maks. anksčiau laiko ir atsistatymas nesustoja. Aktyvavus priedą – išleidžiama visa. Jei taupyti nereikia – 0.
    """
    car = state.get("car") or {}
    if not (CAR_AUTO_ACTIVATE and CAR_BANK_ARENA) or "masina" not in ctl.enabled:
        return 0
    now = time.time()
    if car.get("active_until", 0) > now:
        return 0
    ready_at = now if car.get("ready") else car.get("ready_at")
    if not ready_at:
        return 0
    e = header.get("arena") or {}
    maxe = e.get("max") or 10
    return max(0, maxe - 1 - arena_points_until(max(0, ready_at - now)))


def arena_points_until(sec):
    """Kiek arenos energijos taškų atsistatys per sec sekundžių. Tiksliai – pagal žaidimo laikmatį „kitas taškas po“."""
    point = regen_sec("arena")
    e = header.get("arena") or {}
    nxt = e.get("next")
    if nxt and e.get("now") is not None and e["now"] < (e.get("max") or 0) and header.get("t"):
        nxt -= time.monotonic() - header["t"]
        if 0 < nxt <= point:
            return 0 if nxt > sec else 1 + int((sec - nxt) // point)
    return int(sec // point)  # laikmatis nežinomas – be dalinio taško


def arena_keep_wait():
    """Taupant priedui: po kiek sekundžių vėl ateiti į areną – priedo pradžioje, bet ne rečiau nei ENERGY_MAX_WAIT_MIN."""
    car = state.get("car") or {}
    left = (car.get("ready_at") or time.time()) - time.time()
    return int(max(5 * 60, min(ENERGY_MAX_WAIT_MIN * 60, left)))


LEAGUE_OFF_WINDOWS = []          # neprivaloma: [(savaitės diena 0=pirm., "HH:MM", "HH:MM"), ...] – kada arenos lyga neveikia
LEAGUE_RECHECK_MIN = 15          # lyga nevyksta: tikrinti kas tiek minučių (energijos neeikvojama)
LEAGUE_MAX_PAUSE_MIN = 90        # ...bet niekada ilgiau nei tiek iš eilės
LEAGUE_JS = r"""() => {
    // Arenos lygos juosta: onclick="...ContestsPopup('ARENA', {status, contest_id, league, time_left(s), ...})"
    const el = [...document.querySelectorAll('[onclick*="ContestsPopup"]')]
        .find(e => /ContestsPopup\(\s*['"]ARENA/.test(e.getAttribute('onclick') || ''));
    const timer = document.querySelector('.league-icon-timer');
    if (!el) return {found: false, timer: timer ? timer.textContent.trim() : null};
    const m = (el.getAttribute('onclick') || '').match(/ContestsPopup\(\s*['"]ARENA['"]\s*,\s*(\{.*\})\s*\)/s);
    let data = null;
    try { data = m ? JSON.parse(m[1]) : null; } catch (e) {}
    return {found: true, data, timer: timer ? timer.textContent.trim() : null};
}"""


def league_window_left(now=None):
    """Sekundės iki rankiniu būdu nurodyto lygos pertraukos pabaigos (LEAGUE_OFF_WINDOWS) arba 0."""
    now = now or datetime.now()
    for day, start, end in LEAGUE_OFF_WINDOWS:
        try:
            h1, m1 = map(int, start.split(":"))
            h2, m2 = map(int, end.split(":"))
        except ValueError:
            continue
        begin = (now - timedelta(days=(now.weekday() - day) % 7)).replace(hour=h1, minute=m1, second=0, microsecond=0)
        finish = begin.replace(hour=h2, minute=m2)
        if finish <= begin:
            finish += timedelta(days=1)
        if begin <= now < finish:
            return (finish - now).total_seconds()
    return 0


def league_break(page):
    """
    Savaitinė arenos lyga baigiasi, o nauja prasideda tik po ~30–60 min. Tuo metu dvikovų energija būtų
    išeikvota be lygos taškų, tad ji laukia. Lyga laikoma veikiančia, kai arenos juostoje status == 1 ir
    time_left > 0 (tikrinama pagal žaidimo duomenis, ne pagal tekstą). Grąžina, po kiek sekundžių tikrinti
    iš naujo, arba 0, jei lyga veikia (arba jos būsenos nepavyko nustatyti – tada arena nestabdoma).
    """
    left = league_window_left()
    if left:
        return left
    try:
        info = page.evaluate(LEAGUE_JS)
    except PlaywrightError:
        return 0
    now = time.time()
    data = (info or {}).get("data") or {}
    if data.get("time_left") is not None:
        state["league_end"] = now + max(0, data["time_left"])  # sekundėmis (596778 ≈ 6 d 21 h)
        state["league_id"] = data.get("contest_id")
        if data.get("position"):
            state["league_pos"] = int(data["position"])
    off = False
    if info and info.get("found") and data:
        off = data.get("status") != 1 or (data.get("time_left") or 0) <= 0
    elif info and not info.get("found") and info.get("timer") is None and state.get("league_end"):
        # juosta dingo – tai įvyksta tik tarp lygų; bet tik jei senoji lyga tikrai jau baigėsi
        off = now >= state["league_end"] - 60
    if not off:
        if state.pop("league_off_since", None):
            log.info("Arenos lyga vėl veikia – dvikovos tęsiamos.")
        save_state()
        return 0
    since = state.setdefault("league_off_since", now)
    if now - since > LEAGUE_MAX_PAUSE_MIN * 60:
        return 0  # saugiklis: arenos nestabdome ilgiau nei LEAGUE_MAX_PAUSE_MIN
    # žaidimas praneša, kada prasidės nauja lyga (status 0, upcoming_contest, start_time_left s) – grįžti tiksliai tada
    start_left = data.get("start_time_left") if data.get("upcoming_contest") else None
    if isinstance(start_left, (int, float)) and 0 < start_left <= LEAGUE_MAX_PAUSE_MIN * 60:
        wait = int(start_left) + 60
    else:
        wait = LEAGUE_RECHECK_MIN * 60
    if since == now:
        log.info("Arenos lyga baigėsi, nauja dar neprasidėjo – energija taupoma (%s).",
                 f"nauja lyga prasidės {when(now + start_left)}" if wait != LEAGUE_RECHECK_MIN * 60
                 else f"tikrinsiu kas {LEAGUE_RECHECK_MIN} min.")
    save_state()
    return wait


def duels_task(page):
    open_page(page, "/duels.php")
    pause = league_break(page)
    if pause:
        return pause
    snap = energy_snapshot("arena")
    wait = duels_visit(page)
    left = number(page, SEL_ARENA_ENERGY)
    keep = arena_keep()
    if keep and left is not None and left <= keep:
        # taupoma priedui: energija auga kartu su riba, todėl grįžtama priedo pradžioje (ar bent kas valandą)
        energy_remember("arena", left)
        return arena_keep_wait()
    return energy_wait(snap, left) or wait


def duels_visit(page):
    if not wait_for(page, SEL_ARENA_ENERGY):
        log.warning("Arenos energija nerasta, dvikovos praleidžiamos.")
        return None
    energy = number(page, SEL_ARENA_ENERGY)
    log.info("Arenos energija: %s", energy)
    if not energy:
        return None
    keep = arena_keep()
    if keep:
        boost = (state.get("car") or {}).get("ready_at")
        at = f" (priedas {when(boost)})" if boost and boost > time.time() else ""
        if energy <= keep:
            log.info("Arena: taupoma mašinos priedui%s – laikoma iki %d, kol atsistatys iki %d.", at, keep,
                     ((header.get("arena") or {}).get("max") or 10) - 1)
            return None
        log.info("Arena: taupoma mašinos priedui%s – kovojama iki %d.", at, keep)
    spend(page, SEL_ARENA_ENERGY, SEL_CHALLENGE, keep=keep, label="Iššūkis", stat="arena",
          before_click=lambda: mark_existing(page, SEL_ARENA_AWARD),
          after_click=lambda: read_arena_rewards(page))
    read_header(page)
    summary = level_summary()
    if summary:
        log.info(summary)
    return None


def note_arena_result(won):
    """Drama Club: arenos pergalių / pralaimėjimų serijos. Tik skaičiuojama – atskirai į Discord nesiunčiama,
    patenka į dienos suvestinės įvykio eilutę. Klaida čia niekada nesustabdo arenos."""
    try:
        tag = "arena_boost" if boost_active_now() else "arena_noboost"  # ar populiarumo priedai padeda
        count(tag, quiet=True)
        if won:
            count(tag + "_wins", quiet=True)
    except Exception:
        pass
    try:
        book = state.setdefault("arena_streak", {})
        days = book.setdefault("days", {})
        d = days.setdefault(game_day(), {})
        cur = int(book.get("cur", 0))
        if won:
            if cur <= -3:  # pergalė po bent 3 pralaimėjimų iš eilės
                d["comebacks"] = d.get("comebacks", 0) + 1
                d["comeback_after"] = max(d.get("comeback_after", 0), -cur)
            cur = cur + 1 if cur > 0 else 1
            d["best_win"] = max(d.get("best_win", 0), cur)
        else:
            cur = cur - 1 if cur < 0 else -1
            d["worst_loss"] = max(d.get("worst_loss", 0), -cur)
        if datetime.now().hour < 5:
            d["night"] = 1
        book["cur"] = cur
        book["days"] = dict(sorted(days.items())[-3:])
        save_state()
    except Exception as e:
        log.debug("Arenos serijos neužskaitytos: %s", e)


def read_arena_rewards(page):
    """Po dvikovos perskaito iššokusį prizų langelį (#rewardItems) ir įskaito uždarbį."""
    awards = new_elements(page, SEL_ARENA_AWARD, timeout=12)
    if not awards:
        log.info("Arenos prizų langelis nepasirodė – šios kovos uždarbis neįskaitytas.")
        return
    box = page.query_selector(SEL_ARENA_REWARDS)
    won = box is not None and "winner" in (box.get_attribute("class") or "")
    count("arena_wins" if won else "arena_losses", quiet=True)
    note_arena_result(won)
    earned = {}
    for el in awards:
        classes = (el.get_attribute("class") or "").split()
        kind = next((c for c in classes if c.startswith("award-") and c not in ("award-element", "award-currency")), "award-kita")
        key = AWARD_KINDS.get(kind, "earn_" + kind[6:])
        span = el.query_selector("span")
        digits = re.sub(r"\D", "", (span.text_content() if span else el.text_content()) or "")
        if digits:
            earned[key] = earned.get(key, 0) + int(digits)
    count_earnings("Arenos " + ("pergalė" if won else "pralaimėjimas"), earned,
                   src="arena_win" if won else "arena_loss")


JUDGE_LADIES_JS = """() => [...document.querySelectorAll('a.ladies[data-id]')]
    .filter(a => a.getClientRects().length > 0)
    .map(a => ({id: a.dataset.id, game: (a.dataset.gameId || '').toLowerCase()}))"""

JUDGE_CLICK_JS = """([id, game]) => {
    const a = document.getElementById('ladyIdContainer-' + id + '-' + game);
    if (!a) return false;
    const target = a.querySelector("div[style*='600px'] img") || a.querySelector('img') || a;
    target.click();
    return true;
}"""


def known_friends():
    friends = dict(state.get("friends", {}))
    friends.update({str(k): v for k, v in FRIEND_IDS.items()})
    return friends


def judge_pick(page, judging=True):
    """
    BP vertinimas: draugė (LT) > bet kuri lietuvė (LT serveris) > atsitiktinai.
    Grąžina True, jei kas nors paspausta.
    """
    ladies = page.evaluate(JUDGE_LADIES_JS)
    if len(ladies) < 2:
        images = visible_elements(page, SEL_RIGHT_IMAGE)
        if not images:
            return False
        press(random.choice(images))
        if judging:
            count("judge_random")
        return True
    friends = known_friends()

    def priority(lady):
        if lady["game"] == "lt" and lady["id"] in friends:
            return 2
        return 1 if lady["game"] == "lt" else 0

    best = max(priority(l) for l in ladies)
    choice = random.choice([l for l in ladies if priority(l) == best])
    if not page.evaluate(JUDGE_CLICK_JS, [choice["id"], choice["game"]]):
        return False
    count("clicks", quiet=True)
    if not judging:
        return True  # nuotrauka savo dalyvavimo metu – ne vertinimas, į balsų statistiką neįskaitoma
    if best == 2:
        count("judge_friend", note=friends[choice["id"]])
    elif best == 1:
        count("judge_lt", note=f"panelė {choice['id']}")
    else:
        count("judge_random")
    return True


bp_last_pair = None  # paskutinė pora, už kurią balsuota (žaidimas tuos pačius elementus naudoja ir kitai porai)


def pair_ids(page):
    ladies = page.evaluate(JUDGE_LADIES_JS)
    return frozenset(f'{l["id"]}-{l["game"]}' for l in ladies) if len(ladies) >= 2 else None


def pending_duel(page):
    """Ar rodoma pora, už kurią dar nebalsuota."""
    ids = pair_ids(page)
    return ids is not None and ids != bp_last_pair


def vote_now(page):
    """Balsuoja ir įsimena porą, kad už ją nebūtų balsuojama du kartus."""
    global bp_last_pair
    ids = pair_ids(page)
    ok = judge_pick(page)
    if ok:
        bp_last_pair = ids
    return ok


def bp_judge_all(page):
    """
    Vertina, kol BP energijos daugiau nei BP_ENERGY_KEEP. Po kiekvieno paspaudimo laukia, kol pasirodys
    pora (iki 10 s), ir balsuoja. Jei vertinimo mygtukas dingsta – pirmiausia patikrina, ar nėra
    neįvertintos poros, tada perkrauna puslapį (iki 2 kartų) ir bando vėl.
    """
    global bp_last_pair
    judged = reloads = stuck = 0
    bp_last_pair = None
    if visible(page, SEL_JUDGE):
        bp_last_pair = pair_ids(page)  # mygtukas matomas – rodoma pora jau įvertinta
    while judged < MAX_CLICKS:
        passes = number(page, SEL_BP_PASS)
        if passes is not None and passes >= BP_PASS_FULL:
            log.info("BP leidimų jau %d (balsas duoda +2) – pirma dalyvaujama, kad neperšoktų 99.", passes)
            read_header(page)
            return "passes_full"
        energy = number(page, SEL_BP_ENERGY)
        if energy is None:
            wait_for(page, SEL_BP_ENERGY, timeout=10)
            energy = number(page, SEL_BP_ENERGY) or 0
        if energy <= BP_ENERGY_KEEP:
            break
        ready = False
        for _ in range(20):  # iki 10 s laukiama vertinimo mygtuko
            if visible(page, SEL_JUDGE):
                ready = True
                break
            if pending_duel(page):
                vote_now(page)
                random_delay()
            nap(0.5)
        if not ready:
            if reloads >= 2:
                log.warning("Vertinimo mygtukas vis dingsta – liko %s BP energijos, bandysiu vėliau.", energy)
                break
            reloads += 1
            log.info("Vertinimo mygtukas nerastas – perkraunamas puslapis (%d/2).", reloads)
            page.reload(wait_until="domcontentloaded")
            wait_for(page, SEL_BP_ENERGY, timeout=15)
            random_delay()
            if pending_duel(page):  # po perkrovimo gali laukti neįvertinta pora
                vote_now(page)
                random_delay()
            continue
        if bp_last_pair is None:
            bp_last_pair = pair_ids(page)
        click(page, SEL_JUDGE)
        count("bp_judge")
        judged += 1
        voted = False
        for _ in range(30):  # iki 15 s laukiama naujos poros (kitų ID)
            nap(0.5)
            if pending_duel(page):
                voted = vote_now(page)
                break
        if not voted:
            log.info("Po vertinimo paspaudimo nauja pora nepasirodė.")
            want_html()
        random_delay()
        after = number(page, SEL_BP_ENERGY)
        stuck = stuck + 1 if after is not None and after >= energy else 0
        if stuck >= 3:
            if reloads >= 2:
                log.warning("BP energija nemažėja – liko %s, bandysiu vėliau.", after)
                break
            reloads += 1
            stuck = 0
            log.info("BP energija nemažėja – perkraunamas puslapis (%d/2).", reloads)
            page.reload(wait_until="domcontentloaded")
            wait_for(page, SEL_BP_ENERGY, timeout=15)
    read_header(page)
    return "done"


bp_energy_left = {"n": None}


def beauty_pageant_task(page):
    """Konkursas: ateinama, kai BP energijos bus maks. − ENERGY_GAP (bet ne rečiau nei kas BP_PASS_CHECK_MIN)."""
    state["bp_visit"] = time.time()
    save_state()
    open_page(page, "/beauty_pageant.php")
    snap = energy_snapshot("bp")
    bp_energy_left["n"] = None
    beauty_pageant_visit(page)
    wait = energy_wait(snap, bp_energy_left["n"] if bp_energy_left["n"] is not None else BP_ENERGY_KEEP)
    return min(wait, BP_PASS_CHECK_MIN * 60) if wait else None


def beauty_pageant_visit(page):
    if not wait_for(page, SEL_BP_ENERGY):
        log.warning("BP energija nerasta, grožio konkursas praleidžiamas.")
        return
    for rnd in range(3):  # vertinimas ↔ dalyvavimas: jei vertinant leidimai artėja prie 99 – pirma dalyvaujama
        # 1) Vertinimas
        energy = number(page, SEL_BP_ENERGY) or 0
        if rnd == 0:
            log.info("BP energija: %s", energy)
        result = "done"
        if energy > BP_ENERGY_KEEP:
            result = bp_judge_all(page)
            left = number(page, SEL_BP_ENERGY)
            bp_energy_left["n"] = left if left is not None and left <= energy else None
        else:
            bp_energy_left["n"] = energy
            if rnd == 0:
                log.info("Per mažai energijos vertinimui.")
        # 2) Dalyvavimas
        bp_compete(page, force=result == "passes_full")
        if result != "passes_full":
            return
        open_page(page, "/beauty_pageant.php", quiet=True)
        if not wait_for(page, SEL_BP_ENERGY):
            return


def bp_compete(page, force=False):
    """Dalyvauja, kol leidimų liks BP_PASS_KEEP (jei jų ≥ BP_PASS_START arba force – vertinant priartėta prie 99)."""
    passes = number(page, SEL_BP_PASS) or 0
    log.info("BP leidimai: %s", passes)
    if passes < BP_PASS_START and not force:
        log.info("Leidimų dar per mažai dalyvauti (reikia bent %d).", BP_PASS_START)
        return

    if not visible(page, SEL_COMPETE):
        # po vertinimo puslapyje lieka vertinimo vaizdas – dalyvavimo mygtukas atsiranda tik atidarius iš naujo
        open_page(page, "/beauty_pageant.php", quiet=True)
        if not wait_for(page, SEL_COMPETE, timeout=15) or not visible(page, SEL_COMPETE):
            log.info("Dalyvavimo mygtuko nėra (gal jau dalyvauji ar ieškoma dvikovos?) – bandysiu vėliau.")
            return
        passes = number(page, SEL_BP_PASS) or passes

    def wait_compete_button():
        if not wait_for(page, SEL_COMPETE, timeout=5 * 60):
            log.info("Dalyvavimo mygtukas negrįžo per 5 minutes.")
    competed = spend(page, SEL_BP_PASS, SEL_COMPETE, keep=BP_PASS_KEEP, label="Dalyvavimas",
                     after_click=wait_compete_button, stat="bp_compete")
    if not competed:
        return
    state["bp_pending_entries"] = state.get("bp_pending_entries", 0) + competed
    save_state()
    if "prizai" in schedule:  # po dalyvavimo – patikrinti prizus netrukus
        schedule["prizai"] = min(schedule["prizai"], time.time() + 15 * 60)

    # 3) Laukiama, kol „Ieškoma dvikova“ bus dingusi DUEL_SEARCH_QUIET sekundžių
    log.info("Laukiama, kol dings „%s“...", SEARCHING_DUEL_TEXT)
    quiet = waited = 0.0
    while quiet < DUEL_SEARCH_QUIET:
        if waited >= DUEL_SEARCH_MAX_WAIT:
            log.warning("Dvikovos vis dar ieškoma po %d min., einama toliau.", DUEL_SEARCH_MAX_WAIT // 60)
            return
        searching = text_of(page, SEL_SEARCHING_DUEL) == SEARCHING_DUEL_TEXT
        quiet = 0.0 if searching else quiet + 1
        nap(1)
        waited += 1
    log.info("Dvikovos paieška baigta.")

    # 4) Paspaudžiama nuotrauka (tikrinama kas 5 s, bet ne amžinai)
    waited = 0
    while waited < FINAL_IMAGE_MAX_WAIT:
        if judge_pick(page, judging=False):
            log.info("Pasirinkta nuotrauka.")
            random_delay()
            return
        nap(5)
        waited += 5
    log.info("Nuotrauka nepasirodė, einama toliau.")


def bp_rewards_task(page):
    open_page(page, "/beauty_pageant.php")
    if not wait_for(page, SEL_BP_REWARDS_OPEN, timeout=15):
        log.warning("„Atlygiai ir dvikovos“ mygtukas nerastas.")
        return
    unclaimed = number(page, SEL_BP_UNCLAIMED) or 0
    if not unclaimed:
        if state.get("bp_pending_entries"):
            log.info("Konkurso prizų dar nėra (dvikovos dar vyksta?) – patikrinsiu po 15 min.")
            return 15 * 60
        log.info("Neatsiimtų konkurso prizų nėra.")
        return
    click(page, SEL_BP_REWARDS_OPEN)
    random_delay()
    btn = None
    for _ in range(20):
        btn = page.query_selector(SEL_BP_CLAIM_ALL)
        if btn and btn.evaluate("e => e.getClientRects().length > 0"):
            break
        btn = None
        nap(0.5)
    if not btn:
        log.warning("„Atsiimti viską“ mygtukas nerastas.")
        return
    # Saugiklis: spaudžiama tik „Atsiimti...“ ir tik jei nieko nekainuoja deimantais
    if "Atsiimti" not in (btn.text_content() or "") or btn.query_selector(".price-tag-diamonds"):
        log.warning("Prizų mygtukas atrodo kitaip nei tikėtasi, dėl saugumo nespaudžiama.")
        return
    dollars = number(page, f"{SEL_BP_CLAIM_ALL} .price-tag-dollars") or 0
    keys = number(page, f"{SEL_BP_CLAIM_ALL} .duel-keys-won") or 0
    press(btn)
    count("bp_claims", unclaimed, quiet=True)
    count_earnings(f"Konkurso prizai ({unclaimed})", {"earn_dollars": dollars, "earn_keys": keys},
                   src="bp_rewards")
    bp_count_wins(unclaimed)
    random_delay()


def bp_win_rate():
    """(pergalės, dalyvavimai) – tik tų dalyvavimų, kurių rezultatai jau atsiimti."""
    tot = stats["total"]
    return tot.get("bp_wr_wins", 0), tot.get("bp_wr_entries", 0)


def bp_count_wins(wins):
    """
    Neatsiimtų prizų skaičius (#unclaimed-rewards-indicator) = laimėtų dvikovų skaičius. Pergalių dalis
    skaičiuojama nuo dalyvavimų, išleistų nuo paskutinio prizų atsiėmimo (kiekviena partija – po ~10 leidimų).
    """
    count("bp_wins", wins, quiet=True)
    entries = state.get("bp_pending_entries", 0)
    state["bp_pending_entries"] = 0
    save_state()
    if not entries:
        log.info("BP pergalės: +%d (dalyvavimų skaičius nežinomas – į pergalių dalį neįskaitoma).", wins)
        return
    wins_c = min(wins, entries)
    count("bp_wr_wins", wins_c, quiet=True)
    count("bp_wr_entries", entries, quiet=True)
    w, n = bp_win_rate()
    log.info("BP pergalės: %d iš %d (%d %%) | iš viso %s iš %s (%d %%)", wins_c, entries,
             round(100 * wins_c / entries), fmt(w), fmt(n), round(100 * w / n))


ALL_PETS_JS = """() => [...document.querySelectorAll('button.trainPet, #trainPet')].map((btn, i) => {
    const box = btn.closest('.button-bubble-box') || btn.parentElement;
    const cont = btn.closest('.btn-container');
    const oc = btn.getAttribute('onclick') || '';
    const maxEl = box.querySelector('.max-loyalty-reached');
    const maxed = (cont && /display-none/.test(cont.className))
                  || (maxEl && /display:\\s*block/.test(maxEl.getAttribute('style') || ''));
    let state;
    if (oc.includes('removeTrainingCooldown') || btn.querySelector('[class*="diamond"], [class*="credit"]')) state = 'cooldown';
    else if (maxed) state = 'maxed';
    else if (!oc.includes('trainLoyalty')) state = 'unknown';
    else state = 'ready';
    const r = btn.getBoundingClientRect();
    // tikrai matomas: mygtuko centre esantis elementas yra pats mygtukas (ne paslėpta karuselės skaidrė)
    const hit = r.width > 0 && document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    const timer = box.querySelector('.timer-pet');
    const bar = box.querySelector('.trainingCooldown');
    const pct = bar ? parseFloat(((bar.getAttribute('style') || '').match(/width:\\s*([\\d.]+)%/) || [])[1]) : NaN;
    return {i, id: (oc.match(/\\((\\d+)\\)/) || [])[1] || String(i), state, onclick: oc,
            progress: isNaN(pct) ? null : pct,
            price: parseInt(btn.getAttribute('data-price') || '') || null,
            dollars: !!btn.querySelector('.price-tag-dollars')
                     && !btn.querySelector('[class*="diamond"], [class*="credit"], [class*="emerald"]'),
            inView: !!hit && (hit === btn || btn.contains(hit)),
            timer: timer ? timer.textContent.trim() : ''};
})"""
SEL_ALL_PETS = "button.trainPet, #trainPet"


def pets_task(page):
    """
    Visi augintiniai yra puslapio HTML (rodomas vienas – karuselė): perskaito jų būsenas, randa pigiausią, su kuriuo
    galima žaisti (kaina doleriais), atsuka iki jo rodyklėmis ir paspaudžia „Žaisti“. Laikmatis bendras – kol vienas
    ilsisi, ilsisi visi, todėl žaidžiama su vienu ir laukiama. Niekada nespaudžia „Užbaigti iškart“ (deimantai).
    """
    open_page(page, "/pets.php")
    if not wait_for(page, SEL_ALL_PETS, timeout=15):
        log.warning("Augintinio mygtukas nerastas.")
        return
    pets = page.evaluate(ALL_PETS_JS)
    for st in pets:
        if st["state"] == "unknown":
            log.warning("Nežinomas augintinio mygtukas (%s), dėl saugumo nespaudžiama.", st["onclick"].strip())
    ready = sorted((st for st in pets if st["state"] == "ready" and st["dollars"] and st["price"]),
                   key=lambda st: st["price"])
    resting = [st for st in pets if st["state"] == "cooldown"]
    if resting:  # bendras laikmatis – kol vienas ilsisi, nežaidžiama
        texts = []
        for _ in range(12):  # laikmačio tekstą puslapis įrašo tik po akimirkos – laukiama iki 6 s
            texts = [st["timer"] for st in page.evaluate(ALL_PETS_JS)
                     if st["state"] == "cooldown" and parse_timer(st.get("timer"))]
            if texts:
                break
            nap(0.5)
        if texts:
            text = min(texts, key=parse_timer)
            log.info("Augintiniai ilsisi (liko %s).", text)
            return parse_timer(text) + COOLDOWN_BUFFER_SEC
        log.info("Augintiniai ilsisi, bet laikmatis nepasirodė – tikrinsiu po 10 min.")
        return 10 * 60
    if not ready:
        if pets and all(st["state"] == "maxed" for st in pets):
            log.info("Visi augintiniai pasiekė maksimalią ištikimybę – tikrinsiu po 12 val.")
            return 12 * 3600
        log.info("Augintinio, su kuriuo galima žaisti, nerasta.")
        return None
    pick = ready[0]
    for _ in range(len(pets) + 1):  # atsukama iki pasirinkto augintinio
        if page.evaluate(ALL_PETS_JS)[pick["i"]]["inView"] or not click(page, SEL_PET_NEXT):
            break
        random_delay()
    btn = page.query_selector_all(SEL_ALL_PETS)[pick["i"]]
    press(btn)

    def resting_timers(states):
        return [t for t in (parse_timer(st.get("timer")) for st in states if st["state"] == "cooldown") if t]
    after, waits = [], []
    for k in range(20):  # iki 10 s: laukiama, kol augintinis pradės ilsėtis (puslapis atsinaujina ne iškart)
        nap(0.5)
        after = page.evaluate(ALL_PETS_JS)
        waits = resting_timers(after)
        if waits:
            break
        if k == 12:  # vis dar neaišku – perkraunamas puslapis
            page.reload(wait_until="domcontentloaded")
            wait_for(page, SEL_ALL_PETS, timeout=10)
    me = after[pick["i"]] if pick["i"] < len(after) else {}
    if not waits and me.get("state") == "ready" and me.get("price") == pick["price"]:
        log.info("Paspaustas „Žaisti“, bet augintinis nepradėjo ilsėtis – bandysiu po 15 min.")
        return 15 * 60
    count("pets", note=f"pigiausias iš {len(ready)}: ${pick['price']}" if len(ready) > 1 else "")
    count("pets_spent", pick["price"])
    random_delay()
    return max(waits) + COOLDOWN_BUFFER_SEC if waits else 15 * 60


def bf_call_limit():
    """Kiek smaragdų per parą galima išleisti skambučiams (komanda „vaikinas <N>“; numatyta BF_CALL_EMERALDS_PER_DAY)."""
    v = state.get("bf_call_limit", BF_CALL_EMERALDS_PER_DAY)
    return v if isinstance(v, int) and v >= 0 else 0


def bf_calls_today():
    st = state.get("bf_calls")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def boyfriend_calls(page):
    """
    Skambučiai vaikinui už smaragdus (+1 širdelė už kiekvieną). Saugikliai: tik kol šiandien išleista ne daugiau
    nei bf_call_limit(), tik kai smaragdų yra bent BF_CALL_MIN_EMERALDS (žaidimas trūkstamą dalį siūlytų
    mokėti deimantais) ir tik jei mygtuko kaina – smaragdai.
    """
    calls = 0
    while bf_call_limit() > 0:
        btn = page.query_selector(SEL_CALL_BUTTON)
        if not btn or not btn.evaluate("e => e.getClientRects().length > 0"):
            return calls
        price = btn.evaluate("""b => { const e = b.querySelector('.btn-price_emeralds');
            if (!e || b.querySelector('[class*=credit], [class*=diamond]')) return null;
            return parseInt(e.textContent) || null; }""")
        if not price:
            log.warning("Skambučio mygtukas atrodo kitaip (ne smaragdai) – dėl saugumo neskambinama.")
            return calls
        if bf_calls_today() + price > bf_call_limit():
            return calls
        emeralds = page.evaluate("() => parseInt(String(LadyHeader.getLadyStat('emeralds')).replace(/\\D/g, '')) || 0")
        if not reserve_allows(price, "Vaikinas", page):
            return calls
        if emeralds < max(BF_CALL_MIN_EMERALDS, price):
            log.info("Vaikinui neskambinama: smaragdų %d (reikia bent %d).", emeralds, BF_CALL_MIN_EMERALDS)
            return calls
        press(btn)
        for _ in range(16):
            nap(0.5)
            after = page.evaluate("() => parseInt(String(LadyHeader.getLadyStat('emeralds')).replace(/\\D/g, '')) || 0")
            if after < emeralds:
                break
        else:
            log.warning("Skambutis vaikinui nepavyko (smaragdų nesumažėjo) – stabdoma.")
            want_html()
            return calls
        state["bf_calls"] = {"day": game_day(), "em": bf_calls_today() + price}
        save_state()
        calls += 1
        count("bf_calls")
        count("bf_call_emeralds", price, quiet=True)
        mark_progress()
        random_delay()
    return calls


def bf_call_text():
    lim = bf_call_limit()
    if not lim:
        return "tik nemokamas bučinys (skambučių nėra)"
    return (f"bučinys + skambučiai už iki {lim} smaragd. per parą ({lim // 10} {lt_plural(lim // 10, 'skambutis', 'skambučiai', 'skambučių')}); "
            f"šiandien išleista {bf_calls_today()}")


def boyfriend_task(page):
    left = boyfriend_kiss(page)
    if bf_call_limit() > 0 and bf_calls_today() < bf_call_limit():
        boyfriend_calls(page)
    return left


def boyfriend_kiss(page):
    open_page(page, "/myboy.php")
    wait_for(page, f"{SEL_KISS_BUTTON}, {SEL_KISS_TIMER_BOX}", timeout=15)
    btn = page.query_selector(SEL_KISS_BUTTON)
    timer_box = page.query_selector(SEL_KISS_TIMER_BOX)
    timer = text_of(page, SEL_KISS_TIMER)
    timer_shown = timer_box is not None and timer_box.evaluate("e => e.getClientRects().length > 0")

    if timer_shown and timer:
        left = parse_timer(timer)
        log.info("Bučinys dar neaktyvus (liko %s).", timer)
        return left + COOLDOWN_BUFFER_SEC if left else None
    if not btn or not btn.evaluate("e => e.getClientRects().length > 0"):
        log.info("Bučinio mygtuko nėra – tikriausiai dar neaktyvus, praleidžiama.")
        return
    # Saugiklis: spaudžiama tik tada, kai ant mygtuko parašyta „Nemokamai“
    if KISS_BUTTON_TEXT not in (btn.text_content() or ""):
        log.warning("Bučinio mygtukas ne „%s“ (%s), dėl saugumo nespaudžiama.",
                    KISS_BUTTON_TEXT, (btn.text_content() or "").strip())
        return
    press(btn)
    left = None
    for _ in range(16):  # iki 8 s: bučinys suveikė, jei atsirado laikmatis arba mygtukas dingo
        nap(0.5)
        left = parse_timer(text_of(page, SEL_KISS_TIMER))
        gone = not page.query_selector(SEL_KISS_BUTTON) or not visible(page, SEL_KISS_BUTTON)
        if left or gone:
            break
    if not left and not gone:
        log.info("Bučinio paspaudimas nesuveikė – bandysiu po 15 min.")
        return 15 * 60
    count("kisses")
    random_delay()
    return left + COOLDOWN_BUFFER_SEC if left else None


def achievements_claim(page):
    """
    Pasiekimų prizai (taurės ženkliukas viršuje): atsiimami visi, kurių mygtukas aktyvus. Atsiimti nieko nekainuoja.
    Daroma kartu su sezono prizais (užduotis „sezonas“), ne dažniau nei kas ACHIEVEMENTS_CHECK_H val.
    Grąžina atsiimtų prizų sąrašą (pavadinimai) arba None, jei nepavyko.
    """
    open_page(page, "/welcome.php")
    if not wait_for(page, SEL_ACH_OPEN, timeout=15):
        log.warning("Pasiekimų mygtukas nerastas.")
        return None
    click(page, SEL_ACH_OPEN)
    if not wait_for(page, ".achievement-group", timeout=10):
        log.warning("Pasiekimų langas neatsidarė.")
        return None
    nap(1)
    claimed = []
    for group in ACH_GROUPS:
        page.evaluate("g => ladyAchievements.showGroup(g)", group)
        nap(1)
        for _ in range(30):  # saugiklis
            btn = next((b for b in page.query_selector_all(SEL_ACH_CLAIM)
                        if b.evaluate("e => e.getClientRects().length > 0")), None)
            if not btn:
                break
            info = btn.evaluate("""b => { const t = b.closest('article');
                return {id: (b.getAttribute('onclick') || '').replace(/\\D+/g, ' ').trim().split(' ').pop(),
                        kind: b.dataset.rewardType || '', amount: parseInt((b.innerText || '').replace(/\\D/g, '')) || 0,
                        name: t ? (t.querySelector('.headline') || {}).textContent || '' : ''}; }""")
            press(btn)
            for _ in range(20):  # palaukiama, kol mygtukas pasikeis (prizas atsiimtas)
                nap(0.5)
                still = page.evaluate("""id => [...document.querySelectorAll(
                    "article.single-achievement:not(.dummy-achievement-tile) button.achievement-action-button:not(.btn-disabled)")]
                    .some(b => (b.getAttribute('onclick') || '').includes(', ' + id + ')'))""", info["id"])
                if not still:
                    break
            else:
                log.warning("Pasiekimo „%s“ prizas neatsiėmė – stabdoma.", info["name"].strip() or info["id"])
                want_html()
                return None
            claimed.append(info["name"].strip() or info["id"])
            count("achievements", quiet=True)
            key = ACH_REWARD_KEYS.get(info["kind"], f"earn_{info['kind'] or 'unknown'}")
            count_earnings(f"Pasiekimas „{info['name'].strip()}“", {key: info["amount"]}, src="achievements")
            random_delay()
    if not claimed:
        log.info("Atsiimamų pasiekimų prizų nėra.")
    else:
        notify(random.choice(MSG_ACHIEVEMENT).format(
            n=len(claimed), prizai=lt_plural(len(claimed), "prizą", "prizus", "prizų"),
            names=", ".join(f"„{c}“" for c in claimed[:5]) + (" ir kt." if len(claimed) > 5 else "")),
            event="achievement", facts={"count": len(claimed), "names": [str(c)[:60] for c in claimed[:5]]})
    return claimed


ACH_REWARD_KEYS = {"1": "earn_dollars", "2": "earn_emerald", "3": "earn_diamonds", "dollars": "earn_dollars",
                   "emeralds": "earn_emerald", "credits": "earn_diamonds", "diamonds": "earn_diamonds",
                   "keys": "earn_keys", "exp": "earn_exp", "fashion_points": "earn_fashion_points"}


def apartment_task(page):
    open_page(page, "/apartment.php")
    if not wait_for(page, SEL_APARTMENT_INCOME):
        log.warning("Buto pajamų mygtukas nerastas.")
        return
    income = number(page, SEL_APARTMENT_INCOME) or 0
    # iki 24 val. maksimumo likęs laikas (sekundėmis; puslapyje – data-timer-income)
    to_max = page.evaluate("() => { const e = document.querySelector('#apartment-timer-max-income');"
                           " return e ? parseInt(e.dataset.timerIncome) : null; }")
    if not income:
        wait = (to_max - 2 * 3600) if to_max else APARTMENT_COLLECT_H * 3600
        log.info("Buto pajamų dar nėra – užeisiu %s.", when(time.time() + max(3600, wait)))
        return max(3600, wait)
    click(page, SEL_APARTMENT_INCOME)
    for _ in range(16):  # iki 8 s: pajamos surinktos, jei skaičius sumažėjo arba mygtukas dingo
        nap(0.5)
        now_income = number(page, SEL_APARTMENT_INCOME) if visible(page, SEL_APARTMENT_INCOME) else 0
        if not now_income or now_income < income:
            break
    else:
        log.info("Buto pajamų surinkti nepavyko (skaičius nepasikeitė) – bandysiu po 30 min.")
        return 30 * 60
    count("apartment")
    count_earnings("Butas", {"earn_dollars": income}, src="apartment")
    random_delay()
    # pajamos kaupiasi 24 val. (605 $/val.) – užtenka surinkti kartą per ~parą, prieš pasiekiant maksimumą
    return APARTMENT_COLLECT_H * 3600


def guild_show_task(page):
    open_page(page, "/guild_show.php")
    wait_for(page, f"{SEL_GUILD_COOLDOWN}, {SEL_GUILD_BUTTON}", timeout=10)
    cooldown = text_of(page, SEL_GUILD_COOLDOWN)
    if cooldown:
        left = parse_timer(cooldown)
        log.info("Klubo šou dar neaktyvus (liko %s).", cooldown)
        return left + COOLDOWN_BUFFER_SEC if left else None
    if click(page, SEL_GUILD_BUTTON):
        left = None
        for _ in range(16):  # iki 8 s: jei šviesa tikrai įsijungė, atsiranda laikmatis
            nap(0.5)
            left = parse_timer(text_of(page, SEL_GUILD_COOLDOWN))
            if left:
                break
        if left:
            count("guild")
            state.pop("guild_idle", None)
            random_delay()
            return left + COOLDOWN_BUFFER_SEC
        # paspaudus nieko neįvyko (šou dabar neaktyvus) – neskaičiuojama, pranešama tik kartą
        if not state.get("guild_idle"):
            log.info("Klubo šou: paspaudus šviesa neįsijungė (šou dabar neaktyvus?) – tikrinsiu kas valandą.")
            state["guild_idle"] = True
            save_state()
        return 3600
    log.info("Klubo šou mygtukas nerastas.")
    return None


def visible_elements(page, selector):
    return [el for el in page.query_selector_all(selector)
            if el.evaluate("e => e.getClientRects().length > 0")]


def open_following_list(page):
    """ladygram.php -> savo profilis -> „Tu seki“. Grąžina sąraše matomus vardų elementus."""
    open_page(page, "/ladygram.php")
    if not wait_for(page, SEL_LG_MY_PROFILE, timeout=15):
        log.warning("Ladygram: savo profilio mygtukas nerastas.")
        return []
    click(page, SEL_LG_MY_PROFILE)
    random_delay()
    if not wait_for(page, SEL_FOLLOWING, timeout=15):
        log.warning("Ladygram: „Tu seki“ nerastas.")
        return []
    click(page, SEL_FOLLOWING)
    for _ in range(20):
        names = visible_elements(page, SEL_LG_NAMES)
        if names:
            return names
        nap(0.5)
    return []


LADY_IDS_JS = """() => {
    const ids = new Set();
    const re = /lady_id=(\\d+)|data-lady-id="(\\d+)"|\\/lady\\.(\\d+)\\./g;
    const html = document.body.innerHTML;
    let m;
    while ((m = re.exec(html))) ids.add(m[1] || m[2] || m[3]);
    const u = location.href.match(/lady_id=(\\d+)/);
    if (u) ids.add(u[1]);
    return [...ids];
}"""


def learn_friend_id(page, name, ids_before):
    """Atidarius draugės profilį, jos ID – tas, kuris puslapyje atsirado naujai."""
    if name in known_friends().values():
        return
    try:
        new_ids = set(page.evaluate(LADY_IDS_JS)) - ids_before
    except PlaywrightError:
        return
    url_id = re.search(r"lady_id=(\d+)", page.url)
    if url_id:
        new_ids = {url_id.group(1)}
    if len(new_ids) == 1:
        lady_id = new_ids.pop()
        state.setdefault("friends", {})[lady_id] = name
        save_state()
        log.info("Draugės ID: %s = %s (BP vertinime už ją bus balsuojama).", name, lady_id)
    else:
        log.info("Nepavyko nustatyti %s ID (rasta %d kandidatų) – galima įrašyti į FRIEND_IDS.", name, len(new_ids))


LOOKS_JS = """() => [...document.querySelectorAll('.lg-profile')].map(p => {
    const own = sel => [...p.querySelectorAll(sel)].find(e => e.closest('.lg-profile') === p);
    const name = own('.lady-name'), img = own('.live-look-images img.live-image.lady');
    return {name: name ? name.textContent.trim() : '', src: img ? (img.currentSrc || img.src || '') : ''};
})"""
LOOK_URL_RE = re.compile(r"^https://photos\.static-ladypopular\.com/ldp3/photos/lt/lady\.(\d+)\.[\w-]+\.(?:webp|png|jpe?g)$")


def collect_looks(page, seen):
    """Drama Club: atidarytų Ladygram profilių tikrų įvaizdžių nuorodos (vardas + tikras lady ID). Niekada nestabdo užduoties."""
    try:
        for item in page.evaluate(LOOKS_JS):
            m = LOOK_URL_RE.match(item.get("src") or "")
            if m and item.get("name") and len(item["name"]) <= 40:
                seen[m.group(1)] = {"name": item["name"], "url": m.group(0)}
    except Exception as e:
        log.debug("Įvaizdžiai neperskaityti: %s", e)


def report_looks(seen):
    """Praneša tik apie pasikeitusius įvaizdžius (vieną žinutę). Įsimenama, todėl nekartojama."""
    try:
        known = state.setdefault("looks", {})
        changed = {i: v for i, v in seen.items() if known.get(i) != v["url"]}
        if not changed:
            return
        for i, v in changed.items():
            known[i] = v["url"]
        save_state()
        names = ", ".join(v["name"] for v in changed.values())
        log.info("Ladygram: atnaujinti įvaizdžiai – %s.", names)
        notify(f"👗✨ Ladygram įvaizdžiai atnaujinti: {names}!!! Mados policija jau fotografuoja!!! 📸",
               event="looks", facts={"looks": {i: v["url"] for i, v in changed.items()}})
    except Exception as e:
        log.debug("Įvaizdžių pranešimas neišsiųstas: %s", e)


def ladygram_task(page):
    looks = {}
    try:
        return _ladygram_task(page, looks)
    finally:
        report_looks(looks)


def _ladygram_task(page, looks):
    elements = open_following_list(page)
    collect_looks(page, looks)
    names = list(dict.fromkeys(n for n in ((e.text_content() or "").strip() for e in elements) if n))
    log.info("Sekamos panelės (%s): %s", text_of(page, SEL_FOLLOWING_COUNT) or "?", ", ".join(names) or "–")
    if not names:
        return False

    rated = 0
    for i, name in enumerate(names):
        if i > 0:
            elements = open_following_list(page)
        target = next((e for e in elements if (e.text_content() or "").strip() == name), None)
        if not target:
            log.info("%s: nerasta sąraše, praleidžiama.", name)
            continue
        mark_existing(page, ".star")
        ids_before = set(page.evaluate(LADY_IDS_JS))
        press(target)
        random_delay()
        learn_friend_id(page, name, ids_before)
        stars = new_elements(page, SEL_STAR, timeout=4)
        collect_looks(page, looks)
        if not stars:  # puslapis gali naudoti tuos pačius elementus – imama bet kuri matoma žvaigždutė
            stars = visible_elements(page, SEL_STAR)
        if not stars:
            log.info("%s: žvaigždutė nerasta, praleidžiama.", name)
            continue
        press(stars[0])
        count("ladygram", note=name)
        rated += 1
        random_delay()
    log.info("Ladygram: įvertinta %d iš %d.", rated, len(names))
    return rated == len(names)


def open_daily_rewards(page, tab):
    """welcome.php -> dienos prizų mygtukas -> nurodytas skirtukas."""
    open_page(page, "/welcome.php")
    if not wait_for(page, SEL_DAILY_BTN, timeout=15):
        log.warning("Dienos prizų mygtukas nerastas.")
        return False
    click(page, SEL_DAILY_BTN)
    random_delay()
    for _ in range(20):
        if visible(page, tab):
            click(page, tab)
            random_delay()
            return True
        nap(0.5)
    log.warning("Dienos prizų skirtukas nerastas.")
    return False


def is_shown(page, selector):
    el = page.query_selector(selector)
    return el is not None and "hidden" not in (el.get_attribute("class") or "").split() and \
        el.evaluate("e => e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden'")


def spin_daily_wheel(page, max_spins=5):
    """
    Suka dienos ratą: nemokamą „Sukti“ ir papildomus „Ridenti“, kurių gaunama pvz. iš mados sezono prizų.
    Saugikliai: „Ridenti“ – tik kai viršuje dega dienos prizų ženkliukas (kažką tikrai galima atsiimti), mygtuke nėra
    jokios kainos, ir po sukimo deimantų nesumažėjo (sumažėjus – papildomi sukimai išjungiami visam laikui).
    """
    if not open_daily_rewards(page, SEL_TAB_WHEEL):
        return False
    spins = 0
    while spins < max_spins:
        for _ in range(20):
            if visible(page, SEL_WHEEL_SPIN) or visible(page, SEL_WHEEL_DONE):
                break
            nap(0.5)
        if visible(page, SEL_WHEEL_DONE) or not visible(page, SEL_WHEEL_SPIN):
            if not spins:
                log.info("Dienos ratas: sukimų nėra.")
            return True
        free = is_shown(page, SEL_WHEEL_FREE_TEXT)
        extra = is_shown(page, SEL_WHEEL_EXTRA_TEXT)
        priced = page.evaluate("""s => { const b = document.querySelector(s);
            return !!b && (!!b.querySelector('[class*=price], [class*=diamond], [class*=credit], [class*=currency]') || /\\d/.test(b.textContent)); }""",
                               SEL_WHEEL_SPIN)
        if priced:
            log.info("Dienos rato mygtukas su kaina – nespaudžiama.")
            return True
        if not free and not (extra and not state.get("wheel_extra_off")):
            log.info("Nemokamo dienos rato sukimo nėra, nespaudžiama.")
            return True
        credits_before = parse_int(text_of(page, "#player-credits"))
        click(page, SEL_WHEEL_SPIN)
        spins += 1
        shown = False
        for _ in range(30):
            nap(0.5)
            if is_shown(page, SEL_WHEEL_REWARD):
                shown = True
                break
        if not shown:
            log.info("Dienos ratas: paspausta, bet prizas nepasirodė – nebeskaičiuojama.")
            return True
        count("wheel_spins", note="" if free else "papildomas (Ridenti)")
        reward = " ".join((text_of(page, SEL_WHEEL_REWARD) or "").split())
        if reward:
            log.info("Dienos rato prizas: %s", reward)
        credits_after = parse_int(text_of(page, "#player-credits"))
        if credits_before is not None and credits_after is not None and credits_after < credits_before:
            log.warning("Po rato sukimo SUMAŽĖJO DEIMANTŲ (%s → %s)! Papildomi sukimai išjungiami.", credits_before,
                        credits_after)
            state["wheel_extra_off"] = True
            save_state()
            return True
        random_delay()
        if not open_daily_rewards(page, SEL_TAB_WHEEL):  # iš naujo – kad matytųsi, ar liko dar sukimų
            return True
    return True


def extra_wheel_spins(page):
    """Jei viršuje vėl dega dienos prizų ženkliukas (pvz. mados sezonas davė papildomą sukimą) – panaudojama."""
    if state.get("wheel_extra_off") or not fresh_header(page, max_age=HEADER_MAX_AGE).get("daily"):
        return
    log.info("Dienos prizų ženkliukas vėl dega – tikrinamas dienos ratas (gal papildomas sukimas).")
    spin_daily_wheel(page)


def collect_seven_day(page):
    if not open_daily_rewards(page, SEL_TAB_SEVEN_DAY):
        return False
    for _ in range(10):
        if visible(page, SEL_SEVEN_DAY_COLLECT):
            break
        nap(0.5)
    btn = page.query_selector(SEL_SEVEN_DAY_COLLECT)
    if not btn or not visible(page, SEL_SEVEN_DAY_COLLECT) or "disabled" in (btn.get_attribute("class") or ""):
        log.info("Dienos atlygis jau atsiimtas arba dar nepasiekiamas.")
        return True
    if "Atsiimti" not in (btn.text_content() or "") or btn.query_selector(".price-tag-diamonds"):
        log.warning("Dienos atlygio mygtukas atrodo kitaip nei tikėtasi, dėl saugumo nespaudžiama.")
        return True
    press(btn)
    for _ in range(12):  # iki 6 s: atsiimta, jei mygtukas dingo arba tapo neaktyvus
        nap(0.5)
        b = page.query_selector(SEL_SEVEN_DAY_COLLECT)
        if not b or not visible(page, SEL_SEVEN_DAY_COLLECT) or "disabled" in (b.get_attribute("class") or ""):
            count("seven_day")
            break
    else:
        log.info("Dienos atlygio paspaudimas nesuveikė.")
    random_delay()
    return True


def daily_rewards_task(page):
    open_page(page, "/welcome.php")
    if not wait_for(page, SEL_DAILY_BTN, timeout=15):
        log.warning("Dienos prizų mygtukas nerastas.")
        return False
    if not number(page, SEL_DAILY_INDICATOR):
        log.info("Dienos prizų atsiimti nėra.")
        return True
    wheel_ok = spin_daily_wheel(page)
    seven_ok = collect_seven_day(page)
    return wheel_ok and seven_ok


GRID_READ_JS = """sel => {
    const squares = [...document.querySelectorAll(sel)];
    if (!squares.length) return null;
    const m = (squares[0].parentElement.className || '').match(/grid-(\\d+)/);
    return {cols: m ? +m[1] : Math.round(Math.sqrt(squares.length)),
            squares: squares.map(s => s.className.split(/\\s+/).filter(c => c && c !== 'square'))};
}"""


def square_kind(classes):
    """
    Langelio būsena (pagal žaidimo kodą: flag 0 empty, 1 reward, 2 hint, 3 miss, 4 neatidarytas; pending/opened):
      neatidarytas        – "closed";
      pending hint        – NEATIDARYTAS kaimynas šalia atidaryto (žaidimas tik paryškina; spaudžiamas kaip bet kuris);
      opened empty        – tuščias langelis ("cold");
      opened miss         – tuščias, žaidimo pažymėtas „praleista“ ("warm"; atsiranda ir savaime šalia atidarytų);
      opened reward       – rastas daiktas ("found");
      be „opened“, bet su „opened-now“ – atidarymo animacija, galutinė būsena dar nežinoma ("closed").
    Gyvas bandymas parodė: daiktas gali būti ir šalia „empty“ – todėl nieko neatmetame visam laikui.
    """
    if not classes:
        return "closed"
    if "opened" not in classes:
        return "hint" if ("hint" in classes or "pending" in classes) and "opened-now" not in classes else "closed"
    if "empty" in classes:
        return "cold"
    if "miss" in classes:
        return "warm"
    return "found"


def tp_weights():
    """Kaimynų svoriai, pakoreguoti pagal sukauptą statistiką (state['tp_stats']); numatyta – švelni pirmenybė."""
    w = {"warm": 1.0, "found": 0.5, "cold": -0.3}
    st = state.get("tp_stats") or {}
    base = st.get("all", [0, 0])                     # [atidaryta, rasta]
    if base[0] >= 30:
        rate = base[1] / base[0]
        for kind in ("warm", "found", "cold"):
            n, hits = st.get(kind, [0, 0])
            if n >= 15 and rate > 0:
                w[kind] = max(-1.0, min(2.0, (hits / n - rate) / rate))   # santykinis pranašumas
    return w


def choose_square(cols, kinds, weights=None):
    """
    Kuris neatidarytas langelis atidaromas. Visada grąžina langelį, jei tokių yra (bandymai nešvaistomi).
    Balas = 1 + svoriai už kaimynus („miss“ – šilta, rastas daiktas – daiktai gali būti šalia, „empty“ – šiek tiek
    vėsiau). Svoriai pasitikslina pagal tikrą statistiką (tp_weights). Lygiems – atsitiktinai, kad nebūtų šablono.
    """
    n = len(kinds)
    weights = weights or {"warm": 1.0, "found": 0.5, "cold": -0.3}

    def neighbours(i):
        r, c = divmod(i, cols)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                rr, cc = r + dr, c + dc
                if (dr or dc) and 0 <= cc < cols and rr >= 0 and rr * cols + cc < n:
                    yield rr * cols + cc

    candidates = [i for i, k in enumerate(kinds) if k in ("closed", "hint")]
    if not candidates:
        return None

    def score(i):
        return 1 + sum(weights.get(kinds[j], 0) for j in neighbours(i))

    top = max(score(i) for i in candidates)
    return random.choice([i for i in candidates if abs(score(i) - top) < 1e-9])


def tp_features(cols, kinds, i):
    """Kokių kaimynų turi langelis (statistikai)."""
    n = len(kinds)
    r, c = divmod(i, cols)
    near = {kinds[rr * cols + cc] for rr in (r - 1, r, r + 1) for cc in (c - 1, c, c + 1)
            if (rr, cc) != (r, c) and 0 <= cc < cols and rr >= 0 and rr * cols + cc < n}
    return [k for k in ("warm", "found", "cold") if k in near]


def tp_record(features, found):
    st = state.setdefault("tp_stats", {})
    for key in ["all"] + features:
        rec = st.setdefault(key, [0, 0])
        rec[0] += 1
        rec[1] += 1 if found else 0
    save_state()


QUEST_NEVER = {"400018"}           # „Atlikti pirkimą“ – tikri pinigai, niekada
QUEST_AUTO = {"400023": "wardrobe", "400002": "salon", "400022": "photo", "400028": "ladygram_like", "400017": "goto",
              "400027": "link", "400026": "link",  # drabužinė, grožio salonas, Ladygram, video, Instagram, Facebook
              "400024": "booster", "400020": "apartment"}  # populiarumo priedas, buto pajamos
QUEST_BY_TASKS = {"400001", "400003", "400013", "400014", "400015", "400019", "400021"}  # atlieka įprastos užduotys
WARDROBE_TRY_CATEGORIES = ["21", "12", "16", "15", "6", "5", "8"]  # akiniai, kepurės, šalikai, žiedai, apyrankės, ...
WARDROBE_URL = "/wardrobe.php?wardrobetype=lady&contenttype=categories&archive=0"
WORN_JS = """() => [...document.querySelectorAll('#rightThumbsList .thumbnail-container-js')]
    .map(e => e.id.replace('thumb-item-id-', ''))"""
QUESTS_JS = """() => [...document.querySelectorAll('li.fs-daily-task-box')].map(li => ({
    id: (li.className.match(/quest-(\\d+)-container/) || [])[1] || '',
    open: li.classList.contains('uncompleted'),
    name: ((li.querySelector('.rows p') || li).textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 60)}))"""


def open_quest_list(page):
    open_page(page, "/welcome.php", quiet=True)
    if not wait_for(page, SEL_QUESTS_BTN, timeout=15):
        return None
    click(page, SEL_QUESTS_BTN)
    if not wait_for(page, SEL_QUEST_BOX, timeout=10):
        return None
    nap(1)
    return page.evaluate(QUESTS_JS)


def wardrobe_change(page):
    """
    Užduotis „Pakeisk panelės įvaizdį drabužinėje“: užsideda daiktą iš kategorijos, kurios dabar nedėvi (pvz. akinius),
    išsaugo, tada jį nusiima ir vėl išsaugo – įvaizdis lieka lygiai toks, koks buvo. Jei naujas daiktas pakeistų
    dėvimą – niekas neišsaugoma. Grąžina True, jei pakeitimas išsaugotas ir įvaizdis atkurtas.
    """
    save_vis = "() => { const b = document.querySelector('#save-wardrobe'); return !!b && b.getClientRects().length > 0; }"
    open_page(page, WARDROBE_URL, quiet=True)
    if not wait_for(page, "#rightThumbsList", timeout=15):
        return False
    before = page.evaluate(WORN_JS)
    for cid in WARDROBE_TRY_CATEGORIES:
        cat = page.query_selector(f'.subMenu-categories a[data-id="{cid}"]')
        if not cat:
            continue
        press(cat)
        nap(3)
        item = page.query_selector(".wardrobe-item-js")
        if not item:
            continue
        item.scroll_into_view_if_needed()
        item.click()
        nap(1.5)
        # pirmas MATOMAS spalvos langelis (sąraše būna ir paslėptų 0×0 – juos spaudžiant viskas užstringa)
        color = next((c for c in page.query_selector_all(".itemColorTooltip .color-list dd")
                      if c.evaluate("e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }")), None)
        if not color:
            continue
        color.click(timeout=10000)
        nap(2.5)
        mid = page.evaluate(WORN_JS)
        added = [x for x in mid if x not in before]
        if len(added) != 1 or any(x not in mid for x in before) or not page.evaluate(save_vis):
            open_page(page, WARDROBE_URL, quiet=True)  # pakeistų dėvimą daiktą – nieko nesaugant, iš naujo
            wait_for(page, "#rightThumbsList", timeout=15)
            continue
        press(page.query_selector("#save-wardrobe"))
        nap(3)
        close = page.query_selector(f"#thumb-item-id-{added[0]} .thumbnail-close-js")
        if close:
            press(close)
            nap(2.5)
            if sorted(page.evaluate(WORN_JS)) == sorted(before) and page.evaluate(save_vis):
                press(page.query_selector("#save-wardrobe"))
                nap(3)
        open_page(page, WARDROBE_URL, quiet=True)
        wait_for(page, "#rightThumbsList", timeout=15)
        final = page.evaluate(WORN_JS)
        if sorted(final) != sorted(before):
            log.warning("Drabužinė: įvaizdžio atkurti nepavyko (buvo %s, dabar %s) – patikrink drabužinę.", before, final)
            notify_problem(MSG_TASK_FAILING, task="drabužinė (įvaizdis neatkurtas)", n=1)
        return True
    return False


def salon_change(page):
    """
    Užduotis „Vieną kartą apsilankyk grožio salone (nepamiršk išsaugoti)“ (atnaujintas salonas – drabužinės stiliaus):
    blakstienos (kategorija 8) pakeičiamos kitomis, kurios neužrakintos ir be kainos, išsaugoma, tada grąžinamos
    senosios (tos pačios spalvos) ir vėl išsaugoma. Saugikliai: tik nemokami daiktai; valiutos ir išvaizda tikrinamos.
    """
    cur_js = "() => ['#player-dollars', '#player-emeralds', '#player-credits'].map(s => (document.querySelector(s) || {}).textContent)"
    app_js = "() => getCurrentAppearance().map(a => a.type + ':' + a.num + ':' + a.color).sort()"
    lash_js = "() => { const a = getCurrentAppearance().find(a => a.type == '8'); return a ? [String(a.num), String(a.color)] : null; }"
    save_vis = "() => { const b = document.querySelector('#save-bs-changes-btn'); return !!b && b.getClientRects().length > 0; }"
    items_js = """() => [...document.querySelectorAll('.bs-item-js')].filter(e => e.getClientRects().length).map(e => ({
        id: e.id, active: e.classList.contains('active'),
        free: !e.querySelector('.thumbnail-locked:not(.hidden)') && !e.querySelector('.thumbnail-bottom-price-js:not(.hidden)')}))"""

    def open_lashes():
        open_page(page, "/beauty_salon.php", quiet=True)
        if not wait_for(page, ".bs-category-js", timeout=20):
            return False
        cat = page.query_selector('.bs-category-js[data-id="8"]')
        if not cat:
            return False
        press(cat)
        nap(3)
        return wait_for(page, ".bs-item-js", timeout=10)

    def apply(item_id, color=None):
        el = page.query_selector(f"#{item_id}")
        if not el:
            return
        el.scroll_into_view_if_needed()
        el.click(timeout=10000)
        nap(2)
        colors = [c for c in page.query_selector_all("#itemColorTooltip a[id^=colorPicker], .itemColorTooltip .color-list dd")
                  if c.evaluate("e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; }")]
        if colors:  # jei rodomas spalvų pasirinkimas – ta pati (arba pirma) spalva
            pick = next((c for c in colors if color and c.get_attribute("id") == f"colorPicker{color}"), colors[0])
            pick.click(timeout=10000)
            nap(2)

    def save():
        b = page.query_selector("#save-bs-changes-btn")
        if b and page.evaluate(save_vis):
            b.click(timeout=10000)
            nap(4)
    if not open_lashes():
        return False
    cur0, app0, orig = page.evaluate(cur_js), page.evaluate(app_js), page.evaluate(lash_js)
    items = page.evaluate(items_js)
    worn = next((i for i in items if i["active"]), None)
    other = next((i for i in items if not i["active"] and i["free"]), None)
    if not orig or not worn or not other:
        return False
    apply(other["id"])
    if page.evaluate(lash_js) == orig or not page.evaluate(save_vis):
        return False
    save()
    if page.evaluate(cur_js) != cur0:
        log.warning("Grožio salonas: pasikeitė valiutos (%s → %s)!", cur0, page.evaluate(cur_js))
    open_lashes()
    apply(worn["id"], orig[1])
    save()
    open_lashes()
    if page.evaluate(app_js) != app0 or page.evaluate(cur_js) != cur0:
        log.warning("Grožio salonas: išvaizda / valiutos ne tokios kaip buvo (blakstienos %s → %s) – patikrink.",
                    orig, page.evaluate(lash_js))
        notify_problem(MSG_TASK_FAILING, task="grožio salonas (išvaizda neatkurta)", n=1)
    return True


def photo_quest(page):
    """
    Užduotis „Nusifotografuok“: fotobūdelėje (pasirinktas nemokamas fonas) paspaudžiamas fotografavimo mygtukas.
    Nuotrauka išsaugoma tik privačioje galerijoje – „Dalintis Ladygram'e“ NIEKADA nespaudžiama.
    """
    open_page(page, "/welcome.php", quiet=True)
    page.evaluate("() => window.StandaloneContext && window.StandaloneContext.showPhotoBooth()")
    if not wait_for(page, ".lg-photobooth-layout .take-photo-button", timeout=20):
        return False
    nap(2)
    shutter = page.query_selector(".lg-photobooth-layout .take-photo-button")
    shutter.click(timeout=10000)
    ok = wait_for(page, ".share-button", timeout=15)  # pasirodė nuotrauka („išsaugota galerijoje“)
    nap(1)
    open_page(page, "/welcome.php", quiet=True)  # langas uždaromas – niekas nebendrinama
    return ok


def ladygram_like(page):
    """Užduotis „Pamėgti ar komentuoti Ladygram įrašą“: pamėgstamas vienas dar nepamėgtas įrašas (širdelė)."""
    open_page(page, "/ladygram.php", quiet=True)
    if not wait_for(page, ".post-likes-toggle", timeout=20):
        return False
    for _ in range(8):
        el = next((e for e in page.query_selector_all(".post-likes-toggle")
                   if not e.evaluate("e => e.classList.contains('liked')")), None)
        if el:
            el.scroll_into_view_if_needed()
            el.click()
            nap(2.5)
            return el.evaluate("e => e.classList.contains('liked')")  # spaudžiama tik nepamėgta – niekada „atšaukti“
        page.mouse.wheel(0, 2500)
        nap(2.5)
    return False


def quest_link(page, quest_id):
    """
    Užduotis „apsilankyk ... (Instagram / Facebook)“: rodyklė pažymi užduotį atliktą tik atidarytame sąraše ir atidaro
    nuorodą naujame lange – todėl langas uždaromas ir iškart, to paties sąrašo viduje, paspaudžiama „Atsiimti“.
    """
    pages_before = set(page.context.pages)
    btn = page.query_selector(f"li.quest-{quest_id}-container .go-to-btn")
    if not btn:
        return False
    press(btn)
    nap(3)
    for extra in [pg for pg in page.context.pages if pg not in pages_before]:
        try:
            extra.close()
        except PlaywrightError:
            pass
    claim = f"li.quest-{quest_id}-container .claim-btn"
    if not visible(page, claim):  # sąrašas užsidarė – atidaromas be puslapio perkrovimo
        click(page, SEL_QUESTS_BTN)
        nap(2)
    b = page.query_selector(claim)
    if not b or not visible(page, claim) or "Atsiimti" not in (b.text_content() or ""):
        return False
    keys = int(b.get_attribute("data-battlepass-keys") or 0)
    press(b)
    nap(3)
    count("quests", quiet=True)
    count_earnings("Dienos užduotis (nuoroda)", {"earn_keys": keys}, src="quests")
    return True


def quest_goto(page, quest_id):
    """Paspaudžia užduoties „eiti“ rodyklę (pvz. Instagram, video); atsidariusius naujus langus uždaro."""
    pages_before = set(page.context.pages)
    btn = page.query_selector(f"li.quest-{quest_id}-container .go-to-btn")
    if not btn:
        return False
    press(btn)
    nap(8 if quest_id != "400017" else 45)  # video – palaukiama, kol prasisuks
    for extra in [pg for pg in page.context.pages if pg not in pages_before]:
        try:
            extra.close()
        except PlaywrightError:
            pass
    return True


def quests_autocomplete(page):
    """Kartą per žaidimo parą: atlieka neatliktas užduotis, kurias moka (niekada – „Atlikti pirkimą“)."""
    day = game_day()
    done = state.get("quests_auto") if isinstance(state.get("quests_auto"), dict) else {}
    if done.get("day") != day:
        done = {"day": day, "tried": []}
    quests = open_quest_list(page)
    if not quests:
        return False
    state["quests_auto"] = done  # šiandien sąrašas jau peržiūrėtas – kitą kartą tik po 01:01
    save_state()
    did = False
    for q in quests:
        if not q["open"] or q["id"] in QUEST_NEVER or q["id"] in QUEST_BY_TASKS or q["id"] in done["tried"]:
            continue
        kind = QUEST_AUTO.get(q["id"])
        done["tried"].append(q["id"])
        state["quests_auto"] = done
        save_state()
        if not kind:
            log.info("Dienos užduotis „%s“ (%s) – robotas jos dar nemoka.", q["name"], q["id"])
            continue
        log.info("Dienos užduotis „%s“ – atliekama.", q["name"])
        handler = {"wardrobe": wardrobe_change, "salon": salon_change, "ladygram_like": ladygram_like, "photo": photo_quest,
                   "link": lambda pg: quest_link(pg, q["id"]), "goto": lambda pg: quest_goto(pg, q["id"]),
                   "booster": boost_quest, "apartment": apartment_quest}[kind]
        try:
            ok = handler(page)
        except PlaywrightError as e:
            log.info("Dienos užduotis „%s“: %s", q["name"], short_error(e))
            ok = False
        after = {x["id"]: x for x in (open_quest_list(page) or [])}
        if ok and q["id"] in after and not after[q["id"]]["open"]:
            log.info("Dienos užduotis „%s“ atlikta.", q["name"])
            count("quests_auto", quiet=True)
            did = True
        else:
            log.info("Dienos užduoties „%s“ atlikti nepavyko – šiandien daugiau nebandysiu.", q["name"])
    return did


SEL_DAILY_CHEST_BTN = ".daily-chests .daily-chest .claim-btn"
CHEST_REWARDS_SEL = "#popupMessage .show-chest-won-rewards .thumbnail-container-js"


def chests_state():
    st = state.get("daily_chests")
    if not isinstance(st, dict) or st.get("day") != game_day():
        st = {"day": game_day(), "claimed": [], "next": 0}
        state["daily_chests"] = st
    return st


def chests_due():
    st = chests_state()
    return len(st["claimed"]) < 3 and time.time() >= st.get("next", 0)


def claim_daily_chests(page, list_open=False):
    """Dienos užduočių skrynios (100 / 300 / 600 raktų): atsiimamos, kai ant jų matomas „Atsiimti“."""
    st = chests_state()
    if not list_open:
        open_page(page, "/welcome.php", quiet=True)
        if not wait_for(page, SEL_QUESTS_BTN, timeout=15):
            return 0
        click(page, SEL_QUESTS_BTN)
        if not wait_for(page, ".daily-chests", timeout=10):
            st["next"] = time.time() + 3600
            save_state()
            return 0
        nap(1)
    claimed = 0
    for _ in range(3):
        btn = next((b for b in visible_elements(page, SEL_DAILY_CHEST_BTN)
                    if (b.text_content() or "").strip().startswith("Atsiimti")), None)
        if not btn:
            break
        idx = btn.evaluate("e => e.closest('.daily-chest').dataset.chestIndex") or "?"
        need = btn.evaluate("e => e.closest('.daily-chest').dataset.requiredKeys") or "?"
        press(btn)
        if not wait_for(page, CHEST_REWARDS_SEL, timeout=10):
            log.warning("Dienos skrynia (%s raktų) neatsidarė – stabdoma.", need)
            want_html()
            break
        nap(1)
        earned = {}
        for r in page.evaluate(SEASON_REWARDS_JS, CHEST_REWARDS_SEL):
            if r.get("kind") and r.get("amount"):
                key = SEASON_KINDS.get(r["kind"], "earn_" + r["kind"].replace("-", "_"))
                earned[key] = earned.get(key, 0) + r["amount"]
        count("daily_chests", quiet=True)
        count_earnings(f"Dienos skrynia ({need} raktų)", earned, src="quests")
        claimed += 1
        if idx not in st["claimed"]:
            st["claimed"].append(idx)
        ok = page.query_selector("#inform-buttons-container button")
        if ok and ok.is_visible():
            press(ok)
        else:
            page.keyboard.press("Escape")
        nap(1.5)
    st["next"] = time.time() + 3600  # likusios dar nepasiekiamos – patikrinti po valandos
    save_state()
    return claimed


def quests_task(page):
    """Dienos užduotys: kartą per parą atliekamos tos, kurias robotas moka; atsiimami atliktų užduočių raktai ir skrynios."""
    if (state.get("quests_auto") or {}).get("day") != game_day() and quests_autocomplete(page):
        state.pop("quests_idle_badge", None)
    if chests_due():
        claim_daily_chests(page)
    badge = fresh_header(page, max_age=HEADER_MAX_AGE).get("quests")
    idle = state.get("quests_idle_badge")
    if badge == 0:
        if idle is not None:
            state.pop("quests_idle_badge", None)
            save_state()
        return None  # atliktų užduočių nėra – tyliai
    if badge is not None and idle is not None and badge <= idle and time.time() < state.get("quests_idle_until", 0):
        return None  # ženkliukas rodo tiek pat, kiek praeitą kartą, kai atsiimti nebuvo ko – tyliai (bet ne ilgiau 2 val.)
    open_page(page, "/welcome.php")
    if not wait_for(page, SEL_QUESTS_BTN, timeout=15):
        log.warning("Dienos užduočių mygtukas nerastas.")
        return None
    click(page, SEL_QUESTS_BTN)
    if not wait_for(page, SEL_QUEST_BOX, timeout=10):
        log.warning("Dienos užduočių sąrašas neatsidarė.")
        return None
    nap(1)
    claimed = 0
    for _ in range(15):
        buttons = visible_elements(page, SEL_QUEST_CLAIM)
        if not buttons:
            break
        btn = buttons[0]
        # Saugiklis: tik „Atsiimti“; rodyklių (go-to-btn – mokėjimai, video) niekada nespaudžiama
        if "Atsiimti" not in (btn.text_content() or ""):
            log.warning("Užduoties mygtukas atrodo kitaip nei tikėtasi, dėl saugumo nespaudžiama.")
            break
        quest_id = btn.get_attribute("data-quest") or "?"
        name = btn.evaluate("e => { const p = e.closest('li') && e.closest('li').querySelector('.rows p');"
                            " return p ? p.textContent.trim() : ''; }") or quest_id
        keys = int(btn.get_attribute("data-battlepass-keys") or 0)
        press(btn)
        claimed += 1
        count("quests", quiet=True)
        count_earnings(f"Dienos užduotis „{name}“", {"earn_keys": keys}, src="quests")
        random_delay()
        for _ in range(10):  # palaukiama, kol ta užduotis nebebus „neatsiimta“
            if not page.query_selector(f"li.fs-daily-task-box.unclaimed .claim-btn[data-quest='{quest_id}']"):
                break
            nap(0.5)
        else:
            log.warning("Užduotis „%s“ neatsiėmė – stabdoma.", name)
            break
    if claimed:  # nauji raktai gali atrakinti skrynią
        claim_daily_chests(page, list_open=True)
    if not claimed:
        if badge != state.get("quests_idle_badge"):
            log.info("Atsiimamų dienos užduočių nėra (ženkliukas rodo %s) – patikrinsiu, kai padidės, arba po 2 val.", badge)
        if badge:
            state["quests_idle_badge"] = badge
            state["quests_idle_until"] = time.time() + 2 * 3600
            save_state()
    elif "quests_idle_badge" in state:
        state.pop("quests_idle_badge", None)
        save_state()
    return None


SEASON_CLAIM_JS = """() => {
    // Tik matomi mygtukai su tekstu „Atsiimti“, be jokios kainos ir ne išjungti;
    // pirmiausia – sezono užduoties mygtukas (btn-arrow-right)
    const bad = '[class*="price"], [class*="currency"], [class*="diamond"], [class*="credit"]';
    const ok = e => e.getClientRects().length > 0 && /^Atsiimti\\b/.test((e.textContent || '').trim())
        && !e.querySelector(bad) && !/disabled/.test(e.className) && !e.disabled && !e.closest('li.fs-daily-task-box');
    const all = [...document.querySelectorAll('button.btn-arrow-right'), ...document.querySelectorAll('button, a, .btn-round')];
    const btn = all.find(ok);
    if (!btn) return null;
    btn.setAttribute('data-ap-season', '1');
    return (btn.textContent || '').trim();
}"""

SEASON_REWARDS_JS = """sel => [...document.querySelectorAll(sel)].map(t => {
    const cur = [...t.querySelectorAll('.thumbnail-currency')].find(e => !e.classList.contains('hidden'));
    const amt = t.querySelector('.thumbnail-resource-amount-js');
    const m = cur ? cur.className.match(/thumbnail-currency-([a-z-]+)/) : null;
    return {kind: m ? m[1] : null, title: (t.getAttribute('title') || '').trim(),
            amount: amt && !amt.classList.contains('hidden') ? (parseInt(amt.textContent.replace(/\\D/g, '')) || 0) : 0};
})"""

SEASON_KINDS = {"emeralds": "earn_emerald", "dollars": "earn_dollars", "diamonds": "earn_diamonds",
                "fashion-points": "earn_fashion_points"}


def season_task(page):
    """Prizai (išjungta pagal nutylėjimą): mados sezono prizai ir pasiekimų prizai. Nieko neperka."""
    season_rewards(page)
    extra_wheel_spins(page)
    ach_badge = fresh_header(page, max_age=HEADER_MAX_AGE).get("ach")
    if ach_badge:
        log.info("Pasiekimų ženkliukas dega (%s) – atsiimama dabar.", ach_badge)
    if ach_badge or time.time() >= state.get("ach_next", 0):
        claimed = achievements_claim(page)
        state["ach_next"] = time.time() + (ACHIEVEMENTS_CHECK_H * 3600 if claimed is not None else ERROR_RETRY_MIN * 60)
        save_state()
    return None


def season_rewards(page):
    """Mados sezonas: atsiima įvykdytų sezono užduočių prizus, nieko neperka."""
    if fresh_header(page, max_age=HEADER_MAX_AGE).get("season_claim") == 0:
        return None  # sezono prizų nėra – tyliai (jei skaičius nežinomas – patikrinama)
    claimed = 0
    for _ in range(10):
        open_page(page, "/welcome.php")
        if claimed and header.get("season_claim") == 0:
            break
        if not wait_for(page, SEL_SEASON_BTN, timeout=15):
            log.warning("Sezono mygtukas nerastas.")
            break
        click(page, SEL_SEASON_BTN)
        nap(3)
        if not page.evaluate(SEASON_CLAIM_JS) or not click(page, "[data-ap-season='1']"):
            break
        claimed += 1
        count("season_claims", quiet=True)
        # po trumpos animacijos parodomi laimėjimai
        rewards = []
        for _ in range(16):
            nap(0.5)
            rewards = page.evaluate(SEASON_REWARDS_JS, SEL_SEASON_REWARD)
            if rewards and all(r["kind"] or r["title"] for r in rewards):
                break
        earned, items = {}, []
        for r in rewards:
            key = SEASON_KINDS.get(r["kind"] or "", "earn_" + (r["kind"] or "").replace("-", "_"))
            if r["kind"] and r["amount"]:
                earned[key] = earned.get(key, 0) + r["amount"]
            else:
                items.append(r["title"] or "daiktas")
        count_earnings("Mados sezono prizas", earned, src="season")
        for item in items:
            count("season_items", note=item)
        random_delay()
    if not claimed:
        log.info("Sezono prizų mygtuko „Atsiimti“ nerasta (be kainos).")
    return None


TP_ZONES_JS = """sel => [...document.querySelectorAll(sel)].map((z, i) => {
    const t = s => { const e = z.querySelector(s); return e ? e.textContent.trim() : ''; };
    const m = t('.items-count').match(/(\\d+)\\s*\\/\\s*(\\d+)/);
    const btn = z.querySelector('.travel-to-zone button');
    return {i, name: t('.zone-name'), have: m ? +m[1] : null, total: m ? +m[2] : null,
            active: z.classList.contains('active'), button: !!btn,
            paid: !!(btn && btn.querySelector('[class*="credit"], [class*="diamond"]'))};
})"""

TP_TIMER_JS = """() => {
    const t = [...document.querySelectorAll('span.timer')]
        .find(e => /kelion/i.test(e.textContent) && e.getClientRects().length > 0);
    return t ? (t.querySelector('b') || t).textContent.trim() : null;
}"""


ZONE_INFO_JS = """() => {
    const t = s => { const e = document.querySelector(s); return e ? e.textContent.trim() : null; };
    const circles = [...document.querySelectorAll('.currency-tries .currency-circle')];
    return {zone: t('.header-wrapper-zone .header-title'),
            stay: t('.teleport-zone-timeleft-wrapper .timer b'),
            next_try: t('.currency-timer-new-try .timer b'),
            tries: circles.length ? circles.filter(c => c.classList.contains('currency-circle-full')).length : null,
            max_tries: circles.length || null};
}"""


def in_zone(page):
    """Ar rodoma zonos lenta (ne zonų sąrašas)."""
    return visible(page, ".header-wrapper-zone") or bool(visible_elements(page, SEL_GRID_SQUARE))


def teleport_task(page):
    """
    Teleportacijos renginys. Kartą per parą (ne anksčiau nei TELEPORT_TRAVEL_AFTER val.) nemokamai
    nukeliauja į zoną; būdamas zonoje atidarinėja langelius, kai yra bandymų (jie atsistato kas ~20 min.).
    Niekada nemoka deimantais.
    """
    if not GRID_EVENT_PATH:
        log.info("Renginio puslapis nenustatytas (GRID_EVENT_PATH).")
        return 12 * 3600
    open_page(page, GRID_EVENT_PATH, quiet=True)
    if not wait_for(page, f"{SEL_TP_ZONE}, {SEL_GRID_SQUARE}, .header-wrapper-zone", timeout=15):
        log.info("Teleportacijos renginys nerastas – gal baigėsi? Tikrinsiu po 12 val.")
        return 12 * 3600
    if in_zone(page):
        return play_zone(page)
    traveled, wait = teleport_travel(page)
    if not traveled:
        return wait
    open_page(page, GRID_EVENT_PATH, quiet=True)  # po kelionės – tiesiai į lentą
    wait_for(page, f"{SEL_GRID_SQUARE}, .header-wrapper-zone", timeout=15)
    return play_zone(page) if in_zone(page) else 10 * 60


def play_zone(page):
    """Zonoje: atidaro tiek langelių, kiek yra bandymų, ir apskaičiuoja, kada grįžti."""
    grid_event_task(page, already_open=True)
    info = page.evaluate(ZONE_INFO_JS)
    stay = parse_timer(info.get("stay"))
    next_try = parse_timer(info.get("next_try"))
    log.info("Zona „%s“: bandymų %s/%s%s%s", info.get("zone") or "?",
             info.get("tries") if info.get("tries") is not None else "?", info.get("max_tries") or "?",
             f", kitas po {fmt_duration(next_try)}" if next_try else "",
             f", zonoje liko {fmt_duration(stay)}" if stay else "")
    # Ateiti, kai bandymai beveik pilni (pilni jie nebeatsistato), bet ne rečiau nei kas valandą
    tries, mx = info.get("tries"), info.get("max_tries")
    per_try = 20 * 60
    if next_try and tries is not None and mx:
        wait = next_try + max(0, mx - tries - 1) * per_try + 30
    else:
        wait = next_try + 30 if next_try else 20 * 60
    wait = max(60, min(wait, 60 * 60))
    if stay and stay < wait:
        wait = stay + COOLDOWN_BUFFER_SEC  # zonos laikas baigsis anksčiau – tada tikrinsime kelionę
    return wait


def seconds_until_allowed(ts):
    """Jei laikas ts patenka prieš TELEPORT_TRAVEL_AFTER valandą – nukelia iki tos valandos."""
    at = datetime.fromtimestamp(ts)
    if at.hour < TELEPORT_TRAVEL_AFTER:
        at = at.replace(hour=TELEPORT_TRAVEL_AFTER, minute=0, second=30, microsecond=0)
    return max(60, at.timestamp() - time.time())


def teleport_travel(page):
    """Nemokama kelionė į zoną. Grąžina (ar nukeliauta, po kiek sekundžių vėl tikrinti)."""
    zones = page.evaluate(TP_ZONES_JS, SEL_TP_ZONE)
    unfinished = [z for z in zones if z["total"] and z["have"] < z["total"]]
    # pastaba: klasė „active“ nereiškia „čia esi“ – kai kelionė nemokama, ją turi visos zonos
    log.info("Zonos: %s", ", ".join(f"{z['name']} {z['have']}/{z['total']}" for z in zones))
    if not unfinished:
        log.info("Visos zonos surinktos.")
        return False, 12 * 3600
    if TELEPORT_ZONE == "lygiai":
        target = min(unfinished, key=lambda z: z["have"] / z["total"])
    else:
        target = unfinished[0]

    # laikmatis matomas zonos aprašyme
    page.evaluate("([sel, i]) => { const b = document.querySelectorAll(sel)[i].querySelector('.open-zone-details-button');"
                  " if (b) b.click(); }", [SEL_TP_ZONE, target["i"]])
    nap(2)
    timer = page.evaluate(TP_TIMER_JS)
    left = parse_timer(timer)
    if left:
        wait = seconds_until_allowed(time.time() + left + COOLDOWN_BUFFER_SEC)
        log.info("Nemokama kelionė po %s (tikslas – %s, %d/%d); keliausiu %s.", timer, target["name"],
                 target["have"], target["total"], when(time.time() + wait))
        return False, wait
    if datetime.now().hour < TELEPORT_TRAVEL_AFTER:
        wait = seconds_until_allowed(time.time())
        log.info("Nemokama kelionė jau galima, bet keliausiu po %02d:00 (tikslas – %s).",
                 TELEPORT_TRAVEL_AFTER, target["name"])
        return False, wait

    if not target["button"] or target["paid"]:
        log.warning("Kelionė į „%s“ atrodo mokama arba mygtuko nėra – nespaudžiama.", target["name"])
        return False, 3600
    page.evaluate("([sel, i]) => document.querySelectorAll(sel)[i].querySelector('.travel-to-zone button').click()",
                  [SEL_TP_ZONE, target["i"]])
    count("clicks", quiet=True)
    count("teleport_trips", note=target["name"])
    nap(3)
    return True, 0


TRIES_JS = """() => { const c = [...document.querySelectorAll('.currency-tries .currency-circle')];
    return c.length ? c.filter(e => e.classList.contains('currency-circle-full')).length : null; }"""


# ----------------------------------------------------------------------------
# Renginiai: atpažįstama, kuris vyksta, ir paleidžiamas tinkamas modulis
# ----------------------------------------------------------------------------
EVENTS_JS = """() => [...document.querySelectorAll('#header-events-container li.header-event-banner')].map(li => {
    const a = li.querySelector('a[href*="/events/"]');
    const t = li.querySelector('[data-time-left]');
    const title = li.querySelector('.item-title'), kind = li.querySelector('.item-type');
    const type = (li.className.match(/event-type-([\\w-]+)/) || [])[1] || '';
    return {type, id: li.dataset.id || '',
            // kalendorius neturi puslapio (atsidaro langu) – jam sudaromas sąlyginis adresas
            href: a ? a.getAttribute('href') : (type === 'calendar' && li.dataset.id ? '/calendar/' + li.dataset.id : ''),
            title: title ? title.textContent.trim() : '',
            kind: kind ? kind.firstChild && kind.firstChild.textContent.trim() : '',
            flashback: li.dataset.is_flashback === '1',
            left: t ? +t.dataset.timeLeft || null : null};
})"""


EVENT_HANDLERS = ("teleport", "solitaire", "map", "gifts", "fashion_magazine", "dice", "calendar", "blocks", "slot", "board", "memory")  # renginiai, kuriuos robotas moka

# Visi žaidimo renginių tipai: skaitomi iš kartojamo turinio filtro („Peržiūrėti visą kartojamą turinį“) kartą per parą
# ir laikomi state["event_types_all"] ({tipas: pavadinimas}), kad būtų matyti, kurių robotas dar nemoka.
EVENT_CATALOG_EVERY = 24 * 3600
EVENT_TYPE_TILES_JS = """() => [...document.querySelectorAll('.flashback-content-tab-content-tile[data-category-type="event_types"]')]
    .map(t => ({type: t.dataset.dataType || '', name: (t.textContent || '').replace(/\\s+/g, ' ').trim()}))
    .filter(t => t.type)"""


def read_event_type_tiles(page):
    """Renginių tipai iš atidaryto kartojamo turinio filtro: {tipas: pavadinimas}. Tuščias, jei filtro nėra."""
    return {t["type"]: t["name"] or t["type"] for t in page.evaluate(EVENT_TYPE_TILES_JS)}


def note_event_types(found):
    """Įsimena žaidimo renginių tipus ir praneša, kurių robotas dar nemoka (išsamiai – kai atsiranda naujų)."""
    if not found:
        return
    known = state.get("event_types_all") if isinstance(state.get("event_types_all"), dict) else {}
    new = [t for t in found if t not in known]
    known.update(found)
    state["event_types_all"] = known
    state["event_types_checked"] = time.time()
    save_state()
    if not new:
        return
    missing = sorted(t for t in known if t not in EVENT_HANDLERS)
    log.info("Žaidimo renginių tipų: %d, robotas moka %d.%s", len(known), len(known) - len(missing),
             (" Dar nemoka: " + ", ".join(f"{known[t]} ({t})" for t in missing)) if missing else " Moka visus!")
    fresh = [t for t in new if t not in EVENT_HANDLERS]
    if fresh and len(new) < len(known):  # ne pirmas skaitymas – iš tiesų atsirado naujas tipas
        log.warning("Žaidime atsirado naujas renginio tipas, kurio robotas nemoka: %s.",
                    ", ".join(f"{known[t]} ({t})" for t in fresh))


def catalog_event_types(page):
    """
    Kartą per parą atidaro „Peržiūrėti visą kartojamą turinį“ ir iš filtro perskaito visus renginių tipus.
    Nieko nespaudžia, tik skaito. Grąžina True, jei langas buvo atidarytas (tada puslapį verta atnaujinti).
    """
    if time.time() - state.get("event_types_checked", 0) < EVENT_CATALOG_EVERY:
        return False
    state["event_types_checked"] = time.time()  # nepavykus – kitas bandymas po paros
    save_state()
    if not page.evaluate("""() => { const b = document.querySelector('.view-all-flashbacks-button-js');
            if (b) b.click(); return !!b; }"""):
        log.info("Renginių tipų sąrašas: mygtuko „Peržiūrėti visą kartojamą turinį“ nerasta.")
        return False
    try:
        if not wait_for(page, ".more-flashbacks-list-js, .flashbacks-filter-header-wrapper", timeout=15):
            log.info("Renginių tipų sąrašas: kartojamo turinio langas neatsidarė.")
            return True
        nap(2)
        found = read_event_type_tiles(page)
        if not found:
            click(page, ".flashbacks-filter-header-wrapper .filter-icon")
            nap(1.5)
            found = read_event_type_tiles(page)
        if found:
            note_event_types(found)
        else:
            log.info("Renginių tipų sąrašas: filtre renginių tipų nerasta.")
            want_html()
    finally:
        page.keyboard.press("Escape")
    return True


# ----------------------------------------------------------------------------
# Dovanų renginys: keksiukai gaunami laimint dvikovas arenoje. Kai jų užtenka – perkama DIDŽIAUSIA dovana
# (keksiukai + smaragdai), atidaroma nemokamai, kai baigiasi laukimas (arba iš karto – „dovanos dabar“).
# Deimantais niekada nemokama: spaudžiamas tik mygtukas su keksiukų ir smaragdų kaina.
# ----------------------------------------------------------------------------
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
    st = state.get("gifts_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def gifts_add_spent(n):
    st = state.get("gifts_spent")
    if not isinstance(st, dict) or st.get("day") != game_day():
        st = state["gifts_spent"] = {"day": game_day(), "em": 0}
    st["em"] += n
    count("gifts_emeralds", n, quiet=True)
    save_state()


def gifts_daily_limit():
    v = state.get("gifts_daily_emeralds", GIFTS_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else GIFTS_DAILY_EMERALDS


def header_emeralds(page):
    try:
        return page.evaluate("() => parseInt(String(LadyHeader.getLadyStat('emeralds')).replace(/\\D/g, '')) || 0")
    except PlaywrightError:
        return 0


def emerald_reserve():
    v = state.get("emerald_reserve", EMERALD_RESERVE)
    return v if isinstance(v, int) and v >= 0 else EMERALD_RESERVE


def reserve_allows(cost, what, page=None):
    """Bendras smaragdų rezervas: leidžiama išleisti tik tiek, kad liktų bent emerald_reserve().
    Smaragdų nepavykus perskaityti – neleidžiama (saugiau)."""
    page = page or ctl.page
    have = header_emeralds(page) if page is not None else 0
    if have > 0 and have - cost >= emerald_reserve():
        return True
    key = f"{what}:{game_day()}"
    if state.get("reserve_noted") != key:
        state["reserve_noted"] = key
        log.info("%s: smaragdų %s – paliekamas rezervas %d, daugiau neišleidžiama (rezervas <N> – pakeisti).",
                 what, have or "?", emerald_reserve())
    return False


def gifts_close_popups(page):
    """Uždaro pasiūlymų (pirkimų už pinigus) langus – tik kryželiu."""
    page.evaluate("""() => [...document.querySelectorAll('.btn-popup-close, .btn-close-popup')]
        .filter(b => b.getClientRects().length).forEach(b => b.click())""")
    nap(1)


def gifts_open(page, g, left_sec):
    """Atidaro vieną tos rūšies dovaną (nemokamai arba, jei leista, už smaragdus). Grąžina True, jei atidaryta."""
    if g["openCredits"]:
        return False
    cost = g["openEm"] or 0
    if cost:
        late = left_sec is not None and left_sec < 2 * 3600  # renginys tuoj baigsis – geriau atidaryti nei prarasti
        if not (state.get("gifts_open_now") or late):
            return False
        if gifts_spent_today() + cost > gifts_daily_limit() or header_emeralds(page) - cost < GIFTS_KEEP_EMERALDS:
            return False
        if not reserve_allows(cost, "Dovanos", page):
            return False
    btn = page.query_selector(f".gift-item-wrapper.{g['size']} .consume-gift-button-wrapper button")
    if not btn or not btn.is_visible():
        return False
    press(btn)
    if not wait_for(page, GIFT_REWARDS_SEL, timeout=12):
        log.warning("Dovana neatsidarė – stabdoma.")
        want_html()
        return False
    nap(1.5)
    earned = {}
    for r in page.evaluate(SEASON_REWARDS_JS, GIFT_REWARDS_SEL):
        if r.get("kind") and r.get("amount"):
            key = SEASON_KINDS.get(r["kind"], "earn_" + r["kind"].replace("-", "_"))
            earned[key] = earned.get(key, 0) + r["amount"]
    items = page.evaluate("""sel => [...document.querySelectorAll(sel)].filter(t => !t.querySelector(
        '.thumbnail-currency:not(.hidden)')).length""", GIFT_REWARDS_SEL)
    if cost:
        gifts_add_spent(cost)
    count("gifts_opened", quiet=True)
    count_earnings(f"Dovana ({g['size']})" + (f", daiktų {items}" if items else ""), earned, src="gifts")
    ok = page.query_selector(".gifts-rewards-won-screen button")
    if ok and ok.is_visible():
        press(ok)
    nap(1.5)
    return True


def gifts_task(page, path, left_sec=None):
    limit = gifts_daily_limit()
    open_page(page, path, quiet=True)
    if not wait_for(page, ".gifts-list-wrapper", timeout=15):
        log.info("Dovanų renginys neatsidarė – tikrinsiu po valandos.")
        return 3600
    nap(2)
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
    late = left_sec is not None and left_sec < GIFTS_LAST_HOURS * 3600
    while limit and bought < 5:
        st = page.evaluate(GIFTS_JS)
        cup = st["cupcakes"] or 0
        order = [g for g in st["gifts"] if g["size"] == "big"] if not late else \
            sorted(st["gifts"], key=lambda g: -(g["cup"] or 0))
        g = next((g for g in order if g["cup"] and g["em"] is not None and cup >= g["cup"]), None)
        if not g:
            break
        if gifts_spent_today() + g["em"] > limit:
            log.info("Dovanos: šiandien jau išleista %d smaragdų (riba %d).", gifts_spent_today(), limit)
            break
        if header_emeralds(page) - g["em"] < GIFTS_KEEP_EMERALDS:
            log.info("Dovanos: smaragdų per mažai (paliekama bent %d).", GIFTS_KEEP_EMERALDS)
            break
        if not reserve_allows(g["em"], "Dovanos", page):
            break
        btn = page.query_selector(f".gift-item-wrapper.{g['size']} .buy-gift-buttons-row button:has(.price-tag-currency)")
        if not btn or btn.query_selector(".price-tag-credits") or not btn.query_selector(".price-tag-emeralds"):
            log.warning("Dovanų pirkimo mygtukas atrodo kitaip nei tikėtasi – nespaudžiama.")
            break
        press(btn)
        if not wait_for(page, ".gifts-purchase-popup-wrapper", timeout=10):
            log.warning("Dovanos pirkimas nepatvirtintas – stabdoma.")
            want_html()
            break
        nap(1)
        gifts_add_spent(g["em"])
        count("gifts_bought", quiet=True)
        bought += 1
        log.info("Dovanos: nupirkta %s dovana (%d keksiukų + %d smaragdų).", GIFT_SIZES.get(g["size"], g["size"]), g["cup"], g["em"])
        later = page.query_selector(".gifts-purchase-popup-wrapper .buttons-row button:not(.btn-price-tag)")
        if later and later.is_visible():
            press(later)  # atidaroma vėliau – žr. 1) (iš karto tik su „dovanos dabar“)
        nap(1.5)
        if state.get("gifts_open_now") or late:
            st = page.evaluate(GIFTS_JS)
            g2 = next((x for x in st["gifts"] if x["size"] == g["size"]), None)
            if g2 and g2["open"] and gifts_open(page, g2, left_sec):
                opened += 1
    st = page.evaluate(GIFTS_JS)
    big = next((g for g in st["gifts"] if g["size"] == "big"), {})
    waiting = sum(g["count"] for g in st["gifts"])
    log.info("Dovanos: keksiukų %s%s, laukia atidarymo %d%s.", st["cupcakes"],
             f" / {big.get('cup')} didžiausiai" if big.get("cup") else "", waiting,
             f" (nemokamai po {st['freeIn']})" if waiting and st["freeIn"] else "")
    free_in = parse_duration(st["freeIn"]) if waiting and st["freeIn"] else None
    wait = 60 * 60  # keksiukai kaupiasi per dvikovas
    if free_in:
        wait = min(wait, free_in + 60) if free_in < 3600 else wait
    return wait


# ----------------------------------------------------------------------------
# Mados žurnalas (fashion_magazine): 11x11 lentelėje paslėptos žvaigždžių figūros (kaip „laivų mūšis“).
# Figūrų formos – iš žaidimo kodo; kiekviena užbaigta figūra = drabužis, visos zonos figūros = papildomas prizas.
# Ėjimas kainuoja smaragdus (3), ėjimai atsistato laikui bėgant. KAI ĖJIMŲ NĖRA, ŽAIDIMAS LANGELĮ ATIDARO UŽ
# DEIMANTUS BE PERSPĖJIMO – todėl prieš kiekvieną paspaudimą tikrinami ėjimai ir kainos ženkliukas, o deimantams
# sumažėjus užduotis sustabdoma. Nemokami priedai (5 langelių linija, 3x3) tempiami ant tikėtiniausios vietos.
# Zonos laikas (4 val.) pratęsiamas už smaragdus, kad neprarastume pusiau rastų figūrų.
# ----------------------------------------------------------------------------
FM_DAILY_EMERALDS = 250          # mados žurnalas: ne daugiau tiek smaragdų per parą („zurnalas <N>“; 0 – nežaisti)
FM_EXTEND_BEFORE_MIN = 25        # pratęsti zonos laiką, kai liko mažiau nei tiek minučių (jei dar yra figūrų)
FM_TRY_SEC = 20 * 60             # ėjimas atsistato maždaug kas tiek (tikslus laikas – iš žaidimo)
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


def fm_choose(n, empty, stars, completed, figures):
    dens = fm_density(n, empty, stars, completed, figures)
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
    st = state.get("fm_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def fm_add_spent(n):
    state["fm_spent"] = {"day": game_day(), "em": fm_spent_today() + int(n)}
    save_state()


def fm_daily_limit():
    v = state.get("fm_daily_emeralds", FM_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else FM_DAILY_EMERALDS


class FmSpy:
    """Surenka žaidimo GraphQL atsakymus (tik skaitymui) – iš jų žinoma tikra lentelės būsena."""
    def __init__(self, page, ops=("FashionMagazine",)):
        self.page, self.items, self.ops = page, [], ops
        page.on("response", self._on)

    def _on(self, r):
        if "graphql" not in r.url:
            return
        try:
            op = json.loads(r.request.post_data or "{}").get("operationName") or ""
            if any(o in op for o in self.ops):
                self.items.append((op, r.json()))
        except Exception:
            pass

    def close(self):
        try:
            self.page.remove_listener("response", self._on)
        except Exception:
            pass

    def wait(self, op_part, start, timeout=10):
        for _ in range(int(timeout * 2)):
            hit = [b for op, b in self.items[start:] if op_part in op]
            if hit:
                return hit[-1]
            self.page.wait_for_timeout(500)  # (time.sleep neperduotų puslapio įvykių)
        return None


def fm_parse(zone_info):
    mp = zone_info["map"]
    n = len(mp)
    cells = [(r, c, mp[r][c]) for r in range(n) for c in range(n)]
    empty = {(r, c) for r, c, v in cells if v["is_opened"] and v["value"] == "+"}
    stars = {(r, c) for r, c, v in cells if v["is_opened"] and v["value"] == "P"}
    done = {(r, c) for r, c, v in cells if v["is_opened"] and v["value"] == "S"}
    return n, empty, stars, done


def fm_figures_left(info):
    zone = next((z for z in info["zones_info"] if z["id"] == info.get("active_zone_id")), None)
    if not zone:
        return []
    return [f for rw in zone["rewards"]["regular"] if (rw.get("owned_amount") or 0) < (rw.get("total_amount") or 1)
            for f in (rw.get("figures") or [])]


def fm_credits(page):
    try:
        return page.evaluate("() => parseInt(String(LadyHeader.getLadyStat('credits')).replace(/\\D/g, ''))")
    except PlaywrightError:
        return None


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
        btn = next((b for b in visible_elements(page, "button, .btn-round")
                    if (b.text_content() or "").strip().upper() == "ĮEITI"), None)
        if btn or waited >= timeout:
            return btn
        if waited >= 5:  # mygtukas vis dar nematomas – gal jį dengia iššokęs langas
            for close in visible_elements(page, ".custom-popup-js .btn-popup-close, .popup .btn-popup-close"):
                try:
                    press(close)
                except PlaywrightError:
                    pass
        nap(1)
        waited += 1


def fashion_magazine_task(page, path, left_sec=None):
    """Mados žurnalas: įeina į zoną, naudoja nemokamus priedus ir ėjimus už smaragdus pagal figūrų tikimybes."""
    if fm_daily_limit() == 0:
        return 6 * 3600
    spy = FmSpy(page)
    try:
        return _fashion_magazine(page, path, spy)
    finally:
        spy.close()


def _fashion_magazine(page, path, spy):
    start = len(spy.items)
    open_page(page, path, quiet=True)
    body = spy.wait("FashionMagazine", start, timeout=15)
    if not body:
        log.info("Mados žurnalas: puslapio duomenų negauta – bandysiu po 30 min.")
        want_html()
        return 30 * 60
    info = body["data"]["fashionmagazine"]["EventInfo"]
    if info.get("is_event_completed"):
        log.info("Mados žurnalas: renginys užbaigtas.")
        return 12 * 3600
    credits0 = fm_credits(page)
    if not info.get("active_zone_id"):
        wait_free = max(0, int(info.get("next_free_game_time") or 0) - time.time()) if (info.get("next_free_game_time") or 0) > 10 ** 9 \
            else int(info.get("next_free_game_time") or 0)
        price = info.get("price_enter_zone") or {}
        if wait_free > 0 or price.get("credits") or price.get("emeralds"):
            log.info("Mados žurnalas: nemokamai įeiti bus galima po %s.", fmt_duration(wait_free or 3600))
            return max(60, wait_free or 3600) + COOLDOWN_BUFFER_SEC
        btn = fm_enter_button(page)
        if not btn:
            log.info("Mados žurnalas: mygtuko „Įeiti“ nerasta – bandysiu po 15 min.")
            want_html()
            return 15 * 60
        start = len(spy.items)
        press(btn)
        body = spy.wait("EnterRandomZone", start, timeout=15)
        if not body:
            return 10 * 60
        count("fm_zones", note=body["data"]["fashionmagazine"]["EnterRandomZoneMutation"]["zone_info"]["name"])
        nap(3)
        start = len(spy.items)
        open_page(page, path, quiet=True)
        body = spy.wait("FashionMagazine", start, timeout=15)
        if not body:
            return 10 * 60
        info = body["data"]["fashionmagazine"]["EventInfo"]
    zi = info["zone_info"]
    figures = fm_figures_left(info)
    zone_name = zi.get("name") or "?"
    wait_for(page, FM_SQUARE_SEL, timeout=15)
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
                            count("fm_boosters", note=f"{len(shape)} langelių")
                            actions += 1
                            figures = fm_after_open(d, figures)
                            continue
                log.info("Mados žurnalas: priedo panaudoti nepavyko – toliau be jo.")
                zi = dict(zi, boosters_info=[b for b in zi["boosters_info"] if b is not booster])
                continue
        # 2) ėjimai už smaragdus – tik kai jų yra ir kaina tikrai smaragdais
        osi = zi.get("open_square_info") or {}
        tries = int(osi.get("emerald_tries_amount") or 0)
        price = int(osi.get("open_square_price_emeralds") or 0)
        if tries <= 0 or not price:
            break
        if fm_spent_today() + price > fm_daily_limit():
            log.info("Mados žurnalas: šiandien išleista %d/%d smaragd. – daugiau neatidaroma.", fm_spent_today(), fm_daily_limit())
            break
        if not reserve_allows(price, "Mados žurnalas", page):
            break
        tag = page.query_selector(".zone-grid-price-area-wrapper .square-price-tag")
        if not tag or "icon-currency-emeralds" not in (tag.get_attribute("class") or "").split():
            log.info("Mados žurnalas: kaina ne smaragdais – nespaudžiama.")
            break
        r, c = cell
        start = len(spy.items)
        press(page.query_selector_all(FM_SQUARE_SEL)[r * n + c])
        body = spy.wait("OpenGridBox", start)
        if not body:
            log.warning("Mados žurnalas: atsakymo negauta – stabdoma.")
            break
        d = body["data"]["fashionmagazine"]["OpenGridBoxMutation"]
        if d.get("status") != 1 or not d.get("zone_info"):
            log.info("Mados žurnalas: žaidimas nepriėmė ėjimo (%s).", d.get("message"))
            break
        zi = d["zone_info"]
        fm_add_spent(price)
        count("fm_emeralds", price, quiet=True)
        v = zi["map"][r][c]["value"]
        count("fm_opened", note=f"{r + 1} eil., {c + 1} stulp.: " + {"+": "tuščia", "P": "ŽVAIGŽDĖ", "S": "FIGŪRA BAIGTA"}.get(v, v))
        if v in ("P", "S"):
            count("fm_stars", quiet=True)
        figures = fm_after_open(d, figures)
        actions += 1
        credits = (d.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            log.warning("Mados žurnalas: DEIMANTŲ SUMAŽĖJO (%s → %s) – užduotis sustabdoma!", credits0, credits)
            notify_problem(MSG_TASK_FAILING, task="mados žurnalas (deimantai)", n=1)
            state["fm_daily_emeralds"] = 0
            save_state()
            return 12 * 3600
        random_delay()
    # 3) zonos laikas: pratęsti, kad neprarastume pusiau rastų figūrų
    until = int(zi.get("zone_active_until_time") or 0)
    left = until - time.time() if until > 10 ** 9 else 0
    extra = zi.get("additional_time_info") or {}
    ext_price = (extra.get("price") or {})
    if (figures and 0 < left < FM_EXTEND_BEFORE_MIN * 60 and extra.get("can_buy_time")
            and ext_price.get("emeralds") and not ext_price.get("credits")
            and fm_spent_today() + ext_price["emeralds"] <= fm_daily_limit()
            and reserve_allows(ext_price["emeralds"], "Mados žurnalas", page)):
        btn = page.query_selector("button:has-text('PRATĘSTI LAIKĄ'), button:has-text('Pratęsti laiką')")
        if btn:
            start = len(spy.items)
            press(btn)
            if spy.wait("ExtendTimeInZone", start):
                fm_add_spent(ext_price["emeralds"])
                count("fm_extended", note=f"{ext_price['emeralds']} smaragd.")
                left += int(extra.get("duration") or 4 * 3600)
    n, empty, stars, done = fm_parse(zi)
    osi = zi.get("open_square_info") or {}
    tries = int(osi.get("emerald_tries_amount") or 0)
    mx = int(osi.get("max_emerald_tries_amount") or 3)
    nxt = int(osi.get("timeleft_until_next_try") or 0)
    nxt = nxt - time.time() if nxt > 10 ** 9 else nxt
    log.info("Mados žurnalas „%s“: figūrų liko %d, žvaigždžių rasta %d, atidaryta %d/%d | ėjimų %d/%d | šiandien %d/%d smaragd.",
             zone_name, len(figures), len(stars) + len(done), len(empty) + len(stars) + len(done), n * n,
             tries, mx, fm_spent_today(), fm_daily_limit())
    if not figures:
        return 5 * 60  # zona baigta – netrukus kita
    wait = (max(0, nxt) + max(0, mx - tries - 1) * FM_TRY_SEC + 30) if nxt else FM_TRY_SEC
    wait = max(120, min(wait, 60 * 60))
    if left > 0:
        wait = min(wait, max(120, left - FM_EXTEND_BEFORE_MIN * 60 + 60))
    return wait


def fm_after_open(d, figures):
    """Po atidarymo: užbaigtos figūros (gauti drabužiai) pašalinamos iš paieškos."""
    got = (d.get("rewards") or {}).get("regular") or []
    for rw in got:
        for f in rw.get("figures") or []:
            if f in figures:
                figures = list(figures)
                figures.remove(f)
        count("fm_figures", note=rw.get("name") or "drabužis")
    if (d.get("rewards") or {}).get("final"):
        count("fm_zone_done", note=(d.get("zone_info") or {}).get("name") or "")
    return figures


# ----------------------------------------------------------------------------
# Kauliukai (renginys „dice“): 6 zonos po 6–8 daiktų; daiktas laimimas surinkus jo kauliukų kombinaciją(-as)
# (3–4 kauliukai, pvz. 2-4-6-6). Žaidime ridenami 5 kauliukai, ne daugiau 3 kartų; tarp ridenimų pasirinkti
# kauliukai užšaldomi. Viename žaidime atsiimama viena kombinacija – tada žaidimas baigiasi.
# KAINOS: naujas žaidimas nemokamas kas 40 min. (kitaip 3 deimantai), kiekvienas ridenimas – 2 smaragdai,
# o po 3-io ridenimo kitas ridenimas kainuoja DEIMANTUS. Todėl: žaidimas pradedamas tik kai jis nemokamas,
# ridenama tik kai mygtuke smaragdų kaina (ne deimantų), deimantams sumažėjus užduotis sustabdoma.
# Daiktas ir užšaldomi kauliukai renkami pagal tikslią tikimybę (dinaminis programavimas per visas baigtis).
# ----------------------------------------------------------------------------
DICE_DAILY_EMERALDS = 300        # kauliukai: ne daugiau tiek smaragdų per parą („kauliukai <N>“; 0 – nežaisti)
DICE_ROLL_MAX_PRICE = 2          # kauliukai: ridenimas – ne brangiau nei tiek smaragdų
DICE_FREE_GAME_SEC = 40 * 60     # nemokamas žaidimas kas tiek (tikslus laikas – iš žaidimo)
DICE_N = 5                       # kiek kauliukų ridenama
DICE_SEL_START = ".dice-machine-controls .new-game-btn-and-timer > button"
DICE_SEL_ROLL = ".dice-machine-controls > button"
DICE_SEL_DIE = ".throwable-dices-wrapper .throwable-dice"
DICE_SEL_COMBO = ".dice-combinations-wrapper .dice-combination"
DICE_SEL_ZONE = ".zones-wrapper .dice-zone-selector-outer .dice-zone"
DICE_SEL_REWARD = ".zone-rewards-wrapper .rewards-wrapper .reward"


def _dice_outcomes(n):
    out = []
    for combo in itertools.combinations_with_replacement(range(1, 7), n):
        ways = math.factorial(n)
        for v in Counter(combo).values():
            ways //= math.factorial(v)
        out.append((combo, ways / 6 ** n))
    return out


DICE_OUTCOMES = {n: _dice_outcomes(n) for n in range(DICE_N + 1)}


def dice_contains(dice, combo):
    have = Counter(dice)
    return all(have[v] >= k for v, k in Counter(combo).items())


def dice_keep_candidates(dice, combos):
    """Prasmingi užšaldymo variantai: kauliukai, tinkantys vienai kombinacijai arba kelių sąjungai (jei telpa)."""
    have = Counter(dice)
    cands = {()}
    for mask in range(1, 1 << len(combos)):
        need = Counter()
        for i, cmb in enumerate(combos):
            if mask >> i & 1:
                need |= Counter(cmb)
        keep = tuple(sorted((have & need).elements()))
        if len(keep) <= DICE_N:
            cands.add(keep)
    return cands


def dice_solver(combos):
    """Grąžina (value, best_keep): value(kept, rolls) – tikimybė surinkti bent vieną kombinaciją."""
    combos = tuple(tuple(sorted(c)) for c in combos)

    @functools.lru_cache(maxsize=None)
    def value(kept, rolls):
        if rolls <= 0:
            return 0.0
        total = 0.0
        for out, p in DICE_OUTCOMES[DICE_N - len(kept)]:
            dice = tuple(sorted(kept + out))
            if any(dice_contains(dice, c) for c in combos):
                total += p
            elif rolls > 1:
                total += p * max(value(k, rolls - 1) for k in dice_keep_candidates(dice, combos))
        return total

    def best_keep(dice, rolls):
        return max(((k, value(k, rolls)) for k in dice_keep_candidates(dice, combos)),
                   key=lambda t: (t[1], -len(t[0])))

    return value, best_keep


def dice_open_combos(reward):
    return [[d["value"] for d in c["dice"]] for c in reward.get("combinations") or [] if not c.get("claimed")]


def dice_spent_today():
    st = state.get("dice_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def dice_add_spent(n):
    state["dice_spent"] = {"day": game_day(), "em": dice_spent_today() + int(n)}
    save_state()
    count("dice_emeralds", n, quiet=True)


def dice_daily_limit():
    v = state.get("dice_daily_emeralds", DICE_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else DICE_DAILY_EMERALDS


def dice_button_price(page, selector):
    """Mygtuko kainos ženkliukas: ('credits'|'emeralds'|'dollars'|None, suma). Mygtuko nėra – ('missing', 0)."""
    return page.evaluate("""sel => { const b = document.querySelector(sel); if (!b) return ['missing', 0];
        const t = b.querySelector('[class*="price-tag-"]'); if (!t) return [null, 0];
        const kind = (t.className.match(/price-tag-(\\w+)/) || [])[1] || '?';
        return [kind, parseInt(t.textContent.replace(/\\D/g, '')) || 0]; }""", selector)


def dice_close_info_popup(page):
    """Uždaro informacinį langelį (pvz. daikto peržiūra) – tik jei jame vienintelis mygtukas „Ok“ ir nėra kainos."""
    return page.evaluate("""() => { const p = document.querySelector('#popup.react-popup');
        if (!p || !p.getClientRects().length || p.querySelector('[class*="price-tag"]')) return '';
        const btns = [...p.querySelectorAll('button')].filter(b => b.getClientRects().length && b.textContent.trim());
        if (btns.length !== 1 || !/^ok$/i.test(btns[0].textContent.trim())) return '';
        const txt = (p.querySelector('#popupMessage') || p).textContent.trim(); btns[0].click(); return txt || 'ok'; }""")


def dice_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    if not body:
        return None
    try:
        return next(iter(body["data"]["dice"].values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def dice_task(page, path, left_sec=None):
    """Kauliukai: nemokamas žaidimas kas 40 min., iki 3 ridenimų už smaragdus, kombinacija atsiimama."""
    if dice_daily_limit() == 0:
        return 6 * 3600
    spy = FmSpy(page, ops=("Dice",))
    try:
        return _dice(page, path, spy)
    finally:
        spy.close()


def _dice(page, path, spy):
    start = len(spy.items)
    open_page(page, path, quiet=True)
    info = dice_body(spy, "DiceEventData", start, timeout=15)
    if not info:
        log.info("Kauliukai: puslapio duomenų negauta – bandysiu po 30 min.")
        want_html()
        return 30 * 60
    trc = info.get("total_rewards_count") or {}
    if trc.get("total") and (trc.get("owned") or 0) >= trc["total"]:
        log.info("Kauliukai: visi daiktai surinkti.")
        return 12 * 3600
    credits0 = fm_credits(page)
    sg = info.get("start_game_info") or {}
    rd = info.get("roll_dice_info") or {}
    zi = info.get("zone_info") or {}
    active_id = (zi.get("active_item_info") or {}).get("id")
    in_game = bool(info.get("is_event_started")) and int(rd.get("free_tries") or 0) > 0 and active_id
    if in_game:
        reward = next((r for r in (zi.get("rewards") or {}).get("regular") or [] if r["id"] == active_id), None)
        if not reward or not dice_open_combos(reward):
            in_game = False
    if not in_game:
        free_in = int(sg.get("free_game_timeleft") or 0)
        if free_in > 0:
            log.info("Kauliukai: nemokamas žaidimas po %s.", fmt_duration(free_in))
            return free_in + COOLDOWN_BUFFER_SEC
        if not reserve_allows(3 * DICE_ROLL_MAX_PRICE, "Kauliukai", page):
            return 3 * 3600
        if dice_spent_today() + 3 * DICE_ROLL_MAX_PRICE > dice_daily_limit():
            log.info("Kauliukai: šiandien išleista %d/%d smaragd. – naujas žaidimas nepradedamas.",
                     dice_spent_today(), dice_daily_limit())
            return 3 * 3600
        zones = [z for z in info.get("zones_info") or [] if not z.get("is_locked") and not z.get("is_completed")]
        if not zones:
            log.info("Kauliukai: atrakintų nebaigtų zonų nėra.")
            return 6 * 3600
        zone = zones[0]
        items = [r for r in (zone.get("rewards") or {}).get("regular") or [] if dice_open_combos(r)]
        if not items:
            log.info("Kauliukai: zonoje „%s“ nebėra ko laimėti.", zone.get("name"))
            return 6 * 3600
        chances = {r["id"]: dice_solver(dice_open_combos(r))[0]((), 3) for r in items}
        reward = max(items, key=lambda r: (chances[r["id"]], len(dice_open_combos(r))))
        new_id = _dice_start(page, spy, info, zone, reward, credits0)
        if new_id is None:
            return 30 * 60
        if new_id is False:
            return 12 * 3600
        active_id, zi = new_id, None
        count("dice_games", note=f"„{zone.get('name')}“: {reward.get('name')} "
                                 f"({' / '.join('-'.join(map(str, c)) for c in dice_open_combos(reward))}, "
                                 f"tikimybė {chances[reward['id']]:.0%})")
    return _dice_play(page, spy, reward, credits0)


def _dice_start(page, spy, info, zone, reward, credits0):
    """Nemokamai pradeda žaidimą dėl pasirinkto daikto. Grąžina aktyvaus daikto id, None (nepavyko) arba False (stabdyti)."""
    if not page.query_selector(DICE_SEL_REWARD):
        back = page.query_selector(".event-header-back-button")
        if back:
            press(back)
            nap(2)
            # baigtas (nebeturintis ridenimų) žaidimas klausia „Ar tikrai nori išeiti iš šio žaidimo?“ – Ok
            left = page.evaluate("""() => { const p = document.querySelector('#popup.react-popup');
                if (!p || !p.getClientRects().length || p.querySelector('[class*="price-tag"]')) return '';
                const msg = ((p.querySelector('#popupMessage') || {}).textContent || '').trim();
                if (!/i.eiti i. .io .aidimo/i.test(msg)) return '';
                const ok = [...p.querySelectorAll('#confirm-buttons-container button')]
                    .find(b => /^ok$/i.test(b.textContent.trim()));
                if (!ok) return ''; ok.click(); return msg; }""")
            if left:
                nap(2)
    if not wait_for(page, DICE_SEL_REWARD, timeout=10):
        log.info("Kauliukai: daiktų sąrašo nerasta.")
        want_html()
        return None
    zone_ids = [z["id"] for z in info.get("zones_info") or []]
    zones_el = page.query_selector_all(DICE_SEL_ZONE)
    zidx = zone_ids.index(zone["id"]) if zone["id"] in zone_ids else -1
    if 0 <= zidx < len(zones_el) and "current" not in (zones_el[zidx].get_attribute("class") or ""):
        press(zones_el[zidx])
        nap(2)
    ids = [r["id"] for r in (zone.get("rewards") or {}).get("regular") or []]
    els = page.query_selector_all(DICE_SEL_REWARD)
    if reward["id"] not in ids or len(els) != len(ids):
        log.info("Kauliukai: daiktų sąrašas nesutampa su žaidimo duomenimis (%d/%d).", len(els), len(ids))
        want_html()
        return None
    press(els[ids.index(reward["id"])])
    nap(1.5)
    dice_close_info_popup(page)
    nap(0.5)
    enter = next((b for b in visible_elements(page, ".dice-zone-wrapper button, .zone-rewards-wrapper button")
                  if (b.text_content() or "").strip().upper() == "ĮEITI"), None)
    if not enter:
        log.info("Kauliukai: mygtuko „Įeiti“ nerasta.")
        want_html()
        return None
    press(enter)
    if not wait_for(page, DICE_SEL_START, timeout=10):
        log.info("Kauliukai: žaidimo ekranas neatsidarė.")
        want_html()
        return None
    nap(1)
    kind, amount = dice_button_price(page, DICE_SEL_START)
    if kind is not None:
        log.info("Kauliukai: „Pradėti žaidimą“ kainuoja (%s %s) – nespaudžiama, laukiama nemokamo.", amount, kind)
        return None
    start = len(spy.items)
    press(page.query_selector(DICE_SEL_START))
    d = dice_body(spy, "EventDiceStartGame", start)
    if not d:
        txt = dice_close_info_popup(page)
        log.info("Kauliukai: žaidimas neprasidėjo%s.", f" ({txt})" if txt else "")
        return None
    credits = (d.get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        return dice_diamond_alarm(credits0, credits)
    if d.get("status") != 1:
        log.info("Kauliukai: žaidimas neprasidėjo (%s).", d.get("message"))
        dice_close_info_popup(page)
        return None
    got = ((d.get("zone_info") or {}).get("active_item_info") or {}).get("id")
    if got != reward["id"]:
        log.warning("Kauliukai: žaidžiama dėl kito daikto (%s), nei pasirinkta (%s).", got, reward["id"])
    return got or reward["id"]


def dice_diamond_alarm(before, after):
    log.warning("Kauliukai: DEIMANTŲ SUMAŽĖJO (%s → %s) – užduotis sustabdoma!", before, after)
    notify_problem(MSG_TASK_FAILING, task="kauliukai (deimantai)", n=1)
    state["dice_daily_emeralds"] = 0
    save_state()
    return False


def dice_read_dom(page):
    """Kauliukų vertės ir užšaldymas iš puslapio (atsarginis variantas, kai serverio atsakymo nėra)."""
    return page.evaluate("""sel => [...document.querySelectorAll(sel)].map(d => {
        const s = d.querySelector('[class*="throwable-dice-"]');
        return {value: s ? +(s.className.match(/throwable-dice-(\\d)/) || [])[1] || 0 : 0,
                freezed: /freez|frozen/.test(d.className)}; })""", DICE_SEL_DIE)


def _dice_play(page, spy, reward, credits0):
    combos = dice_open_combos(reward)
    if not combos:
        return 5 * 60
    _, best_keep = dice_solver(combos)
    name = reward.get("name") or "daiktas"
    wait_for(page, DICE_SEL_ROLL, timeout=10)
    dice, rolls_done = None, 0
    while True:
        kind, price = dice_button_price(page, DICE_SEL_ROLL)
        if kind != "emeralds" or not 0 < price <= DICE_ROLL_MAX_PRICE:
            if kind == "credits":
                log.info("Kauliukai: ridenimai už smaragdus baigėsi (toliau – deimantai, nespaudžiama).")
            elif kind != "emeralds":
                log.info("Kauliukai: ridenimo kaina neatpažinta (%s %s) – nespaudžiama.", price, kind)
            break
        if dice_spent_today() + price > dice_daily_limit():
            log.info("Kauliukai: šiandien išleista %d/%d smaragd. – daugiau neridenama.", dice_spent_today(), dice_daily_limit())
            break
        if not reserve_allows(price, "Kauliukai", page):
            break
        start = len(spy.items)
        press(page.query_selector(DICE_SEL_ROLL))
        d = dice_body(spy, "EventDiceRoll", start)
        if not d:
            log.warning("Kauliukai: atsakymo į ridenimą negauta – stabdoma.")
            break
        credits = (d.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            dice_diamond_alarm(credits0, credits)
            return 12 * 3600
        if d.get("status") != 1:
            log.info("Kauliukai: ridenimas nepriimtas (%s).", d.get("message"))
            dice_close_info_popup(page)
            break
        dice_add_spent(price)
        rolls_done += 1
        info = d.get("dice_info") or []
        dice = [int(x.get("value") or 0) for x in info]
        frozen = [bool(x.get("freezed")) for x in info]
        rd = d.get("roll_dice_info") or {}
        tries = int(rd.get("free_tries") or 0)
        cur = d.get("current_combinations") or []
        claimable = [c for c in cur if c.get("claimable") and not c.get("claimed")]
        log.info("Kauliukai: %s ridenimas → %s%s", ["1-as", "2-as", "3-ias"][min(rolls_done, 3) - 1],
                 " ".join(map(str, dice)), " – KOMBINACIJA!" if claimable else "")
        nap(2.5)  # kauliukų animacija
        if claimable:
            return _dice_claim(page, spy, claimable[0], cur, name, credits0)
        if tries <= 0 or (rd.get("price") or {}).get("credits"):
            break
        keep, p = best_keep(tuple(dice), tries)
        want = Counter(keep)
        target = [False] * len(dice)
        for i in sorted(range(len(dice)), key=lambda i: not frozen[i]):  # pirmiausia jau užšaldyti
            if want[dice[i]] > 0:
                want[dice[i]] -= 1
                target[i] = True
        els = page.query_selector_all(DICE_SEL_DIE)
        if len(els) != len(dice):
            log.info("Kauliukų puslapyje %d, o žaidimo duomenyse %d – užšaldymas praleidžiamas.", len(els), len(dice))
        else:
            for i in range(len(dice)):
                if frozen[i] != target[i]:
                    start = len(spy.items)
                    press(els[i])
                    f = dice_body(spy, "EventDiceFreeze", start, timeout=8)
                    if not f or f.get("status") != 1:
                        log.info("Kauliukai: užšaldyti %d-o kauliuko nepavyko (%s).", i + 1, (f or {}).get("message"))
                        dice_close_info_popup(page)
                        break
                    frozen[i] = target[i]
                    nap(0.4)
        log.info("Kauliukai: užšaldyta %s – tikimybė laimėti %.0f%% (liko ridenimų: %d).",
                 " ".join(map(str, keep)) or "nieko", p * 100, tries)
        random_delay()
    log.info("Kauliukai: šį kartą kombinacijos nesurinkta (%s, ridenimų %d) | šiandien %d/%d smaragd.",
             name, rolls_done, dice_spent_today(), dice_daily_limit())
    count("dice_lost", quiet=True)
    return dice_next_wait(page)


def _dice_claim(page, spy, combo, cur, name, credits0):
    idx = [c.get("index") for c in cur].index(combo.get("index"))
    rows = page.query_selector_all(DICE_SEL_COMBO)
    btn = rows[idx].query_selector("button") if idx < len(rows) else None
    if not btn:
        log.info("Kauliukai: mygtuko „Atsiimti“ nerasta.")
        want_html()
        return 10 * 60
    start = len(spy.items)
    press(btn)
    d = dice_body(spy, "EventDiceClaimCombination", start)
    if not d or d.get("status") != 1:
        log.info("Kauliukai: kombinacijos atsiimti nepavyko (%s).", (d or {}).get("message"))
        dice_close_info_popup(page)
        return 10 * 60
    credits = (d.get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        dice_diamond_alarm(credits0, credits)
        return 12 * 3600
    combo_txt = "-".join(str(x.get("value")) for x in combo.get("dice") or [])
    count("dice_combos", note=f"{name}: {combo_txt}")
    if d.get("is_zone_completed"):
        count("dice_zones", note=(d.get("zone_info") or {}).get("name") or "")
    nap(2)
    for _ in range(3):  # „gavai daiktą“ ir pan. langeliai
        if not dice_close_info_popup(page):
            break
        nap(1)
    log.info("Kauliukai: atsiimta kombinacija %s (%s) | šiandien %d/%d smaragd.", combo_txt, name,
             dice_spent_today(), dice_daily_limit())
    sg = d.get("start_game_info") or {}
    if sg.get("free_game_timeleft"):
        return int(sg["free_game_timeleft"]) + COOLDOWN_BUFFER_SEC
    return dice_next_wait(page)


def dice_next_wait(page):
    try:
        left = page.evaluate("""() => { const b = document.querySelector('.new-game-btn-and-timer .timer b');
            if (!b) return null; const p = b.textContent.trim().split(':').map(Number);
            return p.some(isNaN) ? null : p.reduce((a, x) => a * 60 + x, 0); }""")
    except PlaywrightError:
        left = None
    return (int(left) if left else DICE_FREE_GAME_SEC) + COOLDOWN_BUFFER_SEC


# ----------------------------------------------------------------------------
# Langeliai (renginys „blocks“, pvz. „SPA oazė“): lygiai su 10×10 spalvotų langelių lenta. Paspaudus ≥2 gretimų
# tos pačios spalvos langelių grupę (pirmas paspaudimas pažymi, antras – patvirtina) jie surenkami, viršutiniai
# nukrenta, iš viršaus atsiranda nauji (atsitiktiniai). Kiekvienam lygio daiktui reikia surinkti tam tikrų spalvų
# kiekius. Ėjimų – apie 17 per žaidimą; žaidimas kainuoja 1 gyvybę (daugiausiai 3, +1 kas 2 val.).
# KAINOS: papildomi ėjimai, plaktukai ir spalvų bombos – tik DEIMANTAI (niekada neperkama); gyvybės ir bombos –
# smaragdai (robotas jų neperka – žaidžia tik nemokamomis gyvybėmis). Turimi priedai
# (plaktukas, bomba, spalvų bomba) panaudojami patys, kai jie naudingi.
# Ėjimas renkamas žiūrint 2 ėjimus į priekį: kiek surinks dar reikalingų spalvų langelių (naujų langelių spalvos
# nežinomos, todėl jie skaičiuojami kaip tušti).
# ----------------------------------------------------------------------------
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
    log.info("Langeliai: lenta puslapyje skiriasi nuo duomenų (%d langel.) – naudojama puslapio.", diff)
    return dict(zi, map=dom)


def close_deal_popup(page):
    """Uždaro renginio pasiūlymo langą („Paspartink savo progresą akimirksniu!“) – jis uždengia žaidimo lentą ir
    paspaudimai į ją nebepasiekia. TIK uždaroma kryželiu – nieko neperkama."""
    try:
        closed = page.evaluate("""() => { const ids = [];
            document.querySelectorAll('.event-deal-popup').forEach(p => {
                if (!p.getClientRects().length || getComputedStyle(p).display === 'none') return;
                const x = p.querySelector('.btn-popup-close'); if (x) { x.click(); ids.push(p.dataset.dealId || '?'); } });
            return ids; }""")
    except PlaywrightError:
        return False
    if closed:
        new = [i for i in closed if i not in _deals_closed]
        if new:
            _deals_closed.update(new)
            log.info("Uždarytas renginio pasiūlymo langas (nieko nepirkta; toliau uždaroma tyliai).")
        page.wait_for_timeout(800)
    return bool(closed)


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
    st = state.get("blocks_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def blocks_daily_limit():
    v = state.get("blocks_daily_emeralds", BLOCKS_DAILY_EMERALDS)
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
    clicks = int(state.get("blocks_clicks") or 20)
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
        log.info("Langeliai: šiandien gyvybėms išleista %d/%d smaragd. – neperkama.", blocks_spent_today(), blocks_daily_limit())
        return False
    if not reserve_allows(em, "Langeliai", page):
        return False
    btn = page.query_selector(".buy-lives-button")
    if not btn:
        return False
    press(btn)
    if not wait_for(page, ".blocks-event-buy-lives-popup li.single-option", timeout=8):
        log.info("Langeliai: gyvybių pirkimo langas neatsidarė.")
        return False
    nap(1)
    opt = page.evaluate_handle("""(a) => [...document.querySelectorAll('.blocks-event-buy-lives-popup li.single-option')].find(li =>
        parseInt((li.querySelector('.value-amount') || {}).textContent) === a.amount
        && !li.querySelector('[class*="credits"], [class*="diamond"], [class*="dollars"]')
        && parseInt(((li.querySelector('.option-button [class*="emeralds"]') || {}).textContent || '').replace(/\\D/g, '')) === a.em)
        || null""", {"amount": pack["amount"], "em": em}).as_element()
    buy = opt.query_selector(".option-button button") if opt else None
    if not buy:
        log.warning("Langeliai: gyvybių paketas lange atrodo kitaip nei duomenyse – nespaudžiama.")
        blocks_close_buy_popup(page)
        return False
    emeralds0 = header_emeralds(page)
    buy.click()
    nap(2.5)
    # jei klausia patvirtinimo – Ok tik jei lange nėra deimantų
    page.evaluate("""() => { const p = document.querySelector('#popup.react-popup'); if (!p || !p.getClientRects().length) return;
        if (p.querySelector('[class*="credits"], [class*="diamond"]')) return;
        const ok = [...p.querySelectorAll('#confirm-buttons-container:not(.hidden) button')].find(b => /^ok$/i.test(b.textContent.trim()));
        if (ok) ok.click(); }""")
    nap(2)
    blocks_close_buy_popup(page)
    dice_close_info_popup(page)
    credits = fm_credits(page)
    if credits0 is not None and credits is not None and credits < credits0:
        log.warning("Langeliai: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        notify_problem(MSG_TASK_FAILING, task="langeliai (deimantai)", n=1)
        state["blocks_daily_emeralds"] = 0
        save_state()
        return False
    page.reload(wait_until="domcontentloaded")
    nap(3)
    spent = max(0, emeralds0 - header_emeralds(page))
    if not spent:
        log.info("Langeliai: gyvybių nupirkti nepavyko (smaragdų nesumažėjo).")
        want_html()
        return False
    spent = min(spent, em)  # tarp jų galėjo pasikeisti ir kas kita
    state["blocks_spent"] = {"day": game_day(), "em": blocks_spent_today() + spent}
    save_state()
    count("blocks_emeralds", spent, quiet=True)
    count("blocks_lives_bought", pack["amount"], note=f"{spent} smaragd.")
    return True


def _blocks_no_lives(page, spy, path, info, credits0, why):
    """Gyvybių nėra: įvertina, ar verta pirkti; jei nupirkta – grąžina naujus renginio duomenis, kitaip – laukimo sekundes."""
    lives = info.get("enter_zone_info") or {}
    wait = int(lives.get("timeleft_until_next_free_life") or 3600) + COOLDOWN_BUFFER_SEC
    pack, text = blocks_buy_plan(info)
    log.info("Langeliai: %s; %s.", why, text)
    if not pack or not _blocks_buy_lives(page, spy, pack, credits0):
        log.info("Langeliai: kita nemokama gyvybė po %s", fmt_duration(wait - COOLDOWN_BUFFER_SEC))
        return wait
    start = len(spy.items)
    open_page(page, path, quiet=True)
    new = _blocks_info(spy, start, "BlocksEventData")
    if not new or int((new.get("enter_zone_info") or {}).get("lives_amount") or 0) <= 0:
        return 10 * 60
    return new


def blocks_task(page, path, left_sec=None):
    spy = FmSpy(page, ops=("Blocks", "EnterZone", "ClickBlock", "Live"))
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
    open_page(page, path, quiet=True)
    info = _blocks_info(spy, start, "BlocksEventData")
    if not info:
        log.info("Langeliai: puslapio duomenų negauta – bandysiu po 30 min.")
        want_html()
        return 30 * 60
    if info.get("is_event_completed"):
        log.info("Langeliai: renginys užbaigtas.")
        return 12 * 3600
    credits0 = fm_credits(page)
    lives = info.get("enter_zone_info") or {}
    zi = info.get("zone_info") if info.get("active_zone_id") else None
    if zi and zi.get("map") and int(zi.get("available_clicks") or 0) <= 0:
        # ankstesnis žaidimas be ėjimų: pirma bandoma užbaigti turimais priedais, paskui išeinama ir pradedamas naujas
        if wait_for(page, BLOCKS_SQ_SEL, timeout=15):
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
            wait_for(page, BLOCKS_SQ_SEL, timeout=15)
        if not _blocks_leave(page):
            log.info("Langeliai: iš baigto žaidimo išeiti nepavyko.")
            want_html()
            return 30 * 60
        zi = None
    if not zi or not zi.get("map"):
        if (lives.get("lives_amount") or 0) <= 0:
            res = _blocks_no_lives(page, spy, path, info, credits0, "gyvybių nėra")
            if not isinstance(res, dict):
                return res
            info, lives = res, res.get("enter_zone_info") or {}
        if not wait_for(page, ".blocks-zones-map-item.active", timeout=10):
            log.info("Langeliai: aktyvaus lygio nerasta (gal visi baigti).")
            want_html()
            return 6 * 3600
        start = len(spy.items)
        page.evaluate("""() => { const e = document.querySelector('.blocks-zones-map-item.active');
            (e.querySelector('.zone-image') || e).click(); }""")
        d = _blocks_info(spy, start, "EnterZone")
        if not d or not (d.get("zone_info") or {}).get("map"):
            log.info("Langeliai: į lygį įeiti nepavyko (%s).", (d or {}).get("message"))
            want_html()
            return 30 * 60
        credits = (d.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            log.warning("Langeliai: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
            notify_problem(MSG_TASK_FAILING, task="langeliai (deimantai)", n=1)
            return 12 * 3600
        zi = d["zone_info"]
        if zi.get("available_clicks"):
            state["blocks_clicks"] = int(zi["available_clicks"])
        count("blocks_games", note=f"gyvybių liko {(d.get('enter_zone_info') or {}).get('lives_amount', '?')}")
    if not wait_for(page, BLOCKS_SQ_SEL, timeout=15):
        log.info("Langeliai: lenta neatsidarė.")
        want_html()
        return 30 * 60
    nap(2)
    close_deal_popup(page)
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
            log.info("Langeliai: lentoje nebėra ką paspausti.")
            break
        r, c, col, size = mv
        d = _blocks_click(page, spy, zi, r, c)
        if d is False:
            return 12 * 3600
        if d == BLOCKS_NO_RESPONSE and retries < 2:
            retries += 1  # lenta galėjo persipiešti – perskaitoma iš naujo ir bandoma kitas ėjimas
            nap(2)
            continue
        if d == BLOCKS_NO_RESPONSE:
            log.warning("Langeliai: atsakymo negauta %d k. iš eilės – stabdoma.", retries + 1)
            want_html()  # puslapis išsaugomas į „klaidos“ – kad būtų matyti, kas trukdo
            break
        if not d:
            break
        retries = 0
        steps += 1
        got = blocks_gain(col, size, need)
        count("blocks_taps", quiet=True)
        if got:
            count("blocks_collected", got, quiet=True)
        zi = _blocks_after(d, zi)
    if zi and blocks_need(zi) and int(zi.get("available_clicks") or 0) <= 0:
        nap(1.5)
        blocks_close_buy_popup(page)  # „Gauti daugiau ėjimų“ (už deimantus) – tik uždaroma
        zi = _blocks_use_boosters(page, spy, zi, credits0)
        if zi is False:
            return 12 * 3600
    need = blocks_need(zi) if zi else {}
    log.info("Langeliai: ėjimų %d, dar reikia: %s.", steps,
             ", ".join(f"{k} {v}" for k, v in need.items()) or "nieko (lygis baigtas)")
    for _ in range(3):
        if not (blocks_close_buy_popup(page) or dice_close_info_popup(page)):
            break
        nap(1)
    return 5 * 60  # po 5 min. – kitas žaidimas, jei liko gyvybių (kitaip palaukiama nemokamos)


def _blocks_click(page, spy, zi, r, c, booster=None):
    """Vienas ėjimas (arba priedas). Grąžina ClickBlock atsakymą, None (nepavyko), BLOCKS_NO_RESPONSE (žaidimas
    neišsiuntė užklausos – dažniausiai paspaustas langelis neturi kaimyno ta pačia spalva) arba False (sumažėjo deimantų)."""
    grid = zi.get("map") or []
    n = len(grid[0]) if grid else 0
    squares = page.query_selector_all(BLOCKS_SQ_SEL)
    if not n or len(squares) != len(grid) * n:
        log.info("Langeliai: lentos langelių %d, o duomenyse %d – stabdoma.", len(squares), len(grid) * n)
        return None
    close_deal_popup(page)  # pasiūlymo langas gali iššokti bet kada ir uždengti lentą
    credits0 = fm_credits(page)
    start = len(spy.items)
    idx = r * n + c
    d = None
    for attempt in range(2):  # lenta po kritimo animacijos gali persipiešti – tada bandoma dar kartą
        if booster:
            btn = page.query_selector(f".blocks-booster.{booster}")
            if not btn:
                return None
            mouse_click(btn)
            page.wait_for_timeout(800)
        mouse_click(page.query_selector_all(BLOCKS_SQ_SEL)[idx])  # pirmas paspaudimas pažymi (priedui – gali iškart suveikti)
        d = _blocks_info(spy, start, "ClickBlock", timeout=2.5)
        if d:
            break
        marked = page.evaluate("(a) => { const s = document.querySelectorAll(a.sel)[a.i];"
                               " return !!s && s.className.replace('square', '').trim().split(/\\s+/).length > 1; }",
                               {"sel": BLOCKS_SQ_SEL, "i": idx})
        if marked or booster:
            mouse_click(page.query_selector_all(BLOCKS_SQ_SEL)[idx])  # antras – patvirtina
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
        log.warning("Langeliai: atsakymo negauta (langelis %d,%d „%s“, duomenyse „%s“%s%s).", r, c, cls.strip(),
                    grid[r][c], f", priedas {booster}" if booster else "", f", ant viršaus: {top}" if top else "")
        return BLOCKS_NO_RESPONSE
    credits = (d.get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        log.warning("Langeliai: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        notify_problem(MSG_TASK_FAILING, task="langeliai (deimantai)", n=1)
        return False
    if d.get("status") != 1 or not d.get("zone_info"):
        log.info("Langeliai: ėjimas nepriimtas (%s).", d.get("message"))
        blocks_close_buy_popup(page) or dice_close_info_popup(page)
        return None
    return d


def _blocks_after(d, zi):
    for rw in (d.get("rewards") or {}).get("regular") or []:
        count("blocks_items", note=rw.get("name") or "daiktas")
    if (d.get("rewards") or {}).get("final"):
        count("blocks_levels", note="lygis baigtas")
    nap(2.2)  # langelių kritimo animacija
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
        log.info("Langeliai: priedų neužtektų baigti daiktą (trūksta %d) – jie pasaugomi.", sum(focus.values()))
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
            nap(0.5)
            d = _blocks_click(page, spy, zi, r, c, booster=kind)
            if d is False:
                return False
            if not d or d == BLOCKS_NO_RESPONSE:
                return zi
            owned[kind] -= 1
            count("blocks_boosters", note={"color_bomb": "spalvų bomba", "bomb": "bomba", "hammer": "plaktukas"}[kind]
                                           + f" (+{gain})")
            zi = _blocks_after(d, dict(zi, lady_boosters=owned))
    return zi


def _blocks_leave(page):
    """Išeina iš baigto žaidimo į lygių žemėlapį (patvirtinant „Ar tikrai nori išeiti...“)."""
    back = page.query_selector(".event-header-back-button")
    if not back:
        return False
    blocks_close_buy_popup(page)
    press(back)
    nap(2)
    page.evaluate("""() => { const p = document.querySelector('#popup.react-popup');
        if (!p || !p.getClientRects().length || p.querySelector('[class*="price"]')) return;
        const msg = ((p.querySelector('#popupMessage') || {}).textContent || '');
        if (!/i.eiti/i.test(msg)) return;
        const ok = [...p.querySelectorAll('#confirm-buttons-container button')].find(b => /^ok$/i.test(b.textContent.trim()));
        if (ok) ok.click(); }""")
    return bool(wait_for(page, ".blocks-zones-map-item.active", timeout=10))


# ----------------------------------------------------------------------------
# Lošimų automatas (renginys „slot“, pvz. „Ledo šokis“): sukimas kainuoja 3 smaragdus ir vieną gyvybę
# (iki 5, atsistato kas ~25 min.). Sukimas duoda monetų; už monetas atidaromos dovanų dėžės (10/20/30 monetų)
# su renginio daiktais. Sukama tik kol yra gyvybių ir kaina – vien smaragdai; deimantais robotas niekada nemoka.
# Dėžės imamos pigiausios (daugiausia daiktų už monetas). Juokdariai (už smaragdus/deimantus) neperkami.
# ----------------------------------------------------------------------------
SLOT_DAILY_EMERALDS = 180        # lošimų automatas: smaragdų per parą sukimams („automatas <N>“; 0 – nesukti)
SLOT_TRY_SEC = 25 * 60


def slot_spent_today():
    st = state.get("slot_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def slot_add_spent(n):
    state["slot_spent"] = {"day": game_day(), "em": slot_spent_today() + int(n)}
    save_state()
    count("slot_emeralds", n, quiet=True)


def slot_daily_limit():
    v = state.get("slot_daily_emeralds", SLOT_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else SLOT_DAILY_EMERALDS


def slot_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    try:
        return next(iter(body["data"]["slot"].values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def slot_task(page, path, left_sec=None):
    spy = FmSpy(page, ops=("Slot",))
    try:
        return _slot(page, path, spy)
    finally:
        spy.close()


def _slot_diamonds_dropped(credits0, d):
    credits = ((d or {}).get("lady_stats") or {}).get("credits")
    if credits0 is not None and credits is not None and credits < credits0:
        log.warning("Lošimų automatas: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        notify_problem(MSG_TASK_FAILING, task="lošimų automatas (deimantai)", n=1)
        return True
    return False


def _slot(page, path, spy):
    start = len(spy.items)
    open_page(page, path, quiet=True)
    info = slot_body(spy, "SlotEventData", start, timeout=15)
    if not info:
        log.info("Lošimų automatas: puslapio duomenų negauta – bandysiu po 30 min.")
        want_html()
        return 30 * 60
    if info.get("is_event_completed"):
        log.info("Lošimų automatas: visi daiktai surinkti.")
        return 12 * 3600
    credits0 = fm_credits(page)
    tries = info.get("tries_info") or {}
    coins = int(tries.get("coins") or 0)
    spins = won = 0
    # 1) sukimai – kol yra gyvybių, kaina vien smaragdais, neviršytas paros limitas ir rezervas
    while True:
        price = tries.get("spin_price") or {}
        em = int(price.get("emeralds") or 0)
        if int(tries.get("emerald_tries_amount") or 0) <= 0 or price.get("credits") or price.get("dollars") or not em:
            break
        if slot_spent_today() + em > slot_daily_limit():
            if spins == 0 and slot_daily_limit():
                log.info("Lošimų automatas: šiandien jau išleista %d/%d smaragd.", slot_spent_today(), slot_daily_limit())
            break
        if not reserve_allows(em, "Lošimų automatas", page):
            break
        tag = page.evaluate("() => { const t = document.querySelector('.price-per-spin-wrapper .amount');"
                            " return t ? [t.className, parseInt(t.textContent.replace(/\\D/g, '')) || 0] : null; }")
        if not tag or "emerald" not in tag[0] or "credit" in tag[0] or tag[1] != em:
            log.info("Lošimų automatas: sukimo kaina ne smaragdais (%s) – nesukama.", tag)
            want_html()
            break
        btn = page.query_selector(".spin-btn")
        if not btn:
            log.info("Lošimų automatas: mygtuko „Spin“ nerasta.")
            want_html()
            break
        start = len(spy.items)
        btn.click()
        d = slot_body(spy, "EventSlotSpinRolls", start, timeout=12)
        if _slot_diamonds_dropped(credits0, d):
            return 12 * 3600
        if not d or d.get("status") != 1:
            log.info("Lošimų automatas: sukimas nepavyko (%s).", (d or {}).get("message"))
            break
        spins += 1
        slot_add_spent(em)
        gain = sum(int((r.get("rewards") or {}).get("coins") or 0) for r in d.get("spin_result") or [])
        won += gain
        count("slot_spins", quiet=True)
        if gain:
            count("slot_coins", gain, quiet=True)
        tries = d.get("tries_info") or {}
        coins = int(tries.get("coins") or coins + gain)
        nap(4.5)  # būgnų animacija
    if spins:
        log.info("Lošimų automatas: sukta %d k. (%d smaragd.), laimėta %d monetų – turima %d.", spins, spins * 3, won, coins)
    # 2) dėžės už monetas – pigiausia nebaigta zona
    got = _slot_buy_boxes(page, path, spy, info, coins, credits0)
    if got is False:
        return 12 * 3600
    # 3) kitas kartas – kai gyvybės vėl pilnos (jos nekaupiamos virš maksimumo)
    have = int(tries.get("emerald_tries_amount") or 0)
    mx = int(tries.get("max_emerald_tries_amount") or 5)
    nxt = int(tries.get("time_until_regenerate_emerald_try") or SLOT_TRY_SEC)
    if have >= mx:
        if slot_spent_today() + 3 > slot_daily_limit() or slot_daily_limit() == 0:
            return 3 * 3600  # paros limitas išnaudotas – patikrinama vėliau
        return 30 * 60
    return nxt + max(0, mx - have - 1) * SLOT_TRY_SEC + COOLDOWN_BUFFER_SEC


def _slot_buy_boxes(page, path, spy, info, coins, credits0):
    """Atidaro dėžes, kol užtenka monetų. Grąžina laimėtų daiktų skaičių arba False (sumažėjo deimantų)."""
    zones = list(enumerate(info.get("zones_info") or [], start=1))
    got, names = 0, []
    for _round in range(3):
        cand = [(int(z.get("reward_coins_price") or 0), i, z) for i, z in zones
                if not z.get("is_completed") and z.get("reward_coins_price")
                and (z.get("total_rewards_count") or {}).get("owned", 0) < (z.get("total_rewards_count") or {}).get("total", 1)]
        cand = [c for c in cand if c[0] <= coins]
        if not cand:
            break
        price, idx, zone = min(cand, key=lambda c: c[0])
        open_page(page, path, quiet=True)
        if not wait_for(page, f".zone-wrapper.zone-{idx}", timeout=10):
            want_html()
            break
        page.click(f".zone-wrapper.zone-{idx}")
        if not wait_for(page, ".play-btn-wrapper .btn-price-tag", timeout=10):
            log.info("Lošimų automatas: dėžės mygtuko nerasta.")
            want_html()
            break
        nap(1)
        completed = False
        while coins >= price and not completed:
            tag = page.evaluate("""() => { const b = document.querySelector('.play-btn-wrapper .btn-price-tag');
                const m = document.querySelector('.multiplier-button');
                return b ? [b.className, parseInt(b.textContent.replace(/\\D/g, '')) || 0, m ? m.textContent.trim() : ''] : null; }""")
            if (not tag or " coins" not in f" {tag[0]} " or "credit" in tag[0] or "emerald" in tag[0]
                    or tag[1] != price or tag[2].lower() not in ("x1", "")):
                log.info("Lošimų automatas: dėžės kaina neatitinka (%s) – neatidaroma.", tag)
                want_html()
                return got
            start = len(spy.items)
            page.click(".play-btn-wrapper .btn-price-tag.coins")
            d = slot_body(spy, "EventSlotBuyReward", start, timeout=12)
            if _slot_diamonds_dropped(credits0, d):
                return False
            if not d or d.get("status") != 1:
                log.info("Lošimų automatas: dėžė neatsidarė (%s).", (d or {}).get("message"))
                return got
            coins -= price
            rw = d.get("rewards") or {}
            for x in (rw.get("regular") or []) + (rw.get("final") or []):
                names.append(x.get("name") or x.get("type_name") or "daiktas")
                count("slot_items", note=f"{x.get('name') or 'daiktas'} ({zone.get('name')})", quiet=True)
            if rw.get("final") or rw.get("event_final"):
                count("slot_zones", note=zone.get("name") or "zona")
            got += 1
            completed = bool(d.get("is_zone_completed"))
            if d.get("is_event_completed"):
                completed = True
            if completed:
                zone["is_completed"] = True
            nap(2.5)
            for _ in range(3):
                if not dice_close_info_popup(page):
                    break
                nap(1)
    if got:
        log.info("Lošimų automatas: atidaryta dėžių %d – %s; monetų liko %d.", got, ", ".join(names), coins)
    return got


# ----------------------------------------------------------------------------
# Kalendorius (renginys „calendar“, pvz. „Kalėdinių eglučių ūkis“): 25 dienų, kasdien atsidaro vienas langelis
# su prizu. Atidaroma tik tai, ką žaidimas leidžia nemokamai (kaina be deimantų ir be smaragdų). Kai kurioms
# dienoms rodomas žaidimo vaizdo įrašas – paspaudus „Atsiimti“ palaukiama, kol diena atsidarys.
# Kalendorius neturi atskiro puslapio – atsidaro langu iš viršutinės renginių juostos.
# ----------------------------------------------------------------------------
CAL_DAY_SEL = ".days-grid .award-calendar-day"


def calendar_task(page, event_id):
    spy = FmSpy(page, ops=("AwardCalendar",))
    try:
        return _calendar(page, event_id, spy)
    finally:
        spy.close()
        try:
            page.keyboard.press("Escape")
        except PlaywrightError:
            pass


def _calendar(page, event_id, spy):
    open_page(page, "/welcome.php", quiet=True)
    start = len(spy.items)
    if not page.evaluate("id => { const a = document.querySelector('#event-' + id + '-notification');"
                         " if (!a) return false; a.click(); return true; }", str(event_id)):
        log.info("Kalendorius: renginio mygtuko nerasta.")
        return 3600
    body = spy.wait("GetAwardCalendarData", start, timeout=15)
    try:
        info = body["data"]["awardcalendar"]["EventInfo"]
        days = info["zone_info"]["days"]
    except (TypeError, KeyError):
        log.info("Kalendorius: duomenų negauta – bandysiu po valandos.")
        want_html()
        return 3600
    wait_for(page, CAL_DAY_SEL, timeout=10)
    credits0 = fm_credits(page)
    title = info.get("title") or "Kalendorius"
    opened = []
    for d in days:
        if d.get("open") or not d.get("can_be_open"):
            continue
        price = d.get("price") or {}
        if price.get("credits") or price.get("emeralds") or price.get("dollars"):
            log.info("Kalendorius: %d diena kainuoja (%s) – neatidaroma.", d["id"],
                     ", ".join(f"{v} {k}" for k, v in price.items() if v and k != "__typename"))
            continue
        video = (d.get("ads_required") or 0) > (d.get("ads_watched") or 0)  # žaidimo vaizdo įrašas – palaukiama, kol baigsis
        tile = page.evaluate_handle("""(a) => [...document.querySelectorAll(a.sel)].find(t =>
            ((t.querySelector('.day-number') || {}).textContent || '').trim() === String(a.day)) || null""",
                                    {"sel": CAL_DAY_SEL, "day": d["id"]}).as_element()
        btn = tile.query_selector(".claim-button") if tile else None
        if not btn or tile.query_selector('[class*="price"], [class*="credit"], [class*="diamond"]'):
            log.info("Kalendorius: %d dienos mygtukas „Atsiimti“ nerastas arba su kaina – neatidaroma.", d["id"])
            want_html()
            continue
        start = len(spy.items)
        press(btn)
        r = spy.wait("AwardCalendarOpenDay", start, timeout=120 if video else 12)
        try:
            m = r["data"]["awardcalendar"]["OpenDayMutation"]
        except (TypeError, KeyError):
            log.info("Kalendorius: %d dienos atsakymo negauta.", d["id"])
            continue
        credits = (m.get("lady_stats") or {}).get("credits")
        if credits0 is not None and credits is not None and credits < credits0:
            log.warning("Kalendorius: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
            notify_problem(MSG_TASK_FAILING, task="kalendorius (deimantai)", n=1)
            return 12 * 3600
        if m.get("status") != 1:
            log.info("Kalendorius: %d diena neatsidarė (%s).", d["id"], m.get("message"))
            continue
        rw = (m.get("rewards") or {})
        names = [x.get("tooltip") or x.get("type_name") or x.get("name") or "?" for x in
                 (rw.get("regular") or []) + (rw.get("final") or [])]
        amounts = [f"{x.get('name')} {x['amount']}" for x in rw.get("regular") or [] if x.get("amount")]
        opened.append(f"{d['id']} d.: " + ", ".join(amounts or names or ["prizas"]))
        count("calendar_days", note=f"„{title}“ {d['id']} diena")
        if rw.get("final"):
            count("calendar_final", note=title)
        nap(2)
    if opened:
        log.info("Kalendorius „%s“: atidaryta – %s.", title, "; ".join(opened))
    soon = [int(d["time_to_free_open"]) for d in days if not d.get("open") and (d.get("time_to_free_open") or 0) > 0]
    return (min(soon) + COOLDOWN_BUFFER_SEC) if soon else 6 * 3600


def event_play(page, ev, href):
    if ev["type"] == "teleport":
        global GRID_EVENT_PATH
        GRID_EVENT_PATH = href
        return teleport_task(page)
    if ev["type"] == "solitaire":
        return solitaire_task(page, href)
    if ev["type"] == "map":
        return map_task(page, href)
    if ev["type"] == "gifts":
        return gifts_task(page, href, ev.get("left"))
    if ev["type"] == "fashion_magazine":
        return fashion_magazine_task(page, href, ev.get("left"))
    if ev["type"] == "dice":
        return dice_task(page, href, ev.get("left"))
    if ev["type"] == "blocks":
        return blocks_task(page, href, ev.get("left"))
    if ev["type"] == "slot":
        return slot_task(page, href, ev.get("left"))
    if ev["type"] == "calendar":
        return calendar_task(page, ev.get("id") or href.rsplit("/", 1)[-1])
    if ev["type"] == "board":
        return board_task(page, href, ev.get("left"))
    if ev["type"] == "memory":
        return memory_task(page, href, ev.get("left"))
    return None


# ----------------------------------------------------------------------------
# Lentelė (renginys „board“, pvz. „Tamsioji žiema“): zonoje 3×3 uždarų dėžučių; radus tris vienodus –
# laimima (daiktas, doleriai ...). Dėžutės brangsta: 1, 1, 1, 2, 3 smaragdai, toliau – deimantai. Robotas
# atidaro tik smaragdines ir laukia, kol lentelė nemokamai atsinaujins (laikmatis). „Pradėti žaidimą“ už
# deimantus NIEKADA nespaudžiamas – tik kai nemokamas. Smaragdų – ne daugiau paros ribos („lentele <N>“)
# ir ne žemiau bendro rezervo.
# ----------------------------------------------------------------------------
BOARD_DAILY_EMERALDS = 100       # lentelė: smaragdų per parą dėžutėms („lentele <N>“; 0 – nežaisti)
BOARD_SQUARE_SEL = ".board-grid-wrapper .board-grid-item"


def board_spent_today():
    st = state.get("board_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def board_add_spent(n):
    state["board_spent"] = {"day": game_day(), "em": board_spent_today() + int(n)}
    save_state()
    count("board_emeralds", n, quiet=True)


def board_daily_limit():
    v = state.get("board_daily_emeralds", BOARD_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else BOARD_DAILY_EMERALDS


def board_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    try:
        data = body["data"]["board"]
        return data.get("EventInfo") or next(iter(data.values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def board_task(page, path, left_sec=None):
    spy = FmSpy(page, ops=("Board",))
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
    return max(60, t + COOLDOWN_BUFFER_SEC) if t > 0 else 30 * 60  # laukiama nemokamos lentelės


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
            log.info("Lentelė: „Pradėti žaidimą“ kainuoja (%s %s) – nespaudžiama, laukiama nemokamo.", btn["price"], btn["cls"])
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
    credits = fm_credits(page)
    if credits0 is not None and credits is not None and credits < credits0:
        log.warning("Lentelė: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        notify_problem(MSG_TASK_FAILING, task="lentelė (deimantai)", n=1)
        return False
    if not d or d.get("status") != 1:
        log.info("Lentelė: nauja lentelė nepradėta (%s).", (d or {}).get("message"))
        return None
    log.info("Lentelė: pradėta nauja lentelė (nemokamai).")
    nap(2)
    return d


def _board(page, path, spy):
    start = len(spy.items)
    open_page(page, path, quiet=True)
    info = board_body(spy, "GetBoardData", start, timeout=15)
    if not info:
        log.info("Lentelė: puslapio duomenų negauta – bandysiu po 30 min.")
        want_html()
        return 30 * 60
    if info.get("is_event_completed"):
        log.info("Lentelė: visi daiktai surinkti.")
        return 12 * 3600
    if not info.get("can_be_played", True):
        log.info("Lentelė: renginio dabar žaisti negalima.")
        return 6 * 3600
    zone = info.get("zone_info") or {}
    reset_info = info.get("reset_board_info") or {}
    credits0 = fm_credits(page)
    if not wait_for(page, BOARD_SQUARE_SEL, timeout=15):
        log.info("Lentelė: dėžučių puslapyje nerasta.")
        want_html()
        return 30 * 60
    nap(1.5)  # lentelės atsiradimo animacija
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
                    log.info("Lentelė: šiandien jau išleista %d/%d smaragd.", board_spent_today(), board_daily_limit())
                limited = True
                break
            if not reserve_allows(em, "Lentelė", page):
                limited = True
                break
            idx = closed[0]
            squares = page.query_selector_all(BOARD_SQUARE_SEL)
            if idx >= len(squares):
                log.info("Lentelė: dėžučių puslapyje %d, o duomenyse %d – stabdoma.", len(squares), len(closed))
                want_html()
                failed = True
                break
            sq = squares[idx]
            tag = sq.evaluate("""e => { const t = e.querySelector('.board-price-tag');
                return {cls: e.className, price: t ? [t.className, parseInt(t.textContent.replace(/\\D/g, '')) || 0] : null}; }""")
            if (" opened" in f" {tag['cls']} " or not tag["price"] or "emerald" not in tag["price"][0]
                    or "credit" in tag["price"][0] or tag["price"][1] != em):
                log.info("Lentelė: dėžutės kaina puslapyje neatitinka (%s) – neatidaroma.", tag)
                want_html()
                failed = True
                break
            start = len(spy.items)
            sq.click()
            d = board_body(spy, "OpenBoardSquare", start, timeout=12)
            credits = fm_credits(page)
            if credits0 is not None and credits is not None and credits < credits0:
                log.warning("Lentelė: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
                notify_problem(MSG_TASK_FAILING, task="lentelė (deimantai)", n=1)
                return 12 * 3600
            if not d or d.get("status") != 1:
                log.info("Lentelė: dėžutė neatsidarė (%s).", (d or {}).get("message"))
                failed = True
                break
            opened += 1
            spent += em
            board_add_spent(em)
            count("board_squares", quiet=True)
            rw = d.get("rewards") or {}
            for x in (rw.get("regular") or []) + (rw.get("final") or []):
                name = _board_reward_name(x)
                found.append(name)
                items += 1
                count("board_items", note=f"{name} ({zone.get('name') or 'zona'})", quiet=True)
            if rw.get("final"):
                count("board_zones", note=zone.get("name") or "zona")
            reset_info = d.get("reset_board_info") or reset_info
            if d.get("is_event_completed"):
                log.info("Lentelė: atidaryta %d dėž., laimėta: %s. Renginys užbaigtas!", opened, ", ".join(found) or "–")
                return 12 * 3600
            if d.get("is_zone_completed"):
                log.info("Lentelė: zona „%s“ užbaigta – kita zona.", zone.get("name") or "?")
                log.info("Lentelė: atidaryta %d dėž. (%d smaragd.), laimėta prizų %d%s.", opened, spent, items,
                         f" – {', '.join(found)}" if found else "")
                return 60  # kita zona – iš naujo nuskaitomas puslapis
            zone = d.get("zone_info") or zone
            closed = _board_closed(zone)
            nap(1.5)  # dėžutės atidarymo animacija
        if failed or limited:
            break
    if opened:
        log.info("Lentelė: atidaryta %d dėž. (%d smaragd.), laimėta prizų %d%s.", opened, spent, items,
                 f" – {', '.join(found)}" if found else "")
    return _board_wait(reset_info, bool(_board_closed(zone)) and bool(_board_emerald_price(zone)), limited, failed)


# ----------------------------------------------------------------------------
# Atminties žaidimas (renginys „memory“): lentelėje (pvz. 4×3) uždarytos kortelės poromis. Atverčiamos dvi:
# jei vienodos – lieka atverstos ir duoda prizą (daiktą, kaspinėlių ...), jei ne – užsiverčia atgal.
# Kortelė kainuoja 2 smaragdus (kol yra nemokamų bandymų – nemokamai). Robotas įsimena kiekvieną pamatytą
# kortelę (state["memory_cards"]), todėl pirma atverčia žinomas poras, o nežinomą kortelę – tik kai poros nėra.
# „Pradėti žaidimą“ (nauja lentelė) spaudžiamas tik kai jis nemokamas; deimantais niekada nemokama.
# ----------------------------------------------------------------------------
MEMORY_DAILY_EMERALDS = 100      # atmintis: smaragdų per parą kortelėms („atmintis <N>“; 0 – tik nemokami bandymai)
MEMORY_CELL_SEL = ".memory-grid-wrapper > div"
MEMORY_CURRENCY_KEYS = {"Dollars": "earn_dollars", "Emeralds": "earn_emerald", "FashionPoints": "earn_fashion_points"}


def memory_spent_today():
    st = state.get("memory_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def memory_add_spent(n):
    state["memory_spent"] = {"day": game_day(), "em": memory_spent_today() + int(n)}
    save_state()
    count("memory_emeralds", n, quiet=True)


def memory_daily_limit():
    v = state.get("memory_daily_emeralds", MEMORY_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else MEMORY_DAILY_EMERALDS


def memory_body(spy, op, start, timeout=12):
    body = spy.wait(op, start, timeout=timeout)
    try:
        data = body["data"]["memory"]
        return data.get("EventInfo") or next(iter(data.values()))
    except (KeyError, TypeError, StopIteration, AttributeError):
        return None


def memory_task(page, path, left_sec=None):
    spy = FmSpy(page, ops=("Memory",))  # MemoryEventData, EventMemoryOpenGridSquareMutation, EventMemoryResetBoardMutation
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
        st = state.get("memory_cards")
        if not isinstance(st, dict) or st.get("key") != key:
            st = {"key": key, "seen": {}, "map_ok": True, "matched": 0}
        self.st = st
        state["memory_cards"] = st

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
            log.info("Atmintis: „Pradėti žaidimą“ ne nemokamas – nespaudžiama, laukiama nemokamo.")
        return None
    start = len(spy.items)
    # mygtukas nuolat „pulsuoja“ (CSS animacija), todėl Playwright page.click() jo niekada nelaiko stabiliu – spaudžiama JS
    if not click(page, ".memory-grid-and-btn-wrapper .reset-wrap button"):
        return None
    d = memory_body(spy, "ResetBoard", start, timeout=12)
    credits = fm_credits(page)
    if credits0 is not None and credits is not None and credits < credits0:
        log.warning("Atmintis: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
        notify_problem(MSG_TASK_FAILING, task="atminties žaidimas (deimantai)", n=1)
        return False
    if not d or d.get("status") != 1:
        log.info("Atmintis: nauja lentelė nepradėta (%s).", (d or {}).get("message"))
        return None
    count("memory_games", note="nemokamai")
    nap(6)  # kortelės sumaišomos ir išdėliojamos (animacija)
    return d


def _memory_rewards(d, zone_name, found):
    rw = d.get("rewards") or {}
    earned = {}
    for x in (rw.get("regular") or []) + (rw.get("collectible") or []) + (rw.get("final") or []):
        key = MEMORY_CURRENCY_KEYS.get(x.get("type_name"))
        if key and x.get("amount"):
            earned[key] = earned.get(key, 0) + int(x["amount"])
            continue
        name = _board_reward_name(x)
        found.append(name)
        count("memory_items", note=f"{name} ({zone_name})", quiet=True)
    if earned:
        count_earnings("Atminties žaidimas", earned, src="memory")
    if rw.get("final"):
        count("memory_zones", note=zone_name)


def _memory_open(page, spy, cells, pos, em, credits0):
    """Atverčia vieną kortelę. Grąžina OpenGridSquareMutation duomenis, None (nepavyko) arba False (deimantai)."""
    idx = cells[pos][0]
    for attempt in range(2):
        els = page.query_selector_all(MEMORY_CELL_SEL)
        if idx >= len(els):
            log.info("Atmintis: kortelių puslapyje %d, o duomenyse daugiau – stabdoma.", len(els))
            want_html()
            return None
        el = els[idx]
        tag = el.evaluate("""e => { const t = e.querySelector('.square-price-tag');
            return {cls: e.className, price: t ? [t.className, parseInt(t.textContent.replace(/\\D/g, '')) || 0] : null}; }""")
        cls = f" {tag['cls']} "
        if " memory-grid-item " not in cls or " opened " in cls or " pending " in cls or "fake" in cls:
            log.info("Atmintis: kortelė puslapyje atrodo kitaip nei duomenyse (%s) – neatverčiama.", tag["cls"])
            want_html()
            return None
        if em and (not tag["price"] or "emerald" not in tag["price"][0] or "credit" in tag["price"][0]
                   or tag["price"][1] != em):
            log.info("Atmintis: kortelės kaina puslapyje neatitinka (%s) – neatverčiama.", tag["price"])
            want_html()
            return None
        if not em and tag["price"]:
            log.info("Atmintis: kortelė turėjo būti nemokama, bet rodoma kaina (%s) – neatverčiama.", tag["price"])
            want_html()
            return None
        start = len(spy.items)
        press(el)  # kortelės irgi animuojamos – spaudžiama JS (kaip visur robote)
        d = memory_body(spy, "OpenGridSquare", start, timeout=8)
        credits = fm_credits(page)
        if credits0 is not None and credits is not None and credits < credits0:
            log.warning("Atmintis: DEIMANTŲ SUMAŽĖJO (%s → %s) – sustabdoma!", credits0, credits)
            notify_problem(MSG_TASK_FAILING, task="atminties žaidimas (deimantai)", n=1)
            return False
        if d:
            return d
        nap(3)  # kortelės dar užsiverčia / sprogsta (animacija) – spaudimas ignoruotas
    return None


def _memory(page, path, spy):
    start = len(spy.items)
    open_page(page, path, quiet=True)
    info = memory_body(spy, "MemoryEventData", start, timeout=15)
    if not info:
        log.info("Atmintis: puslapio duomenų negauta – bandysiu po 30 min.")
        want_html()
        return 30 * 60
    if not info.get("can_be_played", True):
        log.info("Atmintis: renginio dabar žaisti negalima.")
        return 6 * 3600
    zone = info.get("zone_info") or {}
    if zone.get("same_squares_count") not in (None, 2):
        log.info("Atmintis: kortelės ne poromis (po %s) – robotas tokio dar nemoka.", zone.get("same_squares_count"))
        want_html()
        return 12 * 3600
    zone_name = zone.get("name") or "zona"
    if zone.get("is_completed"):
        log.info("Atmintis: zona „%s“ jau užbaigta – visi prizai surinkti.", zone_name)
        return 12 * 3600
    book = _MemoryBook(info.get("id"), zone.get("id"))
    credits0 = fm_credits(page)
    if not wait_for(page, MEMORY_CELL_SEL, timeout=15):
        log.info("Atmintis: kortelių puslapyje nerasta.")
        want_html()
        return 30 * 60
    nap(4)  # kortelių atsiradimo animacija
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
            log.info("Atmintis: pradėta nauja lentelė (nemokamai).")
            continue
        book.sync(cells)
        pending = next((p for p, (_, k, _) in cells.items() if k == "pending"), None)
        while True:
            pos = _memory_pick(cells, book, pending)
            if pos is None:
                break
            em = _memory_price(zone)
            if em is None:
                log.info("Atmintis: nemokamų bandymų nėra, o kortelė kainuoja ne smaragdais – laukiama.")
                limited = True
                break
            # poros pradžiai reikia sumos abiem kortelėms (kad pirmoji neliktų viena)
            free = int(zone.get("free_tries_left") or 0)
            full = _memory_price(dict(zone, free_tries_left=0))
            if pending is None and free < 2 and full is None:
                log.info("Atmintis: antroji kortelė kainuotų ne smaragdais – pora nepradedama.")
                limited = True
                break
            need = em if pending is not None else em + (0 if free >= 2 else full)
            if need and memory_spent_today() + need > memory_daily_limit():
                if memory_daily_limit():
                    log.info("Atmintis: šiandien jau išleista %d/%d smaragd.", memory_spent_today(), memory_daily_limit())
                limited = True
                break
            if need and not reserve_allows(need, "Atmintis", page):
                limited = True
                break
            d = _memory_open(page, spy, cells, pos, em, credits0)
            if d is False:
                return 12 * 3600
            if not d or d.get("status") != 1:
                log.info("Atmintis: kortelė neatsivertė (%s).", (d or {}).get("message"))
                failed = True
                break
            flips += 1
            count("memory_flips", quiet=True)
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
                nap(1.5)  # kortelės atsivertimo animacija
                continue
            pending = None
            if value is not None and value == book.value(first, cells) or (cells.get(pos) or (0, ""))[1] == "matched":
                pairs += 1
                count("memory_pairs", quiet=True)
                _memory_rewards(d, zone_name, found)
                nap(3)  # poros „sprogimo“ animacija
            else:
                nap(3.5)  # kortelės užsiverčia atgal
            book.sync(cells)
            save_state()
            if zone.get("is_completed"):
                log.info("Atmintis: zona „%s“ užbaigta – kita zona.", zone_name)
                log.info("Atmintis: atversta %d kort. (%d smaragd.), porų %d%s.", flips, spent, pairs,
                         f" – {', '.join(found)}" if found else "")
                return 60  # kita zona – iš naujo nuskaitomas puslapis
        save_state()
        if failed or limited:
            break
        if any(k in ("closed", "pending") for _, k, _ in _memory_cells(zone).values()):
            break  # dar liko kortelių, bet nebėra kuo žaisti
    if flips:
        log.info("Atmintis: atversta %d kort. (%d smaragd.), porų %d%s.", flips, spent, pairs,
                 f" – {', '.join(found)}" if found else "")
    if failed:
        return 30 * 60
    if limited:
        return 3 * 3600
    t = int(info.get("reset_cooldown") or 0)
    left = any(k in ("closed", "pending") for _, k, _ in _memory_cells(zone).values())
    if not left:
        return max(60, t + COOLDOWN_BUFFER_SEC) if t > 0 else 30 * 60  # laukiama nemokamos naujos lentelės
    return 3 * 3600


# ----------------------------------------------------------------------------
# Kartojami renginiai („1 nemokamas kartojamas žaidimas“): kai vieta laisva, atsitiktinai išsirenkamas senas
# renginys, kurį robotas moka žaisti (FLASHBACK_PLAYABLE), ir žaidžiamas kaip įprastas renginys. Jam pasibaigus
# (trukmė 3 d.) vieta vėl laisva – renkamasi kitas. Spaudžiama tik „Nemokamai“ ir „Aktyvuoti“.
# ----------------------------------------------------------------------------
FLASHBACK_TILES_JS = """() => [...document.querySelectorAll('.more-flashbacks-list-js .flashback-item-js')].map(t => {
    const a = t.querySelector('.view-event-button a'), u = t.querySelector('.unlock-event-button');
    const r = ((t.querySelector('.all-rewards-button-label') || {}).textContent || '').match(/(\\d+)\\s*\\/\\s*(\\d+)/);
    return {id: t.dataset.id, href: a ? a.getAttribute('href') : '', title: ((t.querySelector('.item-title') || {}).textContent || '').trim(),
            got: r ? +r[1] : null, total: r ? +r[2] : null, free: !!u && /Nemokamai/i.test(u.textContent)};
})"""


def flashback_slot_free(page):
    return page.evaluate("""() => { const b = document.querySelector('.flashbacks-slots .choose-flashback-button-js[data-type="event_types"]');
        return !!b; }""")


def choose_flashback(page, busy_types):
    """Išrenka ir aktyvuoja vieną nemokamą kartojamą renginį. Grąžina pavadinimą arba None."""
    if not state.get("flashback_auto", True) or time.time() < state.get("flashback_retry", 0):
        return None
    state["flashback_retry"] = time.time() + 6 * 3600  # nepavykus – kitas bandymas po 6 val.
    save_state()
    allowed = [t for t in FLASHBACK_PLAYABLE if t not in busy_types]
    if not allowed:
        return None
    page.evaluate("""() => { const b = document.querySelector('.flashbacks-slots .choose-flashback-button-js[data-type="event_types"]');
        if (b) b.click(); }""")
    if not wait_for(page, ".more-flashbacks-list-js .flashback-item-js", timeout=15):
        log.info("Kartojamų renginių sąrašas neatsidarė.")
        return None
    nap(2)
    try:  # filtras: tik tie žaidimų tipai, kuriuos robotas moka
        click(page, ".flashbacks-filter-header-wrapper .filter-icon")
        nap(1)
        note_event_types(read_event_type_tiles(page))  # filtras jau atidarytas – kartu atnaujinamas tipų sąrašas
        click(page, ".flashback-content-buttons .clear-all")
        nap(0.5)
        for t in allowed:
            click(page, f'.flashback-content-tab-content-tile[data-category-type="event_types"][data-data-type="{t}"]')
            nap(0.3)
        click(page, ".flashback-content-buttons .search")
        nap(3)
    except PlaywrightError as e:
        log.info("Kartojamų renginių filtras nesuveikė (%s) – renkamasi iš rodomų.", short_error(e))
    for _ in range(6):  # sąrašas įsikelia slenkant
        page.evaluate("""() => { const s = document.querySelector('.more-flashbacks-scroller-container-js')
            || document.querySelector('.more-flashbacks-list-js'); if (s) s.scrollTop = s.scrollHeight; }""")
        nap(1)
    history = state.setdefault("flashback_history", [])
    pattern = re.compile(r"^/events/(" + "|".join(allowed) + r")\.php\?event_id=\d+$")
    tiles = [t for t in page.evaluate(FLASHBACK_TILES_JS) if t["free"] and pattern.match(t["href"] or "")
             and t["id"] not in history and (t["total"] is None or (t["got"] or 0) < t["total"])]
    fresh = [t for t in tiles if not t["got"]]
    if not (fresh or tiles):
        log.info("Nemokamų kartojamų renginių, kuriuos robotas moka (%s), nerasta.", ", ".join(allowed))
        page.keyboard.press("Escape")
        return None
    pick = random.choice(fresh or tiles)
    tile = page.query_selector(f'.more-flashbacks-list-js .flashback-item-js[data-id="{pick["id"]}"]')
    tile.scroll_into_view_if_needed()
    tile.hover()
    nap(1)
    unlock = tile.query_selector(".unlock-event-button")
    if not unlock or "Nemokamai" not in (unlock.text_content() or ""):
        return None
    unlock.click()
    nap(2)
    message = page.evaluate("() => { const m = document.querySelector('#popupMessage'); return m ? m.textContent : ''; }") or ""
    activate = next((b for b in visible_elements(page, "#confirm-buttons-container button, #popup button")
                     if (b.text_content() or "").strip() == "Aktyvuoti"), None)
    if "aktyvuoti" not in message.lower() or not activate:
        log.warning("Kartojamo renginio patvirtinimas atrodo kitaip nei tikėtasi – nespaudžiama.")
        want_html()
        page.keyboard.press("Escape")
        return None
    press(activate)
    nap(3)
    history.append(pick["id"])
    state["flashback_history"] = history[-200:]
    state.pop("flashback_retry", None)
    save_state()
    kind = pattern.match(pick["href"]).group(1)
    count("flashbacks", note=f"„{pick['title']}“ ({kind})")
    log.info("Pasirinktas kartojamas renginys: „%s“ (%s, %s).", pick["title"], kind,
             f"{pick['got']}/{pick['total']}" if pick["total"] else "?")
    return pick["title"]


def event_task(page):
    """
    Pagal viršutinę renginių juostą nustato vykstančius renginius ir žaidžia VISUS, kuriuos moka (pvz. soliteris ir
    žemėlapis gali vykti tuo pačiu metu). Kiekvienas renginys turi savo „kitą kartą“ (state["event_next"]).
    """
    if not on_game_site(page) or not page.query_selector("#header-events-container"):
        open_page(page, "/welcome.php", quiet=True)
    try:
        if catalog_event_types(page):
            open_page(page, "/welcome.php", quiet=True)
    except PlaywrightError as e:
        log.info("Renginių tipų sąrašo perskaityti nepavyko (%s).", short_error(e))
    events = [ev for ev in page.evaluate(EVENTS_JS) if ev["href"]]
    try:
        if flashback_slot_free(page) and choose_flashback(page, {ev["type"] for ev in events if not ev["flashback"]}):
            open_page(page, "/welcome.php", quiet=True)
            events = [ev for ev in page.evaluate(EVENTS_JS) if ev["href"]]
    except PlaywrightError as e:
        log.info("Kartojamo renginio pasirinkti nepavyko (%s).", short_error(e))
    if not events:
        log.info("Renginio viršutinėje juostoje nerasta – tikrinsiu po 6 val.")
        return 6 * 3600
    seen = state.get("events_seen")
    if not isinstance(seen, list):
        seen = [state["event_seen"]] if state.get("event_seen") else []
    nexts = state.get("event_next") if isinstance(state.get("event_next"), dict) else {}
    waits = []
    for ev in events:
        u = urlparse(ev["href"])
        href = u.path + ("?" + u.query if u.query else "")
        key = f'{ev["type"]}:{href}'
        if key not in seen:
            seen.append(key)
            log.info("Vyksta renginys: %s „%s“%s", ev["kind"] or ev["type"], ev["title"] or "?",
                     f", liko {fmt_duration(ev['left'])}" if ev["left"] else "")
        if ev["type"] not in EVENT_HANDLERS:
            if state.get("event_html_saved") != key:
                state["event_html_saved"] = key
                open_page(page, href, quiet=True)
                nap(5)  # renginio lenta kraunasi lėtai
                saved = save_debug_html(page, f'renginys-{ev["type"] or "nezinomas"}')
                log.info("Renginio „%s“ (%s) robotas dar nemoka.%s", ev["title"] or "?", ev["type"] or "?",
                         f" Jo puslapis išsaugotas – atsiųsk failą {saved.name}" if saved else "")
            continue
        due = nexts.get(key, 0)
        if due > time.time() + 30:
            waits.append(due - time.time())
            continue
        wait = event_play(page, ev, href)
        wait = wait if isinstance(wait, (int, float)) and not isinstance(wait, bool) and wait > 0 else 30 * 60
        if ev["left"]:
            wait = min(wait, ev["left"] + 60)
        nexts[key] = time.time() + wait
        waits.append(wait)
    keys_now = {f'{e["type"]}:{urlparse(e["href"]).path}' for e in events}
    state["events_seen"] = [k for k in seen if k.split("?")[0] in keys_now][-10:]
    state["event_next"] = {k: v for k, v in nexts.items() if k.split("?")[0] in keys_now}
    save_state()
    return max(60, min(waits)) if waits else 12 * 3600


# ----------------------------------------------------------------------------
# Žemėlapiai (renginys „map“): 6 zonos, kiekvienoje 11×11 langelių ir 36 paslėpti daiktai (+ finalinis prizas).
# Užuominų nėra: atverstas langelis – arba daikto dalis, arba tuščias (sužinoma tik iš serverio atsakymo).
# Langelis kainuoja 1 bandymą (daugiausiai 5, +1 kas 10 min.) IR 2 smaragdus; be bandymų kaina – deimantais.
# ----------------------------------------------------------------------------
MAP_PRICE_SEL = ".zone-grid-price-area-wrapper .square-price-tag"
MAP_REWARD_KEYS = {"fashion": "earn_fashion_points", "mados": "earn_fashion_points", "dollar": "earn_dollars",
                   "doler": "earn_dollars", "emerald": "earn_emerald", "smarag": "earn_emerald", "key": "earn_keys",
                   "rakt": "earn_keys", "exp": "earn_exp"}
MAP_TRIES_SEL = ".currency-tries .currency-circle-full"


def map_spent_today():
    st = state.get("map_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def map_daily_limit():
    v = state.get("map_daily_emeralds", MAP_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else MAP_DAILY_EMERALDS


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
        open_page(page, path)
    # laukiama, kol pasirodys arba langeliai, arba zonų sąrašas (lėtai kraunantis – iki 20 s)
    wait_for(page, f"{SEL_GRID_SQUARE}, .map-zone-status", timeout=20)
    if page.query_selector(SEL_GRID_SQUARE):
        return True
    btn = page.query_selector(".map-zone-status.active .map-zone-enter-btn")
    if not btn:
        return map_next_zone(page)
    press(btn)
    for _ in range(20):
        nap(0.5)
        second = page.evaluate_handle("""() => [...document.querySelectorAll('.map-details-popup button, .zone-details-wrapper button')]
            .find(b => b.getClientRects().length && /įeiti/i.test(b.innerText)) || null""")
        if second.evaluate("e => !!e"):
            second.evaluate("e => e.click()")
            count("clicks")
            break
    return wait_for(page, SEL_GRID_SQUARE, timeout=15)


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
        log.info("Žemėlapis: visos zonos baigtos! 🎉")
        state["map_unlock_at"] = time.time() + 24 * 3600
        return False
    press(z)
    nap(2.5)
    info = page.evaluate("""() => { const pop = document.querySelector('.map-details-popup');
        if (!pop || !pop.getClientRects().length) return null;
        const btns = [...pop.querySelectorAll('button')].filter(b => b.getClientRects().length && /įeiti/i.test(b.innerText));
        const free = btns.find(b => !b.querySelector('[class*=price], [class*=credit], [class*=diamond]') && !/credit|price/.test(b.className));
        if (free) free.setAttribute('data-ap-enter', '1');
        const m = pop.innerText.match(/Atsirakins po\\s*([\\d:]+)/i);
        return {free: !!free, timer: m ? m[1] : ''}; }""")
    if info and info["free"]:
        press(page.query_selector("[data-ap-enter='1']"))
        log.info("Žemėlapis: įeinama į kitą zoną.")
        return wait_for(page, SEL_GRID_SQUARE, timeout=15)
    left = parse_timer((info or {}).get("timer"))
    if left:
        if abs(state.get("map_unlock_at", 0) - (time.time() + left)) > 300:
            log.info("Žemėlapis: kita zona atsirakins %s (už deimantus – niekada).", when(time.time() + left))
        state["map_unlock_at"] = time.time() + left
    else:
        log.info("Žemėlapis: kitos zonos būsena neaiški – tikrinsiu po 1 val.")
        want_html()
        state["map_unlock_at"] = time.time() + 3600
    save_state()
    return False


def map_task(page, path):
    limit = map_daily_limit()
    if not limit:
        log.info("Žemėlapis išjungtas (zemelapis 0).")
        return 6 * 3600
    if not map_enter_zone(page, path):
        return max(300, state.get("map_unlock_at", time.time() + 3600) - time.time() + 120)
    cells = state.setdefault("map_cells", {})
    flips = found_now = 0
    st = page.evaluate(MAP_STATE_JS, SEL_GRID_SQUARE)
    if (st["found"] or 0) >= 37 or (st["opened"] and all(st["opened"])):
        # rodoma jau baigta zona (žaidimas atsimena paskutinę) – grįžtama į žemėlapį ir einama į aktyvią
        log.info("Žemėlapis: rodoma baigta zona (%s/37) – einama į kitą.", st["found"])
        back = page.query_selector(".event-header-back-button")
        if back:
            press(back)
            wait_for(page, ".map-zone-status", timeout=15)  # laukiama, kol tikrai pasirodys zonų sąrašas
            nap(1)
        if not map_enter_zone(page, None) or (page.evaluate(MAP_STATE_JS, SEL_GRID_SQUARE)["found"] or 0) >= 37:
            return max(300, state.get("map_unlock_at", time.time() + 3600) - time.time() + 120)
        cells.clear()
        st = page.evaluate(MAP_STATE_JS, SEL_GRID_SQUARE)
    credits_start = st["credits"]
    while flips < 5 and st["tries"]:
        # Saugikliai: kaina turi būti smaragdais ir ne didesnė nei MAP_MAX_PRICE (be bandymų ji – deimantais)
        if "icon-currency-emeralds" not in st["priceCls"].split() or not st["price"] or st["price"] > MAP_MAX_PRICE:
            log.info("Žemėlapis: langelio kaina %s (%s) – nespaudžiama.", st["price"], st["priceCls"].split()[-1:] or "?")
            break
        price = st["price"]
        if map_spent_today() + price > limit:
            log.info("Žemėlapis: šiandien jau išleista %d smaragdų (riba %d).", map_spent_today(), limit)
            break
        if not reserve_allows(price, "Žemėlapis", page):
            break
        opened = {i for i, o in enumerate(st["opened"]) if o}
        hits = set(cells.get("hits", [])) & opened
        cols = (page.evaluate(GRID_READ_JS, SEL_GRID_SQUARE) or {}).get("cols") or 11
        i = map_choose(cols, len(st["opened"]), opened, hits)
        if i is None:
            log.info("Žemėlapis: neatverstų langelių neliko.")
            break
        page.evaluate(MAP_HOOK_JS)
        page.evaluate("() => { window.__apMap = null; }")
        press(page.query_selector_all(SEL_GRID_SQUARE)[i])
        after, answer = st, None
        for k in range(24):  # iki 12 s: laukiama, kol langelis bus atverstas
            nap(0.5)
            after = page.evaluate(MAP_STATE_JS, SEL_GRID_SQUARE)
            answer = page.evaluate("() => window.__apMap")
            if i < len(after["opened"]) and after["opened"][i] and (answer or after["found"] != st["found"] or k > 6):
                break
        if not (i < len(after["opened"]) and after["opened"][i]):
            log.warning("Žemėlapis: langelis neatsivertė – stabdoma.")
            want_html()
            return ERROR_RETRY_MIN * 60
        data = (answer or {}).get("data") or {}
        if data and data.get("status") not in (1, None):
            log.warning("Žemėlapis: žaidimas atsakė „%s“ – stabdoma.", data.get("message") or data.get("code"))
            want_html()
            break
        # Deimantai: jei jų sumažėjo – iškart stabdoma ir renginys išjungiamas
        credits_now = (data.get("lady_stats") or {}).get("credits", after["credits"])
        if credits_start is not None and credits_now is not None and credits_now < credits_start:
            log.warning("Žemėlapis: SUMAŽĖJO DEIMANTŲ (%s → %s)! Renginys išjungiamas.", credits_start, credits_now)
            notify_problem(MSG_CRASH, err="žemėlapyje sumažėjo deimantų – renginys išjungtas")
            state["map_daily_emeralds"] = 0
            save_state()
            return 12 * 3600
        zone = ((answer or {}).get("vars") or {}).get("zoneId") or cells.get("zone") or "?"
        if cells.get("zone") != zone:  # nauja zona – rezultatai iš naujo
            cells.clear()
            cells.update({"zone": zone, "hits": [], "miss": []})
        flips += 1
        state["map_spent"] = {"day": game_day(), "em": map_spent_today() + price}
        count("map_emeralds", price, quiet=True)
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
            count_earnings("Žemėlapio langelis", earned, src="map")
        for x in extras:
            count("map_boosters", note=x)
        if hit:
            found_now += 1
            cells["hits"].append(i)
            item = next((rw.get("item") for rw in rewards if rw.get("item")), None) or {}
            count("map_found", note=f"{r + 1} eil., {c + 1} stulp.: {item.get('name') or item.get('tooltip') or 'drabužis'}"
                  f" – zonoje {owned}/{zone_count.get('total', 37)}")
        else:
            cells["miss"].append(i)
            count("map_opened", quiet=True)
        save_state()
        if owned is not None:
            after["found"] = owned
        if data.get("is_zone_completed") or (owned or 0) >= (zone_count.get("total") or 37):
            count("map_zones")
            log.info("Žemėlapis: zona baigta – surinkti visi daiktai! 🎉")
            notify(random.choice(MSG_MAP_ZONE), event="map")
            cells.clear()
            save_state()
            return 120  # kitą zoną – netrukus
        st = after
        random_delay()
        st = page.evaluate(MAP_STATE_JS, SEL_GRID_SQUARE)
    if flips:
        log.info("Žemėlapis: atversta %d (rasta %d), zonoje surinkta %s/37 | šiandien išleista %d/%d smaragd.",
                 flips, found_now, st["found"] if st["found"] is not None else "?", map_spent_today(), limit)
    elif not st["tries"]:
        log.info("Žemėlapis: bandymų nėra (kitas po %s), zonoje surinkta %s/37.", st["timer"] or "?",
                 st["found"] if st["found"] is not None else "?")
    # kitas kartas: kol susikaups ~4 bandymai (bet ne 5 – tada atsistatymas sustotų)
    nxt = parse_timer(st["timer"]) or MAP_TRY_SEC
    return max(300, nxt + 3 * MAP_TRY_SEC)


# ----------------------------------------------------------------------------
# Soliteris: kortą nuo stalo galima paimti, jei ji 1 aukštesnė arba žemesnė už atverstą; K ir A jungiasi
# (žaidimo užuomina prie K rodo „A arba Q“)
# ----------------------------------------------------------------------------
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
        nap(0.5)
        st = page.evaluate(SOL_STATE_JS)
        if done(st):
            return st
    page.goto(BASE_URL + path, wait_until="domcontentloaded")
    wait_for(page, ".solitaire-table-cards-wrapper", timeout=15)
    close_deal_popup(page)
    for _ in range(10):
        nap(0.5)
        st = page.evaluate(SOL_STATE_JS)
        if done(st):
            log.info("Soliteris: animacija užstrigo – perkrauta, veiksmas įvyko.")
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
        nap(0.5)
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
    prog = state.get("sol_progress") or {}
    if prog.get("sig") != sig:
        state["sol_progress"] = {"sig": sig, "ts": now}
        save_state()
        return
    ng = st["newGame"] or {}
    can_act = (deck.get("left", 0) > 0 and deck.get("price") == 0) or \
              (ng and not ng.get("paid") and (ng.get("freeText") or not parse_timer(st["timer"])))
    if can_act and now - prog.get("ts", now) >= SOL_STALL_ALERT_H * 3600 and not prog.get("alerted"):
        prog["alerted"] = True
        state["sol_progress"] = prog
        save_state()
        msg = (f"Soliteris jau {SOL_STALL_ALERT_H} val. nejuda, nors yra ką daryti (nemokamas traukimas ar naujas "
               f"žaidimas) – gal užstrigo? Zona {st['zone'] or '?'}, kaladėje {deck.get('left', 0)}.")
        log.warning(msg)
        want_html()
        notify("🃏 " + msg, ping=True)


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
    budget = [SOL_SEARCH_LIMIT if limit is None else limit]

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


def sol_estimate(cols, top, k, rollouts=SOL_ROLLOUTS):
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
    st = state.get("sol_spent")
    return st["em"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def sol_spend(amount):
    state["sol_spent"] = {"day": game_day(), "em": sol_spent_today() + amount}
    save_state()
    count("sol_emeralds", amount, quiet=True)


def sol_daily_limit():
    v = state.get("sol_daily_emeralds", SOL_DAILY_EMERALDS)
    return v if isinstance(v, int) and v >= 0 else SOL_DAILY_EMERALDS


def sol_can_spend(amount):
    if not reserve_allows(amount, "Soliteris"):
        return False
    if sol_spent_today() + amount > sol_daily_limit():
        if state.get("sol_cap_day") != game_day():
            state["sol_cap_day"] = game_day()
            log.info("Soliteris: šiandien jau išleista %d smaragdų – pasiektas paros saugiklis (%d).",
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
    ng_wait = parse_timer(st["timer"])
    if not ng_wait:
        return True  # nemokamas žaidimas jau laukia – nemokamų traukimų laukti nebėra kada
    free_wait = parse_timer(deck.get("timer")) or SOL_FREE_DRAW_MIN * 60
    free_possible = 0 if ng_wait < free_wait else 1 + int((ng_wait - free_wait) // (SOL_FREE_DRAW_MIN * 60))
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
            ("JS paspaudimas", lambda: click(page, ".buy-extra-pack")),
            ("paspausta tuščia kaladė", lambda: page.click(".solitaire-draw-card-regular", timeout=3000))]
    for name, act in ways:
        try:
            act()
        except Exception:
            continue
        for _ in range(8):
            nap(0.4)
            packs = page.evaluate(SOL_PACKS_JS)
            if packs:
                log.info("Soliteris: papildomų kortų pasirinkimas atidarytas (%s).", name)
                return packs
    if quiet:
        return []
    path = save_debug_html(page, "soliteris-paketai")
    log.info("Soliteris: papildomų kortų pasirinkimo atidaryti nepavyko%s.", f" – išsaugota {path.name}" if path else "")
    return []


def sol_buy_pack(page, st, pk, why):
    """Paspaudžia paketo „Pirkti“ ir patikrina, kad kortų kaladėje padaugėjo."""
    before = (st["deck"] or {}).get("left", 0)
    log.info("Soliteris: perku %d kortų už %d smaragd. (%s).", pk["cards"], pk["price"], why)
    click(page, f'[data-ap-pack="{pk["i"]}"]')
    nap(2)
    for _ in range(2):
        left = (page.evaluate(SOL_STATE_JS)["deck"] or {}).get("left", 0)
        if left > before:
            sol_spend(pk["price"])
            count("sol_packs")
            return pk["price"], "nupirkta"
        if page.evaluate(CARD_CONFIRM_JS):  # patvirtinimas be smaragdų / deimantų ženklo
            click(page, "[data-ap-confirm]")
            nap(2)
    state.pop("sol_commit", None)
    save_state()
    log.warning("Soliteris: papildomų kortų nupirkti nepavyko (kortų nepadaugėjo) – stabdoma.")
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
                log.info("Soliteris: pasirinkime yra ir „%s“ – nepirksiu (ne už smaragdus arba be mygtuko).", x["text"])
        if probe and not real:
            page.keyboard.press("Escape")
            return 0, "nera"
        if real:
            log.info("Soliteris: siūloma papildomų kortų: %s.",
                     ", ".join(f"{x['cards']} už {x['price']} smaragd." for x in real))
        packs = real or SOL_PACKS_DEFAULT
    # anksčiau nuspręsta pirkti abu paketus – antrasis perkamas nebesvarstant
    commit = state.get("sol_commit")
    if commit and (commit.get("zone") != st.get("zoneName") or time.time() - commit.get("ts", 0) > 6 * 3600):
        commit = None
        state.pop("sol_commit", None)
        save_state()
    if commit and prof["packs"] == "pirkti":
        second = next((x for x in real if x["cards"] == commit["cards"]), None)
        state.pop("sol_commit", None)
        save_state()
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
            log.info("Soliteris: papildomų kortų pirkti neverta (riba %d smaragd. už dovaną): %s.",
                     prof["gift_value"], summary)
            page.keyboard.press("Escape")
            return 0, "neverta"
        if not real:
            log.info("Soliteris: pirkti būtų verta (%s), bet pasirinkimo atidaryti nepavyko.", summary)
            return 0, "nepavyko"
        if good:
            pk = min(good, key=lambda x: x["per_gift"])
            if pk.get("combo"):
                big, small = pk["combo"]
                state["sol_commit"] = {"cards": small["cards"], "zone": st.get("zoneName"), "ts": time.time(),
                                       "why": f"{pk['cards']} k. už {pk['price']}, ~{pk['per_gift']:.0f} smaragd. už dovaną"}
                save_state()
                return sol_buy_pack(page, st, big, f"pirmas iš dviejų – paskui dar {small['cards']} už {small['price']}; {summary}")
            return sol_buy_pack(page, st, pk, summary)
    if state.get("sol_alerted") != key:
        state["sol_alerted"] = key
        save_state()
        msg = (f"Soliteris: kaladė baigėsi, dovanų nesurinkta {sol_unreached(cols)} – spręsk pati. "
               f"Papildomos kortos: {summary}.")
        log.warning(msg)
        notify("🃏 " + msg, ping=True)
    return 0, "pranesta"


def solitaire_task(page, path):
    """
    Soliteris. Ima kortas nuo stalo (perrenka visas ėjimų sekas: dovanos, tada ilgiausia grandinė), tada traukia iš
    kaladės pagal profilį (komanda „soliteris“). Kaladei baigusis, kol dovanos nesurinktos, praneša arba perka
    papildomų kortų (jei verta). Naują žaidimą pradeda tik nemokamai ir tik kai visos dovanos pasiektos.
    Deimantų niekada neleidžia: džokerio ir mokamo „Naujas žaidimas“ nespaudžia; moka tik smaragdais.
    """
    prof = sol_profile()
    open_page(page, path, quiet=True)
    if not wait_for(page, ".solitaire-table-cards-wrapper, .solitaire-new-game-wrapper", timeout=15):
        log.info("Soliterio lenta nepasirodė – bandysiu po valandos.")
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
            log.info("Soliteris: %s → %s | ant stalo %d (dovanų liko %d), kaladėje %d%s", head or "toliau",
                     ", ".join(chain) or "ėjimų nėra", sum(len(c) for c in cur["cols"]), sol_unreached(cur["cols"]),
                     (cur["deck"] or {}).get("left", 0), extra)
        chain = []
        head = ""

    for _ in range(SOL_MAX_STEPS):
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
            click(page, "[data-ap-target]")
            after = sol_wait_change(page, lambda a: ((a["drawn"] or {}).get("rank") == card["rank"]
                                    and sum(len(x) for x in a["cols"]) < on_table)
                                    or sol_zone_switched(st, a), path)
            if after is None:
                log.warning("Soliteris: korta nepaimta (gal kitaip išdėstyta?) – stabdoma.")
                return 3600
            if sol_zone_switched(st, after):
                # paimta paskutinė zonos dovana – zona baigta, žaidimas iškart išdalijo naują lentą kitoje zonoje
                taken += 1
                count("sol_cards", quiet=True)
                if card["gift"]:
                    gifts += 1
                    count("sol_gifts")
                chain.append(sol_rank(card["rank"]) + (" (paimta dovana!)" if card["gift"] else ""))
                flush()
                log.info("Soliteris: zona „%s“ baigta! Nauja zona „%s“ %s – nauja lenta.",
                         st["zoneName"] or "?", after["zoneName"], after["zone"])
                notify(f"🃏 Soliteris: zona „{st['zoneName'] or '?'}“ baigta, pradėta „{after['zoneName']}“.")
                head = "naujas žaidimas (nauja zona)"
                # nauja lenta dalijama su animacija (jos metu kaladė nereaguoja) – perkraunama ir laukiama, kol nusistovės
                nap(3)
                page.goto(BASE_URL + path, wait_until="domcontentloaded")
                wait_for(page, ".solitaire-table-cards-wrapper", timeout=15)
                close_deal_popup(page)
                sol_wait_dealt(page)
                random_delay()
                continue
            taken += 1
            count("sol_cards", quiet=True)
            label = sol_rank(card["rank"])
            rest = after["cols"][c] if c < len(after["cols"]) else []
            if card["gift"]:  # paimta dovanos korta – dovana gauta
                gifts += 1
                label += " (paimta dovana!)"
                count("sol_gifts")
            elif rest and rest[-1]["gift"]:
                label += " (atidengta dovana)"
            chain.append(label)
            random_delay()
            continue
        if on_table and gifts_left and deck.get("left", 0) > 0:
            price = deck.get("price")
            paid_ok = (prof["draws"] == "smaragdai" and price and deck.get("emeralds")
                       and price <= SOL_DRAW_MAX_PRICE and sol_paid_draw_needed(st) and sol_can_spend(price))
            if price == 0 or paid_ok:
                flush()
                click(page, ".solitaire-draw-card-regular")
                after = sol_wait_change(page, lambda a: (a["deck"] or {}).get("left", 0) < deck["left"], path)
                if after is None:  # dar vienas bandymas – po perkrovimo lenta jau tikrai ramioje būsenoje
                    sol_wait_dealt(page)
                    click(page, ".solitaire-draw-card-regular")
                    after = sol_wait_change(page, lambda a: (a["deck"] or {}).get("left", 0) < deck["left"], path)
                if after is None:
                    log.warning("Soliteris: kortos iš kaladės ištraukti nepavyko – stabdoma.")
                    return 3600
                draws += 1
                count("sol_draws", quiet=True)
                if price:
                    spent += price
                    sol_spend(price)
                head = f"ištraukta {sol_rank((after['drawn'] or {}).get('rank'))} ({f'už {price} smaragd.' if price else 'nemokamai'})"
                random_delay()
                continue
            flush()
            if price and prof["draws"] == "smaragdai" and not sol_paid_draw_needed(st):
                log.info("Soliteris: likusias %d kortas spėsiu ištraukti nemokamai iki naujo žaidimo – nepirksiu.",
                         deck.get("left", 0))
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
            log.info("Soliteris: kortų nebėra, papildomų nupirkti nebegalima – žaidimas baigtas.")
            stuck_ok = True
            continue
        # Naujas žaidimas – tik nemokamas ir kai: visos dovanos pasiektos, stalas tuščias arba kaladė baigėsi,
        # o papildomų kortų pirkti neverta (ar nepavyksta).
        ng = st["newGame"] or {}
        if ((not on_table or not gifts_left or stuck_ok) and ng and not ng.get("paid")
                and (ng.get("freeText") or not parse_timer(st["timer"]))):
            if new_game_tried:
                break  # tik vienas bandymas per kartą
            new_game_tried = True
            flush()
            why = "visos dovanos surinktos" if not gifts_left or not on_table else "kaladė baigėsi, pirkti neverta"
            log.info("Soliteris: %s – pradedamas nemokamas naujas žaidimas („%s“).", why, ng.get("text"))
            old_key = sol_board_key(cols)
            click(page, "[data-ap-newgame]")
            started = confirmed = False
            for _ in range(16):  # iki 8 s: patvirtinimas („Ar tikrai…?“ → Ok) ir naujos lentos laukimas
                nap(0.5)
                if not confirmed and page.evaluate(SOL_NEWGAME_CONFIRM_JS):
                    confirmed = True
                    click(page, "[data-ap-confirm]")
                    nap(1)
                    if page.evaluate(SOL_NEWGAME_CONFIRM_JS):  # langas neužsidarė – tikras pelės paspaudimas
                        try:
                            page.click("[data-ap-confirm]", timeout=2000)
                        except PlaywrightError:
                            pass
                    log.info("Soliteris: patvirtinta „Ar tikrai nori pradėti naują žaidimą?“ – Ok.")
                if sol_board_key(page.evaluate(SOL_STATE_JS)["cols"]) != old_key:
                    started = True
                    break
            if started:
                # nauja lenta išdalijama su animacija – laukiama, kol kortų skaičius nusistovės (iki 10 s)
                old_left, old_n, same = deck.get("left", 0), on_table, 0
                prev = None
                for _ in range(24):
                    nap(0.5)
                    cur = page.evaluate(SOL_STATE_JS)
                    now = (sum(len(c) for c in cur["cols"]), (cur["deck"] or {}).get("left", 0))
                    same = same + 1 if now == prev else 0
                    prev = now
                    if now[0] > 0 and (now[1] != old_left or now[0] > old_n) and same >= 3:
                        break  # 1,5 s niekas nesikeičia – lenta išdalyta
            if not started:
                log.warning("Soliteris: naujas žaidimas neprasidėjo%s – stabdoma.",
                            "" if confirmed else " (patvirtinimo lango nerasta)")
                break
            state.pop("sol_commit", None)
            count("sol_games")
            stuck_ok = False
            head = "naujas žaidimas"
            continue
        break
    flush()
    st = page.evaluate(SOL_STATE_JS)
    deck = st["deck"] or {}
    left_cards = sum(len(c) for c in st["cols"])
    left_gifts = sol_unreached(st["cols"])
    log.info("Soliteris: paimta %d kortų, ištraukta %d%s, dovanų %d | ant stalo liko %d (nesurinktų dovanų %d), kaladėje %d%s",
             taken, draws, f" (išleista {spent} smaragd.)" if spent else "", gifts, left_cards, left_gifts,
             deck.get("left", 0), f" | zona „{st['zoneName']}“ {st['zone']}" if st["zone"] else "")
    if st["zone"] and state.get("sol_zone") != st["zoneName"]:
        state["sol_zone"] = st["zoneName"]
        save_state()
    sol_watchdog(st)
    if left_cards and left_gifts:
        if deck.get("left"):
            wait = parse_timer(deck.get("timer"))
            if wait:
                log.info("Soliteris: nemokamas traukimas po %s", fmt_duration(wait))
                return wait + 20
            return SOL_FREE_DRAW_MIN * 60
        wait = parse_timer(st["timer"])
        if wait:
            log.info("Soliteris: kaladė tuščia, dovanų nesurinkta %d – nemokamas naujas žaidimas po %s",
                     left_gifts, fmt_duration(wait))
            return min(wait + COOLDOWN_BUFFER_SEC, 3600)
        log.info("Soliteris: kaladė tuščia, dovanų nesurinkta %d – tikrinsiu po valandos.", left_gifts)
        return 3600  # gal žaidėja nupirks kortų pati
    wait = parse_timer(st["timer"])
    if wait:
        log.info("Soliteris: visos dovanos surinktos, nemokamas naujas žaidimas po %s", fmt_duration(wait))
        return wait + COOLDOWN_BUFFER_SEC
    return 3600


# ----------------------------------------------------------------------------
# Mados mašina (machine.php): sukama, o iškritę skaičiai pažymimi lentoje
# ----------------------------------------------------------------------------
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


def mm_line_chance(cells, samples=3000):
    """Simuliacija: tikimybė, kad vienas sukimas užbaigs bent vieną naują liniją (stulpelyje 15 skaičių + 2 juokdariai)."""
    marked0 = {c["i"] for c in cells if c["marked"]}
    nums = {c["i"]: c["n"] for c in cells if not c["marked"]}
    done0 = sum(all(x in marked0 for x in ln) for ln in MM_LINES)
    hit = 0
    for _ in range(samples):
        marked = set(marked0)
        jokers = []
        for col in range(5):
            r = random.randrange(17)
            if r == 15:
                jokers.append(col)       # sidabrinis – tik šiame stulpelyje
            elif r == 16:
                jokers.append(None)      # auksinis – bet kur
            else:
                n = col * 15 + 1 + r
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
        nap(0.5)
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
        click(page, f'#{c["id"]}')
        ok = False
        for _ in range(8):  # iki 4 s laukiama, kol langelis pasižymės
            nap(0.5)
            if page.evaluate(MM_STATE_JS)["cells"][c["i"]]["marked"]:
                ok = True
                break
        if not ok:
            log.info("Mados mašina: langelis %s nepasižymėjo – sustojama.", c["n"] or c["id"])
            want_html()
            break
        if c["blink"] and not hits:
            jokers += 1
            log.info("Mados mašina: juokdarys – pažymėtas %s (%d eil., %d stulp.)", c["n"], c["i"] // 5 + 1, c["i"] % 5 + 1)
        else:
            log.info("Mados mašina: pažymėtas %s", c["n"])
        marked_n += 1
        count("mm_marked", quiet=True)
        random_delay()
    return marked_n, jokers


def mm_wait_ready(page, timeout=12):
    """Palaukia, kol sukimo mygtukai vėl aktyvūs (animacija ir pasirinkimai baigti)."""
    for _ in range(int(timeout / 0.5)):
        st = page.evaluate(MM_STATE_JS)
        if not any(c["active"] and not c["marked"] for c in st["cells"]) and not all(x["inactive"] for x in st["spins"]):
            return st
        nap(0.5)
    return page.evaluate(MM_STATE_JS)


def mm_spent_today():
    st = state.get("mm_spent")
    return st["n"] if isinstance(st, dict) and st.get("day") == game_day() else 0


def mm_daily_limit():
    v = state.get("mm_daily_dollars", MM_DAILY_DOLLARS)
    return v if isinstance(v, int) and v >= 0 else MM_DAILY_DOLLARS


def mm_add_spent(n):
    state["mm_spent"] = {"day": game_day(), "n": mm_spent_today() + int(n)}
    save_state()


def fashion_machine_task(page):
    """
    Mados mašina: suka (pagal nustatymą „mm“: nemokamai / + doleriai / + arenos energija), pažymi iškritusius skaičius,
    juokdariams parenka geriausią langelį linijoms. Deimantų sukimų ir mokamos naujos lentos niekada nespaudžia;
    jei deimantų sumažėtų – užduotis išjungiama ir pranešama.
    """
    mode = state.get("mm_mode", "nemokamai")
    allowed = MM_ALLOWED.get(mode, {"free"})
    open_page(page, "/machine.php", quiet=True)
    if not wait_for(page, ".act-btn-holder, #randomNumbersHolder", timeout=15):
        log.info("Mados mašinos puslapis nepasirodė – bandysiu po valandos.")
        want_html()
        return 3600
    st = page.evaluate(MM_STATE_JS)
    start_diamonds = parse_int(st["diamonds"])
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
            if not state.get("mm_cap_logged") == game_day():
                state["mm_cap_logged"] = game_day()
                log.info("Mados mašina: dienos dolerių riba (%s/%s) – mokami sukimai šiandien nespaudžiami.",
                         fmt(mm_spent_today()), fmt(mm_daily_limit()))
        unknown = [x for x in st["spins"] if x["kind"] == "unknown"]
        if unknown and not state.get("mm_unknown_seen"):
            state["mm_unknown_seen"] = True
            log.warning("Mados mašina: neatpažintas mygtukas „%s“ – nespaudžiamas.", unknown[0]["text"] or unknown[0]["onclick"])
        if not usable and mode != "energija" and not bonus_used:
            # vienas sukimas už energiją, jei labai tikėtina užbaigti liniją
            energy = [x for x in st["spins"] if x["kind"] == "energy" and not x["inactive"] and x["counter"] > 0
                      and x["onclick"] not in dead]
            if energy:
                bonus_used = True
                chance = mm_line_chance(st["cells"])
                if chance >= MM_ENERGY_CHANCE:
                    log.info("Mados mašina: tikimybė užbaigti liniją %d%% – sukama už energiją.", round(chance * 100))
                    usable = energy
                elif chance >= 0.3:
                    log.info("Mados mašina: tikimybė užbaigti liniją %d%% – per maža energijai (reikia %d%%).",
                             round(chance * 100), round(MM_ENERGY_CHANCE * 100))
        if not usable:
            break
        order = {"free": 0, "dollars": 1, "energy": 2}
        btn = min(usable, key=lambda x: order.get(x["kind"], 9))
        before = st["sig"]
        click(page, f'[data-ap-spin="{btn["i"]}"]')
        new = None
        for _ in range(24):  # iki 12 s laukiama naujų skaičių
            nap(0.5)
            new = page.evaluate(MM_STATE_JS)
            if new["sig"] != before:
                break
        if not new or new["sig"] == before:
            log.info("Mados mašina: „%s“ nieko nedavė – bandomas kitas sukimo būdas.", btn["text"] or btn["kind"])
            dead.add(btn["onclick"])
            continue
        nap(3)  # sukimo animacija
        now_d = parse_int(page.evaluate(MM_STATE_JS)["diamonds"])
        if start_diamonds is not None and now_d is not None and now_d < start_diamonds:
            mm_diamond_alarm(start_diamonds, now_d)
            return 12 * 3600
        spins += 1
        if btn["kind"] == "dollars" and btn["price"]:
            spent += btn["price"]
            mm_add_spent(btn["price"])
            count("mm_dollars", btn["price"], quiet=True)
        shown = [n for n in new["nums"] if n]
        count("mm_spins", note=f'{ {"free": "nemokamas", "dollars": "už dolerius", "energy": "už energiją"}[btn["kind"]] }: '
                               + ", ".join("sidabrinis juokdarys" if n == -1 else "auksinis juokdarys" if n == -2 else str(n)
                                           for n in shown))
        m, j = mm_resolve(page)
        marked += m
        jokers += j
        random_delay()
    # patikrinimas po perkrovimo: deimantai neturi būti sumažėję
    open_page(page, "/machine.php", quiet=True)
    m, j = mm_resolve(page, wait=4)  # po perkrovimo gal liko nepažymėtų
    marked += m
    jokers += j
    end = page.evaluate(MM_STATE_JS)
    end_d = parse_int(end["diamonds"])
    if start_diamonds is not None and end_d is not None and end_d < start_diamonds:
        mm_diamond_alarm(start_diamonds, end_d)
        return 12 * 3600
    lines_now = sum(end["lines"])
    if lines_now > lines_before:
        count("mm_lines", lines_now - lines_before)
    left = sum(1 for c in end["cells"] if not c["marked"])
    ng = end["newGame"]
    # nauja lenta – tik nemokama ir tik kai nemokami (ir, jei leista, doleriniai) sukimai išnaudoti
    spins_left = [x for x in end["spins"] if x["kind"] == "free" or (x["kind"] == "dollars" and "dollars" in allowed
                                                                      and x["counter"] > 0)]
    if ng and ng["free"] and not ng["inactive"] and not spins_left:
        old = [c["n"] for c in end["cells"]]
        log.info("Mados mašina: sukimai išnaudoti, nauja lenta nemokama – pradedama.")
        click(page, ".ng-holder a.new-game")
        changed = confirmed = False
        for _ in range(16):  # iki 8 s: galimas patvirtinimas („Ar tikrai…?“ → Ok) ir naujos lentos laukimas
            nap(0.5)
            if not confirmed and (page.evaluate(SOL_NEWGAME_CONFIRM_JS) or page.evaluate(CARD_CONFIRM_JS)):
                confirmed = True
                click(page, "[data-ap-confirm]")
            if [c["n"] for c in page.evaluate(MM_STATE_JS)["cells"]] != old:
                changed = True
                break
        if changed:
            count("mm_boards")
        else:
            log.warning("Mados mašina: nauja lenta neprasidėjo.")
    log.info("Mados mašina: sukimų %d%s, pažymėta %d (juokdarių %d), linijų %d/13, nepažymėtų langelių %d (%s).",
             spins, f" (išleista ${fmt(spent)})" if spent else "", marked, jokers, lines_now, left,
             MM_MODE_TEXT.get(mode, mode))
    # nemokami sukimai greičiausiai atsinaujina kartą per parą – grįžtama po paros pradžios (bet ne vėliau nei po 4 val.)
    return max(60, min(next_reset_ts() - time.time(), 4 * 3600))


def mm_diamond_alarm(before, after):
    """Saugiklis: jei po sukimo sumažėjo deimantų – užduotis išjungiama ir pranešama."""
    if "mados_masina" in ctl.enabled:
        ctl.enabled.remove("mados_masina")
        state["enabled"] = list(ctl.enabled)
        save_state()
    msg = (f"Mados mašina: deimantų sumažėjo ({before} → {after})! Užduotis išjungta – "
           "patikrink, kas nutiko, ir atsiųsk aplanko „klaidos“ failą.")
    log.warning(msg)
    want_html()
    notify("⚠️ " + msg, ping=True)


def parse_int(text):
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else None


def grid_event_task(page, already_open=False):
    if not GRID_EVENT_PATH:
        log.info("Langelių renginio puslapis nenustatytas (GRID_EVENT_PATH), praleidžiama.")
        return
    if not already_open:
        open_page(page, GRID_EVENT_PATH)
    if not wait_for(page, SEL_GRID_SQUARE, timeout=15):
        log.info("Langelių renginys nerastas – tikriausiai šiuo metu nevyksta.")
        return
    for _ in range(GRID_MAX_PER_ROUND):
        if page.evaluate(TRIES_JS) == 0:
            break  # bandymų neliko – jie atsistato patys
        # Saugiklis: mokama tik smaragdais ir ne daugiau nei GRID_MAX_PRICE
        price_el = page.query_selector(SEL_GRID_PRICE)
        price_cls = (price_el.get_attribute("class") or "") if price_el else ""
        price = number(page, SEL_GRID_PRICE)
        if "icon-currency-emeralds" not in price_cls.split():
            log.warning("Langelio kaina ne smaragdais (%s) – nespaudžiama.", price_cls.strip() or "kaina nerasta")
            return
        if price is None or price > GRID_MAX_PRICE:
            log.info("Langelio kaina %s smaragdų – daugiau nei leista (%d), stabdoma.", price, GRID_MAX_PRICE)
            return
        if not reserve_allows(price, "Renginio langeliai", page):
            return
        grid = page.evaluate(GRID_READ_JS, SEL_GRID_SQUARE)
        kinds = [square_kind(c) for c in grid["squares"]]
        i = choose_square(grid["cols"], kinds, tp_weights())
        if i is None:
            log.info("Visi langeliai atidaryti.")
            return
        features = tp_features(grid["cols"], kinds, i)
        press(page.query_selector_all(SEL_GRID_SQUARE)[i])
        new_kind, new_cls = "closed", []
        for _ in range(16):  # laukiama galutinės būsenos (ne animacijos „opened-now“)
            nap(0.5)
            new_cls = page.evaluate(GRID_READ_JS, SEL_GRID_SQUARE)["squares"][i]
            new_kind = square_kind(new_cls)
            if new_kind not in ("closed", "hint"):
                break
        r, c = divmod(i, grid["cols"])
        if new_kind in ("closed", "hint"):
            log.warning("Langelis (%d, %d) neatsidarė – gal baigėsi smaragdai? Stabdoma.", r + 1, c + 1)
            return
        tp_record(features, new_kind == "found")
        count("grid_emeralds", price, quiet=True)
        count("grid_opened", note=f"{r + 1} eil., {c + 1} stulp.: " +
              {"warm": "tuščia (miss)", "cold": "tuščia", "found": "DAIKTAS"}.get(new_kind, " ".join(new_cls)))
        if new_kind == "found":
            count("grid_found", note=" ".join(new_cls))
        random_delay()


FP_COSTS_JS = """() => [...document.querySelectorAll('.practice-fp-btn-js[data-amount]')]
    .map(b => parseInt(b.dataset.amount)).filter(n => n > 0)"""


CARD_INFO_JS = """li => {
    const d = li.querySelector('.btn-price_dollars');
    return {dollars: d ? parseInt(d.textContent.replace(/\\D/g, '')) || 0 : null,
            bad: !!li.querySelector('[class*="diamond"], [class*="credit"], [class*="emerald"]')};
}"""

CARD_CONFIRM_JS = """() => {
    // Patvirtinimo langelis: matomas mygtukas „Taip/Atversti/Patvirtinti/Gerai/Pirkti“, be deimantų
    const bad = '[class*="diamond"], [class*="credit"], [class*="emerald"]';
    const btn = [...document.querySelectorAll('button, a, input[type=button], input[type=submit]')]
        .filter(e => e.getClientRects().length > 0 && !e.closest('#deckContainer') && !e.closest('.packsOfCards'))
        .filter(e => /^(taip|atversti|patvirtinti|gerai|pirkti|atidaryti)/i.test((e.textContent || e.value || '').trim()))
        .find(e => !e.querySelector(bad));
    if (!btn) return null;
    btn.setAttribute('data-ap-confirm', '1');
    return (btn.textContent || btn.value || '').trim();
}"""

CARD_DECK_PRIZES_JS = """() => [...document.querySelectorAll('#luckyCardsDeckItems [data-reward]')].map(e => {
    try { const r = JSON.parse(e.getAttribute('data-reward')); return {owned: +r.owned || 0, total: +r.total || 0}; }
    catch (x) { return null; } }).filter(Boolean)"""


CARD_WON_JS = """() => {
    const li = document.querySelector('#deckContainer li.luckyCard-big.opened');
    if (!li) return null;
    const cur = [...li.querySelectorAll('.thumbnail-currency')].find(e => !e.classList.contains('hidden'));
    const amt = li.querySelector('.thumbnail-resource-amount-js');
    const amount = amt && !amt.classList.contains('hidden') ? (parseInt(amt.textContent.replace(/\\D/g, '')) || 0) : 0;
    const info = li.querySelector('.lc-award-info');
    const text = info ? info.textContent.replace(/\\s+/g, ' ').trim() : '';
    if (cur) { const m = cur.className.match(/thumbnail-currency-([a-z-]+)/); return {kind: m ? m[1] : 'kita', amount, text}; }
    const item = li.querySelector('[data-item]');
    if (item) { let name = ''; try { name = JSON.parse(item.getAttribute('data-item')).item.name; } catch (e) {}
                return {kind: 'clothes', name, amount: 1, text}; }
    const award = li.querySelector('.lc-award-img');
    if (award) { const m = award.className.match(/lc-award-([a-z-]+)/g); const k = m ? m[m.length - 1].slice(9) : 'kita';
                 return {kind: k, amount, text}; }
    return {kind: 'kita', amount, text};
}"""


def cards_decks():
    """Pasirinktos kaladės (1–20), iš kurių traukiama paeiliui. Senesnė versija leido tik vieną („cards_deck“)."""
    decks = state.get("cards_decks")
    if not isinstance(decks, list):
        decks = [state["cards_deck"]] if isinstance(state.get("cards_deck"), int) else []
    return sorted({d for d in decks if isinstance(d, int) and 1 <= d <= 20})


def set_cards_decks(decks):
    decks = sorted({int(d) for d in decks if 1 <= int(d) <= 20})
    state["cards_decks"] = decks
    if decks:
        state["cards_deck"] = decks[0]   # kad suprastų ir senesnė versija
    else:
        state.pop("cards_deck", None)
    save_state()


def cards_task(page):
    """Laimingosios kortos (išjungtos pagal nutylėjimą): atverčia kortas, tik kai jos kainuoja dolerius.
    Kai pasirinktos kelios kaladės – kiekvieną kartą imama kita (paeiliui)."""
    decks = cards_decks()
    if not decks:
        log.info("Laimingosios kortos: kaladės nepasirinktos – įrašyk „kortos <numeriai>“ arba pasirink lange.")
        return 6 * 3600
    turn = state.get("cards_turn", 0) if isinstance(state.get("cards_turn"), int) else 0
    deck = decks[turn % len(decks)]
    state["cards_turn"] = (turn + 1) % len(decks)
    save_state()
    open_page(page, "/luckycards.php")
    if not wait_for(page, f"#cardsDeck{deck}, #deckContainer", timeout=15):
        log.warning("Laimingųjų kortų puslapis neatsidarė.")
        return None
    pack = page.query_selector(f"#cardsDeck{deck}")
    if pack and pack.evaluate("e => e.getClientRects().length > 0"):
        if "locked" in (pack.get_attribute("class") or "").split():
            log.info("Kaladė %s dar užrakinta (%s) – pasirink kitą: kortos <numeriai>.", deck,
                     " ".join((text_of(page, f"#cardsDeck{deck} .locked-pack-level") or "").split()))
            return 60 if len(decks) > 1 else 12 * 3600   # kelios kaladės – netrukus bandoma kita
        press(pack)
        random_delay()
    elif not page.query_selector(f"#deckContainer.deck-lucky-cards-{deck}"):
        log.warning("Kaladė %s nerasta.", deck)
        return None
    cards = []
    for _ in range(20):
        cards = visible_elements(page, "#deckContainer li.luckyCard-big")
        if cards:
            break
        nap(0.5)
    if not cards:
        log.warning("Kortų nerasta.")
        return None
    prizes = page.evaluate(CARD_DECK_PRIZES_JS)
    if prizes:
        missing = sum(1 for r in prizes if r["total"] and r["owned"] < r["total"])
        log.info("Kaladė %s – prizų: %d, iš jų dar nesurinktų: %d.", deck, len(prizes), missing)
    infos = [c.evaluate(CARD_INFO_JS) for c in cards]
    # Saugiklis: tik kortos, kurių kaina – doleriai (ne deimantai)
    payable = [i for i, info in enumerate(infos) if info["dollars"] is not None and not info["bad"]]
    if not payable:
        # pagal žurnalus kortos už dolerius atsiranda tik naktį (~00–06 val.) – dieną netikrinama
        now = datetime.now()
        if now.hour < CARDS_NIGHT_END:
            wait = TASK_INTERVAL_MIN["kortos"] * 60
        else:
            wait = (datetime.combine(now.date() + timedelta(days=1), datetime.min.time())
                    + timedelta(minutes=20) - now).total_seconds()
        log.info("Kortos dabar kainuoja deimantus – patikrinsiu %s.", when(time.time() + wait))
        return wait
    played = 0
    while True:
        i = random.choice(payable)  # kas po kuria korta – nematyti, todėl renkamasi atsitiktinai
        price = infos[i]["dollars"]
        press(cards[i])
        nap(1.5)
        if page.evaluate(CARD_CONFIRM_JS):
            click(page, "[data-ap-confirm='1']")
        won = None
        for _ in range(16):  # laukiama, kol korta atsivers
            nap(0.5)
            won = page.evaluate(CARD_WON_JS)
            if won:
                break
        if not won:
            log.warning("Korta neatsivertė – gal reikia patvirtinimo, kurio neatpažinau?")
            return None
        played += 1
        count("cards_opened", quiet=True)
        count("cards_dollars", price, quiet=True)
        if won["kind"] == "dollars":
            count_earnings(f"Laimingoji korta (kaina {fmt(price)} dol.)", {"earn_dollars": won["amount"]}, src="cards")
        elif won["kind"] in SEASON_KINDS:
            count_earnings(f"Laimingoji korta (kaina {fmt(price)} dol.)",
                           {SEASON_KINDS[won["kind"]]: won["amount"]}, src="cards")
        elif won["kind"] == "clothes":
            count("cards_items", note=won["name"] or "drabužis")
        elif won["kind"] == "bp-energy":
            count("cards_bp_energy", won["amount"] or 1, quiet=True)
            log.info("Laimingoji korta: BP energija.")
        else:
            log.info("Laimingoji korta: %s", won["text"] or won["kind"] or "prizas")
        nap(3)  # kitų kortų atvertimo animacija
        if played >= CARDS_MAX_PER_VISIT:
            break
        # „Iš naujo“ – kortos vėl užverčiamos (spaudžiama tik be kainos)
        refresh = page.query_selector("#deck-refresh-button")
        if not refresh or "btn-disabled" in (refresh.get_attribute("class") or "") or \
                refresh.evaluate("e => !!e.querySelector('[class*=\"price\"], [class*=\"diamond\"], [class*=\"credit\"]')"):
            break
        press(refresh)
        cards = []
        for _ in range(16):
            nap(0.5)
            cards = [c for c in visible_elements(page, "#deckContainer li.luckyCard-big")
                     if "opened" not in (c.get_attribute("class") or "") and "lost" not in (c.get_attribute("class") or "")]
            if cards:
                break
        if not cards:
            break
        infos = [c.evaluate(CARD_INFO_JS) for c in cards]
        payable = [k for k, info in enumerate(infos) if info["dollars"] is not None and not info["bad"]]
        if not payable:
            log.info("Kortos vėl kainuoja deimantus – kol kas užtenka.")
            break
        random_delay()
    log.info("Laimingųjų kortų atversta: %d.", played)
    return None


def strip_accents(text):
    return text.translate(str.maketrans("ąčęėįšųūž", "aceeisuuz"))


def fp_mode_text():
    if state.get("fp_mode") == "asim":
        names = ", ".join(FP_STAT_NAMES.get(x, x) for x in state.get("fp_stats", FP_ASYM_DEFAULT))
        return f"asimetriškai – tik į: {names}"
    return "simetriškai – „Išleisk viską“"


FP_PRACTICE_JS = """() => {
    // „Lavintis už“ mygtukai (balti, mokama tik mados taškais). Purpuriniai su „buy-fp-for-dollars“ – nespaudžiami.
    const total = parseInt(((document.querySelector('.total-fp-amount-js') || {}).textContent || '').replace(/[^\\d]/g, '')) || 0;
    const out = {total, stats: {}};
    document.querySelectorAll('button.practice-fp-btn-js[data-popularity-type]').forEach(b => {
        const type = b.dataset.popularityType;
        const safe = !b.classList.contains('buy-fp-for-dollars') && !b.classList.contains('notify-dollars')
                     && !!b.querySelector('.btn-price_fpoint') && !b.querySelector('[class*="diamond"], [class*="credit"], [class*="dollar"]');
        const val = document.querySelector('#stat_' + type + '_all');
        if (!out.stats[type] || safe) {
            if (safe) b.setAttribute('data-ap-practice', type);
            out.stats[type] = {cost: parseInt(b.dataset.amount) || 0, safe,
                               value: val ? parseInt(val.textContent) || 0 : 0};
        }
    });
    return out;
}"""


def fp_spend_asym(page, chosen):
    """Kelia tik pasirinktus status: kaskart pigiausią iš jų (lygiu atveju – žemesnį), kol užtenka mados taškų."""
    ups = {}
    spent = 0
    info = page.evaluate(FP_PRACTICE_JS)
    for _ in range(FP_MAX_CLICKS):
        opts = [(v["cost"], v["value"], k) for k, v in info["stats"].items()
                if k in chosen and v["safe"] and v["cost"] > 0]
        if not opts:
            log.warning("Mados taškai: pasirinktų statų mygtukų nerasta (%s).", ", ".join(chosen))
            break
        cost, _, stat = min(opts)
        if info["total"] < cost:
            break
        before = info
        click(page, f'button[data-ap-practice="{stat}"]')
        for _ in range(10):
            nap(0.5)
            info = page.evaluate(FP_PRACTICE_JS)
            if info["total"] < before["total"]:
                break
        if info["total"] >= before["total"]:
            log.warning("Mados taškai: „%s“ patobulinti nepavyko – stabdoma.", FP_STAT_NAMES.get(stat, stat))
            break
        spent += before["total"] - info["total"]
        ups[stat] = ups.get(stat, 0) + 1
        random_delay()
    if ups:
        log.info("Mados taškai: %s", ", ".join(f"{FP_STAT_NAMES.get(k, k)} +{n}" for k, n in ups.items()))
        count("fp_spent", spent)
    costs = [v["cost"] for k, v in info["stats"].items() if k in chosen and v["cost"] > 0]
    if costs:
        state["fp_min_cost"] = min(costs)
        save_state()
        log.info("Kitas patobulinimas kainuos %s mados taškų (turima %s).", fmt(min(costs)), fmt(info["total"]))
    header["fp"] = info["total"]
    return None


# ----------------------------------------------------------------------------
# Populiarumo priedai: kiekvienam iš 6 statų (elegancija, kūrybiškumas, ...) – +15 % 4 val. (perkamas už 3420 $),
# +15 % 8 val. ir +30 % 8 val. (perkami tik už DEIMANTUS – robotas jų niekada neperka, tik naudoja turimus).
# Kiekvienam statui, kuriam priedas nebeveikia, panaudojamas turimas (stipriausias / ilgiausias pirmiausia),
# paliekant rezervą kiekvienos rūšies. Jei įjungta („priedai pirkti on“) ir turimų neliko – nuperkamas 4 val.
# priedas už dolerius, jei po pirkimo liks bent doleriu rezervas. Arenos pergalės su priedais / be jų skaičiuojamos
# atskirai – komanda „priedai“ parodo, ar jie iš tikro padeda.
# ----------------------------------------------------------------------------
BOOST_RESERVE = {"30_8": 2, "15_8": 2, "15_4": 0}   # kiek kiekvienos rūšies (kiekvienam statui) palikti nepanaudotų
BOOST_ORDER = ("30_8", "15_8", "15_4")              # kurie naudojami pirmiausia
BOOST_DOLLAR_MAX_PRICE = 5000                        # 4 val. priedas – ne brangiau nei tiek dolerių
BOOST_DOLLAR_RESERVE = 1_000_000                     # pirkti tik jei po pirkimo liks bent tiek dolerių
BOOST_STATS = {"style": "Elegancija", "creativity": "Kūrybiškumas", "devotion": "Pasitikėjimas",
               "beauty": "Gracija", "generosity": "Malonė", "loyalty": "Ištikimybė"}
BOOSTERS_JS = """() => {
    const out = [];
    document.querySelectorAll('.boosters-popup ul.vip-shop-boosters').forEach(ul => {
        const stat = (ul.className.match(/decor-img-(\\w+)/) || [])[1];
        ul.querySelectorAll('li').forEach(li => {
            const use = li.querySelector('button[onclick^="usePopularityBooster"]');
            const buy = li.querySelector('button[onclick^="buyPopularityBooster"]');
            const bonus = parseInt(((li.querySelector('.vip-shop-boosters_bonus') || {}).textContent || '').replace(/\\D/g, '')) || 0;
            const hours = parseInt(((li.querySelector('.vip-shop-card_duration') || {}).textContent || '').replace(/\\D/g, '')) || 0;
            if (!use) return;
            out.push({stat, bonus, hours, id: use.dataset.itemId, avail: use.dataset.isConsumingAvailable === '1',
                      owned: parseInt(((use.querySelector('.claim-rewards-indicator') || {}).textContent || '0').replace(/\\D/g, '')) || 0,
                      buyCur: buy ? (buy.classList.contains('btn-dollars') && buy.dataset.currency === '1' ? 'dollars'
                                     : buy.classList.contains('btn-diamonds') ? 'diamonds' : '?') : null,
                      price: buy ? parseInt(buy.dataset.price) || 0 : 0, confirm: buy ? buy.dataset.showConfirm === '1' : null});
        });
    });
    return out;
}"""
BOOST_ACTIVE_JS = """() => { const o = {}; document.querySelectorAll('.stat-vallue[class*="-booster-value-js"]').forEach(e => {
    const s = (e.className.match(/stat-(\\w+)-booster-value-js/) || [])[1]; if (s) o[s] = parseInt(e.textContent) || 0; });
    return o; }"""


def boost_settings():
    st = state.get("boost") if isinstance(state.get("boost"), dict) else {}
    reserve = dict(BOOST_RESERVE, **{k: v for k, v in (st.get("reserve") or {}).items()
                                     if k in BOOST_RESERVE and isinstance(v, int) and v >= 0})
    return {"reserve": reserve, "buy": bool(st.get("buy", False)),
            "dollar_reserve": st.get("dollar_reserve", BOOST_DOLLAR_RESERVE)}


def boost_active_now():
    """Ar dabar veikia bent vienas priedas (pagal robotui žinomus galiojimo laikus)."""
    until = state.get("boost_until") if isinstance(state.get("boost_until"), dict) else {}
    return any(v > time.time() for v in until.values())


def boost_kind(b):
    return f"{b['bonus']}_{b['hours']}"


def header_dollars(page):
    try:
        return page.evaluate("() => parseInt(String(LadyHeader.getLadyStat('dollars')).replace(/\\D/g, '')) || 0")
    except PlaywrightError:
        return 0


def boost_use(page, b):
    """Panaudoja turimą priedą (POST items.php useItem). Grąžina galiojimo sekundes arba None."""
    btn = page.query_selector(f'.boosters-popup button[onclick^="usePopularityBooster"][data-item-id="{b["id"]}"]')
    if not btn:
        return None
    try:
        with page.expect_response(lambda r: "items.php" in r.url and r.request.method == "POST", timeout=12000) as ri:
            press(btn)
        data = ri.value.json()
    except (PlaywrightError, ValueError) as e:
        log.info("Priedai: atsakymo negauta (%s).", short_error(e))
        return None
    if data.get("status") != 1:
        log.info("Priedai: %s – nepanaudota (%s).", BOOST_STATS.get(b["stat"], b["stat"]), data.get("message"))
        return None
    act = next((a for a in data.get("active_boosters") or [] if str(a.get("item_id")) == str(b["id"])), None)
    return int((act or {}).get("time") or b["hours"] * 3600)


def boost_buy_dollars(page, b, settings):
    """Nuperka 4 val. priedą už dolerius – tik jei kaina doleriais, ne didesnė už ribą ir lieka doleriu rezervas."""
    if b["buyCur"] != "dollars" or not 0 < b["price"] <= BOOST_DOLLAR_MAX_PRICE or b["confirm"]:
        return False
    if header_dollars(page) - b["price"] < settings["dollar_reserve"]:
        return False
    btn = page.query_selector(f'.boosters-popup button[onclick^="buyPopularityBooster"].btn-dollars[data-price="{b["price"]}"]'
                              f'[onclick*=", {b["id"]})"]')
    if not btn or btn.query_selector('[class*="diamond"], [class*="credit"]'):
        return False
    try:
        with page.expect_response(lambda r: "items.php" in r.url and r.request.method == "POST", timeout=12000) as ri:
            press(btn)
        data = ri.value.json()
    except (PlaywrightError, ValueError) as e:
        log.info("Priedai: pirkimo atsakymo negauta (%s).", short_error(e))
        return False
    if data.get("status") != 1:
        log.info("Priedai: nupirkti nepavyko (%s).", data.get("message"))
        return False
    count("boost_bought", note=f"{BOOST_STATS.get(b['stat'], b['stat'])} +{b['bonus']}% {b['hours']} val.")
    count("boost_dollars", b["price"], quiet=True)
    return True


def boosters_task(page):
    """Kiekvienam statui be veikiančio priedo panaudoja turimą (rezervą paliekant). Grąžina, po kiek sekundžių grįžti."""
    settings = boost_settings()
    open_page(page, "/welcome.php", quiet=True)
    if not wait_for(page, SEL_FP_OPEN, timeout=15):
        log.warning("Priedai: populiarumo mygtukas nerastas.")
        return 3600
    click(page, SEL_FP_OPEN)
    nap(2)
    active = page.evaluate(BOOST_ACTIVE_JS)
    btn = page.query_selector(".boosters-btn")
    if not btn:
        log.warning("Priedai: mygtuko „Populiarumo priedai“ nerasta.")
        want_html()
        return 3600
    press(btn)
    if not wait_for(page, ".boosters-popup button[onclick^='usePopularityBooster']", timeout=10):
        log.warning("Priedai: priedų sąrašas neatsidarė.")
        want_html()
        return 3600
    nap(1)
    until = state.get("boost_until") if isinstance(state.get("boost_until"), dict) else {}
    boosters = page.evaluate(BOOSTERS_JS)
    used = []
    for stat, name in BOOST_STATS.items():
        if active.get(stat, 0) > 0:
            if until.get(stat, 0) < time.time():
                until[stat] = time.time() + 3600  # veikia, bet nežinoma iki kada – patikrinti po valandos
            continue
        mine = {boost_kind(b): b for b in boosters if b["stat"] == stat}
        pick = next((mine[k] for k in BOOST_ORDER if k in mine and mine[k]["avail"]
                     and mine[k]["owned"] > settings["reserve"].get(k, 0)), None)
        if not pick and settings["buy"] and "15_4" in mine and boost_buy_dollars(page, mine["15_4"], settings):
            nap(1.5)
            boosters = page.evaluate(BOOSTERS_JS)
            pick = next((b for b in boosters if b["stat"] == stat and boost_kind(b) == "15_4" and b["owned"] > 0), None)
        if not pick:
            continue
        sec = boost_use(page, pick)
        if not sec:
            continue
        until[stat] = time.time() + sec
        used.append(f"{name} +{pick['bonus']}% {pick['hours']} val. (liko {pick['owned'] - 1})")
        count("boost_used", quiet=True)
        nap(1)
        random_delay()
    state["boost_until"] = until
    save_state()
    if used:
        log.info("Priedai panaudoti: %s.", "; ".join(used))
    left = sum(b["owned"] for b in page.evaluate(BOOSTERS_JS))
    if not used and left == 0:
        log.info("Priedai: turimų nebeliko.")
    page.keyboard.press("Escape")
    soon = [v - time.time() for v in until.values() if v > time.time()]
    return max(300, min(soon) + 60) if soon else 4 * 3600


def boost_report():
    b = (stats.get("total") or {})
    s = boost_settings()
    lines = [f"Populiarumo priedai: palikti rezervą {s['reserve']['30_8']} (+30% 8 val.), {s['reserve']['15_8']} (+15% 8 val.), "
             f"{s['reserve']['15_4']} (+15% 4 val.) kiekvienam statui; pirkti už dolerius: "
             f"{'taip' if s['buy'] else 'ne'} (doleriu rezervas {fmt(s['dollar_reserve'])}). Deimantinių – niekada.",
             f"Panaudota: {fmt(b.get('boost_used', 0))}, nupirkta: {fmt(b.get('boost_bought', 0))} "
             f"({fmt(b.get('boost_dollars', 0))} $)."]
    for tag, w, n in (("su priedais", "arena_boost_wins", "arena_boost"), ("be priedų", "arena_noboost_wins", "arena_noboost")):
        if b.get(n):
            lines.append(f"Arena {tag}: {fmt(b.get(w, 0))}/{fmt(b[n])} pergalių ({b.get(w, 0) / b[n]:.0%}).")
    lines += ["    priedai rezervas 30 2 / priedai rezervas 15_8 2 / priedai rezervas 4 0 – kiek palikti",
              "    priedai pirkti on|off – pirkti 4 val. priedus už dolerius, kai turimų nelieka",
              "    priedai doleriai 1000000 – kiek dolerių visada palikti"]
    return "\n".join(lines)


def boost_quest(page):
    """Dienos užduotis „Panaudok populiarumo priedą“: tiesiog paleidžiama priedų užduotis."""
    before = (stats.get("total") or {}).get("boost_used", 0)
    w = boosters_task(page)
    schedule["priedai"] = time.time() + w
    return (stats.get("total") or {}).get("boost_used", 0) > before


def apartment_quest(page):
    """Dienos užduotis „Atsiimk pajamas iš būsto“: surenkamos pajamos ir perplanuojama „butas“ užduotis."""
    w = apartment_task(page)
    schedule["butas"] = time.time() + (w if isinstance(w, (int, float)) and w > 0 else APARTMENT_COLLECT_H * 3600)
    return True


def fashion_points_task(page):
    """
    Išleidžia mados taškus mygtuku „Išleisk viską“, bet tik kai jų užtenka bent pigiausiam
    patobulinimui (jo kainą robotas įsimena kaskart atidaręs langą).
    """
    fp = fresh_header(page, max_age=HEADER_MAX_AGE).get("fp")
    need = state.get("fp_min_cost") or FP_MIN_SPEND
    if fp is not None and fp < need:
        return None  # dar neužtenka – tyliai
    open_page(page, "/welcome.php")
    if not wait_for(page, SEL_FP_OPEN, timeout=15):
        log.warning("Mados taškų mygtukas nerastas.")
        return None
    click(page, SEL_FP_OPEN)
    for _ in range(20):
        if visible(page, SEL_FP_SPEND_ALL):
            break
        nap(0.5)
    if state.get("fp_mode") == "asim":
        nap(1)
        return fp_spend_asym(page, state.get("fp_stats") or FP_ASYM_DEFAULT)
    btn = page.query_selector(SEL_FP_SPEND_ALL)
    if not btn or not visible(page, SEL_FP_SPEND_ALL):
        log.warning("Mygtukas „Išleisk viską“ nerastas.")
        return None
    total = number(page, ".total-fp-amount-js") or fp or 0
    costs = page.evaluate(FP_COSTS_JS)
    if costs:
        state["fp_min_cost"] = min(costs)
        save_state()
        if total < min(costs):
            log.info("Mados taškų %s – pigiausias patobulinimas kainuoja %s, laukiama.", fmt(total), fmt(min(costs)))
            return None
    # Saugiklis: tik „Išleisk viską“, kaina – tik mados taškai (jokių dolerių ar deimantų)
    bad = btn.evaluate("e => /dollar/.test(e.className) || !!e.querySelector('[class*=\"diamond\"], [class*=\"credit\"], [class*=\"dollar\"]')")
    if "Išleisk" not in (btn.text_content() or "") or bad or not btn.query_selector(".btn-price_fpoint"):
        log.warning("Mygtukas „Išleisk viską“ atrodo kitaip nei tikėtasi, dėl saugumo nespaudžiama.")
        return None
    press(btn)
    nap(2)
    left = number(page, ".total-fp-amount-js")
    spent = total - left if left is not None and left < total else total
    if spent:
        count("fp_spent", spent)
    new_costs = page.evaluate(FP_COSTS_JS)
    if new_costs:
        state["fp_min_cost"] = min(new_costs)
        save_state()
        log.info("Kitas patobulinimas kainuos %s mados taškų.", fmt(min(new_costs)))
    header["fp"] = left or 0
    random_delay()
    return None


CAR_JS = r"""idx => {
    const shown = e => !!e && e.getClientRects().length > 0 && getComputedStyle(e).visibility !== 'hidden';
    const btns = [...document.querySelectorAll('[id="bonusCar"]')];
    const btn = btns[idx || 0] || null;
    const box = (btn && btn.closest('.button-bubble-box')) || document;
    const stats = box.querySelector('.car-stats');
    const timer = stats ? stats.querySelector(':scope > span') : null;
    return {button: !!btn, buttons: btns.length, ready: shown(btn), cooldown: shown(stats),
            timer: timer ? timer.textContent.trim() : '',
            label: btn ? btn.textContent.replace(/\s+/g, ' ').trim() : ''};
}"""

# Kelios mašinos: arba kiekviena turi savo „Aktyvuoti priedą“ mygtuką, arba jos perjungiamos (miniatiūros / rodyklės)
CAR_PICKERS = ['[data-car-id]', '[data-car]', '.cars-list .car', '.car-item', '.garage-car',
               '[class*="car-slide"]', '[class*="car-thumb"]', '[class*="car-select"]']
CAR_PICK_JS = r"""sels => {
    const shown = e => e.getClientRects().length > 0;
    for (const s of sels) {
        const els = [...document.querySelectorAll(s)].filter(shown);
        if (els.length > 1) return {sel: s, n: els.length};
    }
    return {sel: null, n: 0};
}"""


def car_inspect(page, idx, key):
    """Vienos mašinos priedas: aktyvuoja (jei galima ir nemokama) arba įsimena būseną. Grąžina jos įrašą."""
    now = time.time()
    info = page.evaluate(CAR_JS, idx)
    old = (state.get("cars") or {}).get(key) or {}
    if info["ready"] and CAR_AUTO_ACTIVATE:
        btn = page.query_selector_all('[id="bonusCar"]')[idx]
        label = btn.text_content() or ""
        priced = btn.evaluate("b => !!b.querySelector('[class*=price], [class*=credit], [class*=diamond], [class*=emerald]')")
        if "Aktyvuoti" in label and not priced:
            press(btn)
            for _ in range(16):  # iki 8 s: priedas aktyvuotas, jei mygtukas dingo ir atsirado laikmatis
                nap(0.5)
                after = page.evaluate(CAR_JS, idx)
                if not after["ready"] and after["cooldown"]:
                    break
            else:
                after = page.evaluate(CAR_JS, idx)
            if not after["ready"]:
                hours = int((re.search(r"(\d+)\s*h", label) or [None, 3])[1])
                left = parse_timer(after["timer"]) or 24 * 3600
                count("car_bonus")
                log.info("Mašinos %s priedas aktyvuotas (%d val.) – arena kovoja dabar, visa sutaupyta energija.", key, hours)
                if "dvikovos" in schedule:
                    schedule["dvikovos"] = now
                return {"ready": False, "ready_at": now + left, "active_until": now + hours * 3600, "activated": True}
            log.info("Mašinos %s priedo aktyvuoti nepavyko.", key)
            return {"ready": True, "since": old.get("since", now), "failed": True}
    if info["ready"]:
        return {"ready": True, "since": old.get("since", now)}
    left = parse_timer(info["timer"])
    if info["cooldown"] and left:
        return {"ready": False, "ready_at": now + left, "active_until": old.get("active_until", 0)}
    if not info["button"]:
        return {"missing": True}
    timer = page.evaluate(r"""() => { const re = /\b\d{1,2}:\d{2}:\d{2}\b/;
        const el = [...document.querySelectorAll('.cars-page span, .cars-page b, .car-stats span, [class*=car] span, [class*=car] b')]
            .find(e => e.getClientRects().length && re.test(e.textContent) && e.children.length === 0);
        return el ? el.textContent.match(re)[0] : ''; }""")
    left = parse_timer(timer)
    return {"ready": False, "unknown": True, "ready_at": (now + left) if left else None,
            "active_until": old.get("active_until", 0)}


def car_task(page):
    """
    Mašinų priedai (/cars.php): apeina VISAS mašinas ir kiekvienai, kai galima, aktyvuoja nemokamą priedą.
    Būsena saugoma kiekvienai mašinai (state["cars"]), o state["car"] – bendra santrauka (arenos energijos
    taupymui ir priminimui).
    """
    open_page(page, "/cars.php", quiet=True)
    wait_for(page, f"{SEL_CAR_BONUS}, {SEL_CAR_STATS}", timeout=15)
    now = time.time()
    n_buttons = page.evaluate(CAR_JS, 0)["buttons"]
    pick = page.evaluate(CAR_PICK_JS, CAR_PICKERS)
    results = {}
    if n_buttons > 1:
        for i in range(n_buttons):
            results[f"#{i + 1}"] = car_inspect(page, i, f"#{i + 1}")
    elif pick["n"] > 1:
        for i in range(pick["n"]):
            page.evaluate("([s, i]) => { const e = [...document.querySelectorAll(s)].filter(x => x.getClientRects().length)[i];"
                          " if (e) e.click(); }", [pick["sel"], i])
            nap(1.5)
            results[f"#{i + 1}"] = car_inspect(page, 0, f"#{i + 1}")
        if (state.get("cars_logged") or 0) != pick["n"]:
            state["cars_logged"] = pick["n"]
            log.info("Rastos %d mašinos – tikrinamos visos.", pick["n"])
            want_html()
    else:
        results["#1"] = car_inspect(page, 0, "#1")
        if page.evaluate("() => document.querySelectorAll('[class*=car]').length") > 40:
            want_html()  # gal yra daugiau mašinų, bet jų nepavyko atpažinti – išsaugoma puslapio kopija
    results = {k: v for k, v in results.items() if not v.get("missing")}
    old = state.get("car") or {}
    if not results:
        state.pop("car", None)
        state.pop("cars", None)
        save_state()
        log.info("Mašinos priedo puslapyje nerasta (gal dar nėra mašinos?) – tikrinsiu po 12 val.")
        return 12 * 3600
    state["cars"] = results
    ready = [k for k, v in results.items() if v.get("ready")]
    waits = [v["ready_at"] for v in results.values() if v.get("ready_at")]
    active = max([v.get("active_until", 0) for v in results.values()] + [0])
    if ready:
        since = min(results[k].get("since", now) for k in ready)
        state["car"] = {"ready": True, "since": since, "active_until": active}
    elif waits:
        state["car"] = {"ready": False, "ready_at": min(waits), "active_until": active}
    else:
        state["car"] = {"ready": False, "unknown": True}
    save_state()
    if ready:
        if not old.get("ready"):
            log.info("*** MAŠINOS PRIEDĄ JAU GALIMA AKTYVUOTI (%s)! Užeik į garažą (cars.php) ***", ", ".join(ready))
        else:
            log.info("*** Priminimas: mašinos priedas laukia aktyvavimo jau %s (cars.php) ***",
                     fmt_duration(now - old.get("since", now)))
        wait = CAR_READY_CHECK_MIN * 60
        before_report = next_reset_ts() - now - 5 * 60
        wait = before_report if 60 < before_report < wait else wait
        if waits:
            wait = min(wait, max(60, min(waits) - now + COOLDOWN_BUFFER_SEC))
        return wait
    if waits:
        first = min(waits)
        log.info("Mašinų priedai ilsisi – artimiausią galėsi aktyvuoti %s.", when(first))
        return max(60, first - now + COOLDOWN_BUFFER_SEC)
    return 3600


def car_state():
    """("ready", None) – galima aktyvuoti; ("cooldown", kada) – dar ilsisi; None – nežinoma."""
    car = state.get("car")
    if not car or "masina" not in ctl.enabled:
        return None
    if car.get("ready") or (car.get("ready_at") and car["ready_at"] <= time.time()):
        return "ready", None
    return ("cooldown", car["ready_at"]) if car.get("ready_at") else None


def car_reminder():
    """Eilutė dienos suvestinei: priedas paruoštas arba bus paruoštas per artimiausią parą."""
    st = car_state()
    if not st:
        return ""
    if st[0] == "ready":
        return random.choice(MSG_CAR_READY)
    at = datetime.fromtimestamp(st[1])
    if st[1] - time.time() > 24 * 3600:
        return ""
    day = "šiandien" if at.date() == datetime.now().date() else "rytoj"
    return MSG_CAR_SOON.format(day=day, at=f"{at:%H:%M}")


TASKS = {
    "dvikovos": duels_task,
    "konkursas": beauty_pageant_task,
    "prizai": bp_rewards_task,
    "augintiniai": pets_task,
    "vaikinas": boyfriend_task,
    "butas": apartment_task,
    "klubo_sou": guild_show_task,
    "ladygram": ladygram_task,
    "dienos_prizai": daily_rewards_task,
    "dienos_uzduotys": quests_task,
    "sezonas": season_task,
    "renginys": event_task,
    "mados_taskai": fashion_points_task,
    "kortos": cards_task,
    "masina": car_task,
    "mados_masina": fashion_machine_task,
    "priedai": boosters_task,
}
DEFAULT_OFF = {"sezonas", "renginys", "kortos", "mados_masina"}  # įjungiamos komanda „u“ arba --tasks
ADDED_TASKS = {"masina", "priedai"}  # naujos užduotys – įjungiamos ir tiems, kurių sąrašas jau išsaugotas
TASK_ALIASES = {"pasiekimai": "sezonas", "achievements": "sezonas", "teleportas": "renginys", "langeliai": "renginys", "soliteris": "renginys",
                "renginiai": "renginys", "bingo": "mados_masina", "mm": "mados_masina", "korteles": "kortos", "mašina": "masina", "automobilis": "masina",
                "auto": "masina"}


# ----------------------------------------------------------------------------
# Pagrindinė dalis
# ----------------------------------------------------------------------------
# Logotipas terminale: kiborgė (40×40 taškų, piešiama spalvotais pusiau užpildytais simboliais)
def show_logo():
    if not sys.stdout.isatty():
        return
    try:
        if os.name == "nt":
            os.system("")  # įjungia spalvas Windows terminale
        from autopanele_logo import logo_image
        from PIL import Image

        w = 40
        portrait = logo_image(w)
        pixels = Image.new("RGB", portrait.size, (1, 1, 1))
        pixels.paste(portrait, mask=portrait)
        data = pixels.tobytes()
        px = lambda x, y: tuple(data[(y * w + x) * 3:(y * w + x) * 3 + 3])
        rows = []
        for y in range(0, len(data) // (3 * w) - 1, 2):
            row = "  "
            for x in range(w):
                top, bottom = px(x, y), px(x, y + 1)
                if top == (1, 1, 1) and bottom == (1, 1, 1):
                    row += "\x1b[0m "
                elif top == (1, 1, 1):
                    row += "\x1b[0m\x1b[38;2;%d;%d;%dm\u2584" % bottom
                elif bottom == (1, 1, 1):
                    row += "\x1b[0m\x1b[38;2;%d;%d;%dm\u2580" % top
                else:
                    row += "\x1b[38;2;%d;%d;%dm\x1b[48;2;%d;%d;%dm\u2580" % (top + bottom)
            rows.append(row + "\x1b[0m")
        print("\n".join(rows))
        print("\x1b[1;31m" + "A U T O P A N E L Ė".center(w + 4) + "\x1b[0m\n")
    except Exception:
        pass


def setup_logging():
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%H:%M:%S"))
    file = RotatingFileHandler(HERE / "autopanele.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    file.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(console)
    log.addHandler(file)
    log.addHandler(warn_counter)
    log.setLevel(logging.INFO)


def load_credentials():
    try:
        data = json.loads(CREDENTIALS_FILE.read_text(encoding="utf-8"))
        if data.get("el_pastas") and data.get("slaptazodis"):
            if data["slaptazodis"].startswith(data["el_pastas"]):
                log.warning("Išsaugotas slaptažodis prasideda el. pašto adresu – greičiausiai įklijuota kartu. "
                            "Jei prisijungti nepavyks, ištrink %s ir įvesk iš naujo.", CREDENTIALS_FILE.name)
            return data
    except (OSError, ValueError, AttributeError):
        pass
    return None


def ask_credentials():
    print("\nAutomatiniam prisijungimui reikia superpanelės el. pašto ir slaptažodžio.")
    print("Jei nori jungtis pati naršyklės lange, tiesiog spausk Enter.")
    email = input("El. paštas: ").strip()
    if not email:
        return None
    password = getpass.getpass("Slaptažodis (rašant nesimato): ").strip("\r\n")
    if password.startswith(email):
        # pasitaiko, kai el. paštas ir slaptažodis įklijuojami kartu – rašant slaptažodis nesimato, tad nepastebima
        print("Slaptažodis prasideda el. pašto adresu – greičiausiai įklijuota kartu.")
        again = getpass.getpass("Įvesk slaptažodį dar kartą (arba Enter, jei jis tikrai toks): ").strip("\r\n")
        if again:
            password = again
    answer = input("Išsaugoti, kad nereikėtų vesti kitą kartą? (t/n) [t]: ").strip().lower()
    creds = {"el_pastas": email, "slaptazodis": password}
    if answer in ("", "t", "taip", "y", "yes"):
        write_file_safely(CREDENTIALS_FILE, json.dumps(creds, ensure_ascii=False, indent=1), private=True)
        print(f"Išsaugota faile {CREDENTIALS_FILE.name} (laikyk jį tik savo kompiuteryje).")
    return creds


def is_logged_in(page):
    page.goto(BASE_URL + "/duels.php", wait_until="domcontentloaded")
    ok = on_game_site(page) and wait_for(page, SEL_ARENA_ENERGY, timeout=10)
    if ok:
        read_header(page)
    return ok


def visible(page, selector):
    el = page.query_selector(selector)
    return el is not None and el.evaluate("e => e.getClientRects().length > 0")


def wait_until_settled(page, start_url, timeout=40):
    """
    Po „Prisijunk“ svetainė gali kelis kartus persikrauti / nukreipti. Laukiama, kol pateksime
    į žaidimą arba adresas nustos keistis; tuo metu tikrinamas ir klaidos pranešimas.
    """
    game_host = urlparse(BASE_URL).hostname
    last, stable, waited = page.url, 0.0, 0.0
    while waited < timeout:
        nap(0.5)
        waited += 0.5
        url = page.url
        if url != last:
            last, stable = url, 0.0
            continue
        stable += 0.5
        if urlparse(url).hostname == game_host and "session_expired" not in url and stable >= 1:
            break  # jau žaidime
        if url == start_url:
            try:
                if visible(page, SEL_LOGIN_ERROR) and text_of(page, SEL_LOGIN_ERROR):
                    raise LoginFailed(text_of(page, SEL_LOGIN_ERROR), wrong_password=True)
            except PlaywrightError:
                stable = 0.0  # puslapis kaip tik keičiasi
                continue
            if stable >= 6:
                break  # niekur nenukreipė – gal prisijungta be persikrovimo
        elif stable >= 3:
            break  # nukreipė kitur ir nusistovėjo
    try:
        page.wait_for_load_state("domcontentloaded", timeout=15000)
    except PlaywrightError:
        pass


def login(page, creds, headless, interactive):
    log.info("Jungiamasi per %s", LOGIN_URL)
    page.goto(LOGIN_URL, wait_until="domcontentloaded")
    nap(2)

    if not creds:
        if headless:
            notify_problem(MSG_NO_CREDS, wait=True)
            sys.exit("Neprisijungta, o prisijungimo duomenų nėra. Paleisk be --headless ir įvesk juos.")
        if interactive:
            input(f"\nPrisijunk {LOGIN_URL} naršyklės lange, tada čia paspausk Enter...")
        else:
            log.warning("Sesija baigėsi – prisijunk naršyklės lange, robotas tikrins kas minutę.")
            notify_problem(MSG_MANUAL_LOGIN)
            while not is_logged_in(page):
                nap(60)
            return
    else:
        if not visible(page, SEL_LOGIN_POPUP) and page.query_selector(SEL_LOGIN_OPEN):
            click(page, SEL_LOGIN_OPEN)
            for _ in range(20):
                if visible(page, SEL_LOGIN_POPUP):
                    break
                nap(0.5)
        if visible(page, SEL_LOGIN_POPUP):
            # Jei svetainė paskyrą jau prisimena („Tavo el. paštas yra ...“), laukelių nėra –
            # tada tiesiog spaudžiama „Prisijunk“. Kitu atveju laukeliai pildomi, jei dar tušti.
            if page.query_selector(f"{SEL_LOGIN_POPUP} .remembered"):
                log.info("Svetainė prisimena paskyrą – jungiamasi be slaptažodžio.")
            for selector, value in ((SEL_LOGIN_USER, creds["el_pastas"]), (SEL_LOGIN_PASS, creds["slaptazodis"])):
                field = page.query_selector(selector)
                if field and visible(page, selector) and not field.input_value():
                    field.fill(value)
            page.evaluate("sel => { const c = document.querySelector(sel); if (c) c.checked = true; }",
                          SEL_LOGIN_REMEMBER)  # „Prisiminti mane“ – sesija laikosi ilgiau
            start_url = page.url
            try:
                page.locator(SEL_LOGIN_SUBMIT).first.click()
            except PlaywrightError:
                pass  # puslapis persikrovė dar spaudžiant – prisijungimas jau vyksta
            wait_until_settled(page, start_url)
        else:
            log.info("Prisijungimo langelis neatsirado – galbūt jau prisijungta.")

    if not is_logged_in(page):
        raise LoginFailed("po prisijungimo žaidimo puslapis neatsidarė")
    log.info("Prisijungta.")


def site_reachable(timeout=15):
    """Ar svetainė atsako, tikrinant be roboto naršyklės. Bet koks HTTP atsakymas (net klaida) reiškia, kad veikia."""
    try:
        urllib.request.urlopen(BASE_URL, timeout=timeout).close()
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False


def ensure_session(page, creds, headless, first=False, force=False):
    """Prieš kiekvieną užduočių grupę patikrina, ar prisijungta; jei ne – prisijungia."""
    attempt = quick = 0
    while True:
        try:
            if not force and is_logged_in(page):
                return
            log.info("Neprisijungta arba sesija baigėsi." if not first else "Neprisijungta.")
            login(page, creds, headless, interactive=first)
            return
        except LoginFailed as e:
            if e.wrong_password:
                notify_problem(MSG_WRONG_PASSWORD, wait=True, err=short_error(e))
                sys.exit(f"Prisijungti nepavyko: {e}\nPataisyk arba ištrink failą {CREDENTIALS_FILE.name} "
                         "ir paleisk iš naujo.")
            log.warning("Prisijungti nepavyko: %s", e)
        except PlaywrightError as e:
            if page.is_closed():
                raise QuitRequested
            if "interrupted by another navigation" in str(e) and quick < 3:
                # svetainė pati nukreipė į kitą puslapį (pvz. welcome.php) – tai ne gedimas, bandoma iš karto
                quick += 1
                nap(3)
                continue
            log.warning("Svetainė nepasiekiama: %s", str(e).splitlines()[0])
            # Jei svetainė atsako, o naršyklė vis tiek ne, užstrigo pati naršyklė (pvz. pakibęs skirtukas) –
            # tame pačiame lange bandyti galima be galo, todėl ji paleidžiama iš naujo.
            if not first and attempt >= 1 and site_reachable():
                log.warning("Svetainė veikia, bet naršyklė nieko neatidaro – naršyklė paleidžiama iš naujo.")
                raise RelaunchRequested
        attempt += 1
        if first and attempt >= 3:
            notify_problem(MSG_LOGIN_3X, wait=True)
            sys.exit("Nepavyko prisijungti 3 kartus iš eilės. Patikrink internetą ir bandyk dar kartą.")
        wait_min = min(5 * attempt, 30)
        log.info("Bandoma dar kartą po %d min. (n – bandyti dabar)", wait_min)
        for _ in range(wait_min * 60):
            if ctl.run_all:  # komanda „n“ – nebelaukti
                break
            nap(1)


def on_dialog(d):
    """
    Naršyklės langeliai (confirm/alert) atmetami, kad netyčia nieko nenupirktų. Išimtis – „Ar tikrai išeiti iš
    puslapio?“ (beforeunload): jį atmetus naršyklė lieka tame pačiame puslapyje ir kitas puslapis neatsidaro.
    """
    if d.type == "beforeunload":
        d.accept()
        return
    log.info("Naršyklės langelis „%s“ atmestas.", d.message)
    d.dismiss()


def launch_browser(pw, profile, headless):
    browser = pw.chromium.launch_persistent_context(
        profile, headless=headless,
        # kad žaidimų animacijos ir laikmačiai veiktų ir sumažintame ar uždengtame lange
        args=["--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows",
              "--disable-renderer-backgrounding"], viewport={"width": 1280, "height": 900}, locale="lt-LT"
    )
    page = browser.pages[0] if browser.pages else browser.new_page()
    page.set_default_timeout(ELEMENT_TIMEOUT * 1000)
    # Naršyklės langeliai (confirm/alert) atmetami, kad netyčia nieko nenupirktų
    page.on("dialog", on_dialog)
    return browser, page


# Klaidos, kai puslapis persikrauna užduoties viduryje (pvz. kažkas spaudžia naršyklės lange) – bandoma netrukus vėl
TRANSIENT_ERRORS = ("interrupted by another navigation", "Execution context was destroyed", "net::ERR_ABORTED",
                    "Target page, context or browser has been closed")


def refresh_header(page):
    """Perkrauna dabartinį žaidimo puslapį ir perskaito viršų (energiją), jei esame žaidime."""
    try:
        if on_game_site(page):
            page.reload(wait_until="domcontentloaded")
            nap(1)
            read_header(page)
    except PlaywrightError:
        pass


def task_jitter():
    """Atsitiktinis vėlavimas, kad užduotys nebūtų daromos tiksliai tą pačią sekundę (TASK_JITTER_SEC)."""
    return random.uniform(*TASK_JITTER_SEC)


def plan_next(name, result):
    """Kada užduotį daryti kitą kartą: kasdienės – po 01:01, su laikmačiu – kai jis baigsis."""
    now = time.time()
    if name in DAILY_TASKS:
        return (next_reset_ts() if not is_due(name, quiet=True) else now + 30 * 60) + task_jitter()
    if isinstance(result, (int, float)) and not isinstance(result, bool):
        return now + max(60, result) + task_jitter()
    return now + TASK_INTERVAL_MIN.get(name, 30) * 60 + task_jitter()


def log_next():
    upcoming = sorted((schedule.get(n, 0), n) for n in TASKS if n in ctl.enabled)
    if upcoming:
        ts, name = upcoming[0]
        log.info("Kitas veiksmas: %s – %s (b – visas tvarkaraštis)", name, when(ts))


# ----------------------------------------------------------------------------
# „Perimti kontrolę“: robotas sustoja, žaidėjai atidaromas žaidimas naršyklės lange
# ----------------------------------------------------------------------------
TAKEOVER_IDLE_MIN = 20   # po tiek minučių neveiklumo naršyklėje robotas tęsia pats

# Kiekvienas pelės / klaviatūros judesys praneša robotui, kad žaidėja dar žaidžia (ne dažniau nei kas 5 s)
ACTIVITY_JS = """(() => { if (window.__apHooked) return; window.__apHooked = true; let t = 0;
  const f = () => { const n = Date.now(); if (n - t > 5000) { t = n; try { window.__apActive(); } catch (e) {} } };
  for (const e of ["mousemove", "mousedown", "keydown", "wheel", "touchstart", "scroll"])
    addEventListener(e, f, {capture: true, passive: true}); })()"""
_activity = {"t": 0.0, "ctx": None}


def user_dialog(d):
    """Naršyklės langelis žaidėjos kortelėje: atsakymo klausiama AutoPanelės lange (be jo naršyklė atmestų)."""
    try:
        ask = ctl.ask_dialog
        answer = ask(d.type, d.message, d.default_value) if ask else d.type in ("alert", "beforeunload")
        if isinstance(answer, str):
            d.accept(answer)
        elif answer:
            d.accept()
        else:
            d.dismiss()
    except Exception:
        pass


def take_control(page):
    """Atidaro žaidimą atskiroje kortelėje ir laukia, kol žaidėja ją uždarys, paspaus „Grąžinti robotui“
    arba TAKEOVER_IDLE_MIN min. nieko nedarys. Tada robotas tęsia nuo ten, kur sustojo."""
    if ctl.headless:  # be lango – pirma naršyklė paleidžiama su langu
        ctl.takeover_restore_headless = True
        ctl.headless = False
        log.info("Perimama kontrolė – naršyklė paleidžiama su langu.")
        raise RelaunchRequested
    restore = ctl.takeover_restore_headless
    ctl.takeover_restore_headless = False
    ctl.takeover, ctl.takeover_end = "active", False
    ctl.status = "valdai tu"
    context = page.context
    _activity["t"] = time.time()

    def touch(*_):
        _activity["t"] = time.time()

    if _activity["ctx"] is not context:  # vieną kartą kiekvienai naršyklei
        _activity["ctx"] = context
        try:
            context.expose_function("__apActive", touch)
            context.add_init_script(ACTIVITY_JS)
        except PlaywrightError:
            pass
    pages = []

    def on_page(p):
        if p not in pages:
            pages.append(p)
            p.on("dialog", user_dialog)
        touch()

    context.on("page", on_page)
    reason = "grąžinta"
    try:
        mine = context.new_page()
        on_page(mine)
        try:
            mine.goto(BASE_URL + "/", wait_until="domcontentloaded")
        except PlaywrightError:
            pass
        try:
            mine.bring_to_front()
            cdp = context.new_cdp_session(mine)
            win = cdp.send("Browser.getWindowForTarget")["windowId"]
            cdp.send("Browser.setWindowBounds", {"windowId": win, "bounds": {"windowState": "normal"}})
            cdp.detach()
        except Exception:
            pass
        log.info("Kontrolė perimta – robotas sustojo. Kai baigsi, uždaryk kortelę arba spausk „Grąžinti robotui“; "
                 "po %d min. neveiklumo robotas tęs pats.", TAKEOVER_IDLE_MIN)
        while True:
            if ctl.quit:
                raise QuitRequested
            idle = time.time() - _activity["t"]
            ctl.takeover_left = max(0, TAKEOVER_IDLE_MIN * 60 - idle)
            if ctl.takeover_end:
                break
            if all(p.is_closed() for p in pages):
                reason = "langas uždarytas"
                break
            if idle >= TAKEOVER_IDLE_MIN * 60:
                reason = f"{TAKEOVER_IDLE_MIN} min. nieko nedaryta"
                break
            mark_progress()  # kad sargas nepalaikytų roboto užstrigusiu
            try:
                page.wait_for_timeout(1000)  # kol laukiama – apdorojami naršyklės įvykiai
            except PlaywrightError:
                break  # visa naršyklė uždaryta
    finally:
        try:
            context.remove_listener("page", on_page)
        except Exception:
            pass
        for p in pages:
            try:
                if not p.is_closed():
                    p.close()
            except Exception:
                pass
        ctl.takeover, ctl.takeover_end, ctl.takeover_left = None, False, 0
    log.info("Robotas vėl dirba (%s).", reason)
    if page.is_closed() or restore:
        if restore:
            ctl.headless = True
        raise RelaunchRequested
    refresh_header(page)


def wait_until_next():
    ctl.status = "laukiama kito veiksmo"
    while not ctl.run_all and not ctl.closing:
        check_new_day()
        enabled = [n for n in TASKS if n in ctl.enabled]
        if enabled and min(schedule.get(n, 0) for n in enabled) <= time.time():
            return
        nap(1)


def diamond_guard(page, name, before):
    """Bendras saugiklis: jei po užduoties deimantų sumažėjo – užduotis išjungiama ir pranešama.
    Robotas deimantų niekada neturi leisti, todėl bet koks sumažėjimas – klaida."""
    if before is None:
        return
    try:
        after = fm_credits(page) if on_game_site(page) else None
    except PlaywrightError:
        after = None
    if after is None or after >= before:
        return
    log.warning("DEIMANTŲ SUMAŽĖJO per užduotį „%s“ (%s → %s) – užduotis išjungiama! Įjungti vėl: u.", name, before, after)
    notify_problem(MSG_TASK_FAILING, task=f"{name} (sumažėjo deimantų {before} → {after}, užduotis išjungta)", n=1)
    if name in ctl.enabled:
        ctl.enabled.remove(name)
        state["enabled"] = list(ctl.enabled)
        save_state()


def run_scheduler(page, creds, once):
    global html_wanted
    saved = state.get("next", {})
    for name in TASKS:
        schedule[name] = saved.get(name, 0)
        if name in ENERGY_TASKS.values():  # senesnė versija galėjo suplanuoti per toli
            schedule[name] = min(schedule[name], time.time() + ENERGY_MAX_WAIT_MIN * 60)
        if name in DAILY_TASKS and not is_due(name, quiet=True):
            schedule[name] = next_reset_ts() + task_jitter()
    if state.get("version") != VERSION:  # nauja versija – renginius patikrinti iš karto (sena galėjo jų nemokėti)
        state["version"] = VERSION
        if state.get("emerald_reserve") == 1500 and not state.get("reserve_500"):
            state["emerald_reserve"] = EMERALD_RESERVE   # 5.0: numatytas rezervas 1500 → 500
            log.info("Smaragdų rezervas: 1 500 → %s (nauja numatyta riba).", EMERALD_RESERVE)
        state["reserve_500"] = True
        state.pop("event_next", None)
        schedule["renginys"] = 0
        save_state()
    expired_streak = 0
    ctl.can_takeover = True
    while True:
        try:
            if ctl.run_all:
                ctl.run_all = False
                for name in ctl.enabled:
                    if is_due(name, quiet=True):
                        schedule[name] = 0
            now = time.time()
            closing = ctl.closing
            if once:
                due = [n for n in TASKS if n in ctl.enabled and is_due(n)]
            elif closing:
                due = [n for n in CLOSING_TASKS if n in ctl.enabled]
            else:
                due = [n for n in TASKS if n in ctl.enabled and schedule.get(n, 0) <= now]
            if due:
                ctl.status = "tikrinamas prisijungimas"
                # po „sesija baigėsi“ – visada tikras prisijungimas
                ensure_session(page, creds, ctl.headless, force=expired_streak > 0)
                for name in due:
                    nap(0)  # tarp užduočių patikrinamos komandos
                    ctl.status = f"vykdoma užduotis „{name}“"
                    warnings_before = warn_counter.n
                    html_wanted = False
                    failed_here = False
                    task_completed = False
                    stats_before_task = dict(session_stats)
                    credits_before = fm_credits(page) if on_game_site(page) else None
                    try:
                        result = TASKS[name](page)
                        task_completed = True
                        diamond_guard(page, name, credits_before)
                        if name in ENERGY_REWARD_TASKS:
                            refresh_header(page)  # prizai galėjo pridėti energijos – arena / BP gal reikia iškart
                        record_daily(name, result is not False)
                        schedule[name] = plan_next(name, result)
                        # nepavyko = kasdienė užduotis grąžino False arba užduotis parašė įspėjimą
                        note_task_result(name, result is False or warn_counter.n > warnings_before)
                    except PlaywrightError as e:
                        if page.is_closed():
                            raise QuitRequested
                        msg = str(e).splitlines()[0]
                        if any(t in msg for t in TRANSIENT_ERRORS):
                            # puslapis persikrovė užduoties viduryje (pvz. paspausta naršyklės lange) – ne gedimas
                            log.info("%s: puslapis persikrovė užduoties metu – bandysiu po 2 min.", name)
                            schedule[name] = time.time() + 120
                        else:
                            log.warning("%s nepavyko: %s", name, msg)
                            why = playwright_reason(e)
                            if why:
                                log.info("    (priežastis: %s)", why)
                            schedule[name] = time.time() + ERROR_RETRY_MIN * 60
                            note_task_result(name, True)
                            failed_here = True
                    except (ResetRequested, QuitRequested, SessionExpired, RelaunchRequested):
                        raise  # (TakeoverRequested – irgi ResetRequested)
                    except Exception:
                        # netikėta klaida užduotyje neturi sustabdyti viso roboto – įrašoma į žurnalą su visomis detalėmis
                        log.exception("%s: netikėta klaida – užduotis praleidžiama, bandysiu po %d min. "
                                      "(atsiųsk autopanele.log)", name, ERROR_RETRY_MIN)
                        schedule[name] = time.time() + ERROR_RETRY_MIN * 60
                        note_task_result(name, True)
                        failed_here = True
                    finally:
                        if failed_here or html_wanted or warn_counter.n > warnings_before:
                            path = save_debug_html(page, name)
                            if path:
                                log.info("Puslapis išsaugotas – jei reikia pagalbos, atsiųsk failą %s", path.name)
                        emit_task_report(name, stats_before_task, task_completed and result is not False,
                                         failed_here or warn_counter.n > warnings_before)
                        save_stats()
                        state["next"] = dict(schedule)
                        save_state()
                expired_streak = 0
                if closing:
                    log.info("Energija išnaudota – išeinama.")
                    ctl.quit = True
                    raise QuitRequested
                if once:
                    log.info("Visos užduotys patikrintos. Sutaupyta paspaudimų: šią sesiją %s, iš viso %s.",
                             fmt(saved_presses(session_stats)), fmt(saved_presses(stats["total"])))
                    return
                log_next()
            wait_until_next()
        except TakeoverRequested:
            take_control(page)
        except ResetRequested:
            ctl.run_all = True
        except SessionExpired as e:
            expired_streak += 1
            log.info("Sesija baigėsi (%s) – jungiamasi iš naujo.", e)
            if expired_streak >= 3:
                log.warning("Sesija „baigiasi“ jau %d kartus iš eilės – laukiama 5 min.", expired_streak)
                if expired_streak == 3:
                    notify_problem(MSG_SESSION_LOOP)
                nap(5 * 60)


def main():
    global BASE_URL, LOGIN_URL
    ap = argparse.ArgumentParser(description="AutoPanelė – superpanelės robotas")
    ap.add_argument("--headless", action="store_true", help="veikti be naršyklės lango (vėliau keičiama komanda h)")
    ap.add_argument("--once", action="store_true", help="vieną kartą patikrinti visas užduotis ir baigti")
    ap.add_argument("--tasks", default=None,
                    help=f"per kablelį, iš: {', '.join(TASKS)} (pagal nutylėjimą – paskutinį kartą įjungtos)")
    ap.add_argument("--profile", default=str(HERE / "browser-profile"), help="naršyklės profilio aplankas")
    ap.add_argument("--base-url", default=BASE_URL, help=argparse.SUPPRESS)  # testavimui
    ap.add_argument("--login-url", default=LOGIN_URL, help=argparse.SUPPRESS)  # testavimui
    args = ap.parse_args()

    LOGIN_URL = args.login_url
    BASE_URL = args.base_url.rstrip("/")
    if args.tasks:
        names = [TASK_ALIASES.get(n.strip(), n.strip()) for n in args.tasks.split(",") if n.strip()]
    elif state.get("enabled"):
        names = [n for n in (TASK_ALIASES.get(x, x) for x in state["enabled"]) if n in TASKS]
        # užduotys, kurių senesnė versija nežinojo, įjungiamos (bet ne tos, kurias pati išjungei)
        known = set(state.get("known_tasks") or (set(TASKS) - ADDED_TASKS))
        added = [n for n in TASKS if n not in known and n not in DEFAULT_OFF and n not in names]
        if added:
            names += added
            state["enabled"] = names
        state["known_tasks"] = list(TASKS)
        save_state()
    else:
        names = [n for n in TASKS if n not in DEFAULT_OFF]
        state["known_tasks"] = list(TASKS)
        save_state()
    names = list(dict.fromkeys(names))
    unknown = [n for n in names if n not in TASKS]
    if unknown:
        sys.exit(f"Nežinoma užduotis: {', '.join(unknown)}. Galimos: {', '.join(TASKS)}")

    show_logo()
    setup_logging()
    creds = load_credentials() or ask_credentials()
    ctl.enabled = names
    ctl.headless = args.headless and bool(creds)
    if args.headless and not creds:
        log.info("Prisijungimo duomenys neišsaugoti – naršyklė rodoma, kad galėtum prisijungti.")
    ctl.has_credentials = bool(creds)
    first_start = True

    with sync_playwright() as pw:
        try:
            while True:  # komanda h paleidžia naršyklę iš naujo
                ctl.can_takeover = False
                browser, page = launch_browser(pw, args.profile, ctl.headless)
                ctl.page = page
                try:
                    ctl.status = "jungiamasi"
                    ensure_session(page, creds, ctl.headless, first=first_start)
                    if first_start:
                        first_start = False
                        threading.Thread(target=command_listener, daemon=True).start()
                        threading.Thread(target=keep_awake_loop, daemon=True).start()
                        threading.Thread(target=stuck_watchdog, daemon=True).start()
                        log.info("AutoPanelė v%s paleista. Užduotys: %s", VERSION, ", ".join(ctl.enabled))
                        if not webhook_url():
                            log.info("Discord pranešimai neįjungti – ataskaitos į Discord nesiunčiamos. "
                                     "Įjungti: d <webhook nuoroda>")
                        elif not discord_mention():
                            log.info("Patarimas: d user <tavo Discord ID> – tada apie problemas Discord'e tave pažymės.")
                        check_new_day()
                    run_scheduler(page, creds, args.once)
                    if args.once and _drama_task_feed is not None:
                        _drama_task_feed.flush(timeout=20)
                    break  # čia patenkama tik su --once
                except RelaunchRequested:
                    ctl.relaunch = False  # ir taip paleidžiama iš naujo – antras kartas nereikalingas
                    log.info("Naršyklė paleidžiama iš naujo %s.", "be lango" if ctl.headless else "su langu")
                finally:
                    try:
                        browser.close()
                    except Exception:
                        pass
        except (QuitRequested, KeyboardInterrupt):
            log.info("Sustabdyta.")
        except Exception as e:
            log.exception("Robotas sustojo dėl klaidos")  # visa klaida – ir į autopanele.log, ne tik į ekraną
            notify_problem(MSG_CRASH, wait=True, err=short_error(e))
            raise
        finally:
            if _drama_task_feed is not None:
                try:
                    _drama_task_feed.flush(timeout=5)
                except Exception:
                    pass
            save_stats()
            if session_stats:
                print(stats_report())


if __name__ == "__main__":
    main()
