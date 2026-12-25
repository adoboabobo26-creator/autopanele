"""Run with python test_minizaidimai.py. How well the event minigames are played – pure logic, no game."""
import random
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch
from playwright.sync_api import sync_playwright
import autopanele as A
import autopanele_moduliai as MOD
from renginiai import automatas as SL, mados_masina as MM, mados_zurnalas as FM, soliteris as S


def board(*cols, gifts=()):
    return [[{"rank": r, "gift": (i, j) in gifts} for j, r in enumerate(col)] for i, col in enumerate(cols)]


class SolitaireTest(unittest.TestCase):
    def setUp(self):
        for p in (patch.object(A, "state", {}), patch.object(A, "save_state", MagicMock())):
            p.start()
            self.addCleanup(p.stop)

    def test_cards_left_are_counted_from_one_deck(self):
        cols = board([1, 1, 1], [2, 2], [13])
        odds = S.sol_odds(cols, [1, 5, 5])
        self.assertEqual(odds[1], 0)                       # all four aces are already seen
        self.assertAlmostEqual(odds[5], 2 / 43)
        self.assertAlmostEqual(odds[9], 4 / 43)
        self.assertAlmostEqual(sum(odds), 1)

    def test_more_than_four_of_a_rank_means_another_kind_of_deck(self):
        odds = S.sol_odds(board([1, 1, 1], [1, 1], []), [])
        self.assertAlmostEqual(odds[1], 1 / 13)

    def test_seen_cards_are_remembered_between_visits(self):
        S.sol_track(board([3, 4], [9]), {"empty": True})
        S.sol_note_drawn(5)
        self.assertEqual(S.sol_track(board([3], [9]), {"rank": 4}), [5, 4])      # 4 was taken from the table
        self.assertEqual(S.sol_track(board([3], [9]), {"rank": 4}), [5, 4])      # nothing counted twice
        self.assertEqual(S.sol_track(board([7, 8], [2]), {"rank": 6}), [6])      # a new game starts from zero

    def test_takes_the_card_that_leads_to_the_gift(self):
        # 6 fits both; the longer chain (7, 8) is a dead end, 5 opens the gift for the one card left in the deck
        cols = board([4, 5], [9, 8, 7], gifts={(0, 0)})
        odds = [0] + [0] * 13
        odds[3] = 1.0
        self.assertEqual(S.sol_next(cols, 6, 1, odds)[0], 0)

    def test_leaves_a_card_that_is_needed_later(self):
        # 8 is the only bridge to 9 and the gift, but a 3 still covers them: first a 2 must come, then a 7
        cols = board([10, 9, 3], [8], gifts={(0, 0)})
        odds = [0] * 14
        odds[2] = odds[7] = 0.5
        self.assertEqual(S.sol_best_seq(cols, 7), [1])         # the old way took it at once
        col, value = S.sol_next(cols, 7, 2, odds)
        self.assertIsNone(col)
        self.assertAlmostEqual(value, 0.25, places=2)

    def test_same_result_as_trying_everything(self):
        rng = random.Random(4)

        def brute(cols, top, k, odds):
            best = brute_draw(cols, k, odds)
            for i, c in enumerate(cols):
                if c and abs(c[-1]["rank"] - top) in (1, 12):
                    rest = [x[:-1] if j == i else x for j, x in enumerate(cols)]
                    best = max(best, c[-1]["gift"] + brute(rest, c[-1]["rank"], k, odds))
            return best

        def brute_draw(cols, k, odds):
            return sum(odds[r] * brute(cols, r, k - 1, odds) for r in range(1, 14)) if k else 0
        for _ in range(6):
            cols = board(*[[rng.randint(1, 13) for _ in range(2)] for _ in range(3)], gifts={(0, 0), (2, 0)})
            odds = S.sol_odds(cols, [])
            top = rng.randint(1, 13)
            self.assertAlmostEqual(S.sol_next(cols, top, 2, odds)[1], brute(cols, top, 2, odds), places=2)

    def test_todays_board_is_solved_quickly(self):
        rng = random.Random(1)
        deck = [r for r in range(1, 14)] * 4
        rng.shuffle(deck)
        cols = board(deck[:9], deck[9:18], deck[18:27], gifts={(0, 0), (1, 0)})
        start = time.monotonic()
        S.sol_next(cols, 5, 15, S.sol_odds(cols, []))
        self.assertLess(time.monotonic() - start, 2)

    def test_huge_board_falls_back_to_the_simple_choice(self):
        cols = board(*[[5, 6, 7, 8, 9, 10] for _ in range(8)], gifts={(0, 0)})
        start = time.monotonic()
        self.assertIsNotNone(S.sol_next(cols, 11, 20, S.sol_odds(cols, []))[0])
        self.assertLess(time.monotonic() - start, 5)

    def test_extra_cards_count_the_price_of_drawing_them(self):
        cols = board([5, 6], [9], [2], gifts={(0, 0)})
        offers = [{"cards": 5, "price": 15}, {"cards": 10, "price": 25}]
        rated = S.sol_rate_packs(cols, offers, [], {"draws": "smaragdai", "gift_value": 100})
        self.assertEqual([x["cost"] for x in rated], [15 + 4 * 2, 25 + 9 * 2])
        self.assertTrue(all(0 < x["exp"] <= 1 for x in rated))
        self.assertGreater(rated[1]["exp"], S.sol_rate_packs(cols, offers[:1], [], {"draws": "smaragdai", "gift_value": 100})[0]["exp"])

    def test_free_draws_are_counted_with_the_real_timer(self):
        # 4 h to the next free game, a free draw every 20 min: 12 cards at most, not 15
        st = {"deck": {"left": 14, "timer": "19:59"}, "timer": "03:59:00"}
        self.assertTrue(S.sol_paid_draw_needed(st))
        self.assertFalse(S.sol_paid_draw_needed(dict(st, deck={"left": 11, "timer": "19:59"})))


class FakeSolitaire:
    """The game as the bot sees it: one 52-card deck, 3 columns, 2 gifts under them, prices and timers."""
    def __init__(self, seed, zone=0, rows=9, stock=15, game_timer="03:00:00", free=0):
        rng = random.Random(seed)
        self.deck = [r for r in range(1, 14)] * 4
        rng.shuffle(self.deck)
        self.cols = [[{"rank": self.deck.pop(), "gift": False} for _ in range(rows)] for _ in range(3)]
        for c in rng.sample(range(3), 2):
            self.cols[c][0]["gift"] = True
        self.stock, self.deck = self.deck[:stock], self.deck[stock:]
        self.top, self.zone, self.timer, self.free = None, zone, game_timer, free
        self.spent, self.target, self.packs, self.new_games, self.clicks = 0, None, False, 0, 0
        self.asking, self.asked, self.answers = False, 0, True   # „Ar tikrai nori ištraukti naują kortą, jos nepaėmusi?“
        self.keyboard = self.goto = MagicMock()

    def evaluate(self, js, arg=None):
        if js == S.SOL_STATE_JS:
            return {"cols": [[dict(c) for c in col] for col in self.cols],
                    "drawn": {"empty": self.top is None, "joker": False, "rank": self.top},
                    "deck": {"left": len(self.stock), "price": 0 if self.free else 2, "emeralds": True, "timer": "19:59",
                             "extra": not self.stock and bool(self.deck)},
                    "newGame": {"text": "Naujas žaidimas", "paid": bool(self.timer), "freeText": not self.timer},
                    "timer": self.timer, "zone": f"{self.zone}/7", "zoneName": "Zona"}
        if js == S.SOL_DRAW_CONFIRM_JS:
            return self.asking and self.answers
        if js == S.SOL_TARGET_JS:
            self.target = arg[0]
        if js == S.SOL_PACKS_JS:
            return [dict(i=i, cards=n, price=p, ok=True, text="") for i, (n, p) in enumerate(((5, 15), (10, 25))) if n <= len(self.deck)]
        return None

    def click(self, _page, sel):
        self.clicks += 1
        if sel == "[data-ap-target]":
            card = self.cols[self.target].pop()
            assert abs(card["rank"] - self.top) in (1, 12), "not a legal move"
            self.top, self.zone = card["rank"], self.zone + card["gift"]
        elif sel == ".solitaire-draw-card-regular" and any(c and abs(c[-1]["rank"] - (self.top or -9)) in (1, 12) for c in self.cols):
            self.asking, self.asked = True, self.asked + 1       # the game asks first while a card can still be taken
        elif sel == ".solitaire-draw-card-regular" or sel == "[data-ap-confirm]":
            assert self.asking or sel != "[data-ap-confirm]", "nothing to confirm"
            self.asking = False
            self.spent += 0 if self.free else 2
            self.free = max(0, self.free - 1)
            self.top = self.stock.pop()
        elif sel.startswith("[data-ap-pack"):
            n, price = ((5, 15), (10, 25))[int(sel.split('"')[1])]
            self.spent += price
            self.stock, self.deck, self.free = self.deck[:n], self.deck[n:], 1
        elif sel == "[data-ap-newgame]":
            self.new_games += 1
            self.__init__(self.clicks, self.zone)
            self.new_games = 1
        return True


POPUP = """<div id="popup" class="react-popup"><div id="standard-popup" class="popup"><div class="popup-wrapper">
  <div class="popup-content-wrapper"><div id="popupMessage" class="popup-content">%s</div></div>
  <div id="confirm-buttons-container" class="popup-btn-wraper"><button id="yes">Ok</button><button>Atšaukti</button></div>
  <div id="inform-buttons-container" style="display:none"><button id="info">Ok</button></div></div></div></div>"""


class SolitaireQuestionTest(unittest.TestCase):
    """The game's own window (its markup and Lithuanian texts, 2026-12-25) in a real browser."""
    def test_only_the_draw_question_is_confirmed(self):
        draw = "Ant stalo turi kortą, kurią gali paimti. Ar tikrai nori ištraukti naują kortą, jos nepaėmusi?"
        new = "Ar tikrai nori pradėti naują žaidimą, nebaigusi šio?"
        diamonds = 'Atversk kortą už 2 ir 1! <span class="icon icon-currency-credits"></span>'
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, sync_playwright() as pw:
            browser, page = A.launch_browser(pw, tmp + "/profile", True)
            for text, js, expected in ((draw, S.SOL_DRAW_CONFIRM_JS, "yes"), (new, S.SOL_DRAW_CONFIRM_JS, None),
                                       (diamonds, S.SOL_DRAW_CONFIRM_JS, None), (new, S.SOL_NEWGAME_CONFIRM_JS, "yes"),
                                       (draw, S.SOL_NEWGAME_CONFIRM_JS, None),
                                       (draw + '<i class="price-tag">1</i>', S.SOL_DRAW_CONFIRM_JS, None)):
                page.set_content(POPUP % text)
                self.assertEqual(page.evaluate(js), bool(expected), text)
                self.assertEqual(page.evaluate("() => (document.querySelector('[data-ap-confirm]') || {}).id || null"), expected)
            browser.close()


class LastTileTest(unittest.TestCase):
    def test_board_disappearing_after_the_last_item_is_not_a_crash(self):
        boards = [{"cols": 2, "squares": [["found"], [], [], []]}, None]      # opened the last item – the game hides the board
        page = MagicMock()
        page.evaluate.side_effect = lambda js, *a: 3 if js == A.TRIES_JS else boards.pop(0) if js == A.GRID_READ_JS else None
        page.query_selector.return_value.get_attribute.return_value = "icon-currency-emeralds"
        with patch.multiple(A, state={}, wait_for=lambda *a, **k: True, number=lambda *a: 1, reserve_allows=lambda *a: True, nap=MagicMock(),
                            press=MagicMock(), random_delay=MagicMock(), save_state=MagicMock(), count=MagicMock()):
            A.grid_event_task(page, already_open=True)
            self.assertEqual([c.args[0] for c in A.count.call_args_list], ["grid_emeralds", "grid_opened", "grid_found"])


class SolitaireGameTest(unittest.TestCase):
    def play(self, game, limit=300, **state):
        state = {"sol_daily_emeralds": limit, **state}
        quiet = {k: MagicMock() for k in ("open_page", "nap", "random_delay", "save_state", "count", "notify", "close_deal_popup")}
        with patch.multiple(A, state=state, click=game.click, wait_for=lambda *a, **k: True, reserve_allows=lambda *a: True, **quiet), \
             self.assertLogs(A.log, "INFO") as logs:
            wait = S.solitaire_task(game, "/events/solitaire.php")
        self.assertFalse([r for r in logs.output if "WARNING" in r and "nejuda" not in r], logs.output[-3:])
        return wait, state, "\n".join(logs.output)

    def test_whole_games(self):
        gifts = 0
        for seed in range(5):
            game = FakeSolitaire(seed, game_timer="00:10:00")     # no time left for free draws: everything is paid
            wait, state, _ = self.play(game)
            self.assertLessEqual(game.spent, 300)
            self.assertEqual(state.get("sol_spent", {"em": 0})["em"], game.spent)
            self.assertGreaterEqual(wait, 60)
            gifts += game.zone
        self.assertGreater(gifts, 0)

    def test_daily_limit_is_kept(self):
        for seed in range(2):
            game = FakeSolitaire(seed, game_timer="00:10:00")
            self.play(game, limit=20)
            self.assertLessEqual(game.spent, 20)

    def test_only_free_draws_when_chosen(self):
        game = FakeSolitaire(3, free=1, game_timer="00:10:00")
        self.play(game, sol_profile={"draws": "nemokamai", "packs": "pranesti", "gift_value": 100})
        self.assertEqual(game.spent, 0)
        self.assertEqual(len(game.stock), 14)

    def test_waits_for_free_draws_when_there_is_time(self):
        game = FakeSolitaire(3, free=1, stock=8, game_timer="03:59:00")
        wait, _, text = self.play(game)
        self.assertEqual(game.spent, 0)
        self.assertLessEqual(wait, 20 * 60 + 30)

    def test_a_card_is_paid_for_only_when_it_adds_enough(self):
        # one card, any 4 or 6 opens the gift: about 8 of 50 cards, so it is worth ~15 emeralds
        cols = board([5], [13, 13], [13, 13], gifts={(0, 0)})
        odds = S.sol_odds(cols, [])
        self.assertAlmostEqual(S.sol_card_worth(cols, 1, odds), odds[4] + odds[6], places=2)
        self.assertLess(S.sol_card_worth(cols, 40, odds), 0.02)          # with 40 cards left one more hardly matters
        self.assertIsNone(S.sol_card_worth(board(*[[5, 6, 7, 8, 9, 10] for _ in range(8)], gifts={(0, 0)}), 20, odds))
        for gift_value, spent in ((100, 2), (5, 0)):
            game = FakeSolitaire(1, stock=1, game_timer="00:10:00")
            game.cols, game.deck, game.stock = [[dict(c) for c in col] for col in cols], [], [9]
            self.play(game, sol_profile={"draws": "smaragdai", "packs": "pranesti", "gift_value": gift_value})
            self.assertEqual(game.spent, spent, gift_value)

    def last_night(self, **kw):
        """25 Dec, 00:14: a 4 could go on the 5, the plan was to keep it – and every draw was answered with a question."""
        game = FakeSolitaire(1, stock=8, game_timer="02:20:00", free=1)
        game.cols = board([2, 8, 9, 6, 12, 3, 13], [5, 12, 11, 13, 10], [11, 7, 3, 4], gifts={(0, 0), (1, 0)})
        game.top, game.stock, game.deck = 5, [9, 9, 10, 11, 1, 8, 7, 9], []
        for k, v in kw.items():
            setattr(game, k, v)
        return game

    def test_draw_question_is_answered(self):
        game = self.last_night()
        self.play(game, sol_profile={"draws": "nemokami", "packs": "pranesti", "gift_value": 100})
        self.assertEqual((game.asked, len(game.stock), game.asking), (1, 7, False))

    def test_unanswerable_question_does_not_block_the_game(self):
        game = self.last_night(answers=False)      # the question looks different one day: take the card instead of standing still
        with patch.object(S, "sol_wait_dealt", return_value=None):
            self.play(game, sol_profile={"draws": "nemokami", "packs": "pranesti", "gift_value": 100})
        self.assertEqual(len(game.stock), 7)
        self.assertEqual(sum(map(len, game.cols)) < 16, True)

    def test_waiting_free_game_is_not_delayed(self):
        for gift_value, stock, new_games in ((100, 1, 0), (5, 14, 1)):      # worth finishing for 2 emeralds / not worth 28
            game = FakeSolitaire(1, stock=stock, game_timer="")
            game.cols, game.deck = board([5], [13, 13], [13, 13], gifts={(0, 0)}), []
            game.stock = [9] * (stock - 1) + [4]
            self.play(game, sol_profile={"draws": "smaragdai", "packs": "pranesti", "gift_value": gift_value})
            self.assertEqual(game.new_games if new_games else game.zone, 1)
            if new_games:
                self.assertEqual(game.spent, 0)

    def test_hopeless_board_costs_nothing_and_a_waiting_free_game_starts(self):
        for timer, games in (("", 1), ("00:10:00", 0)):
            game = FakeSolitaire(1, stock=2, game_timer=timer)
            game.top, game.deck = 5, []
            for col in game.cols:                                 # all nine cards of every column are kings: two draws never open them
                for card in col:
                    card["rank"] = 13
            with patch.object(S, "sol_after_deck", return_value=None):
                played, _, _ = self.play(game) if not games else (None, None, None)
                if games:
                    before = game.spent
                    game.click, real = (lambda p, sel: setattr(game, "new_games", 1) or setattr(game, "timer", "03:59:00")
                                        or [c.clear() for c in game.cols] if "newgame" in sel else real(p, sel)), game.click
                    self.play(game)
                    self.assertEqual(before, game.spent)
            self.assertEqual(game.spent, 0)
            self.assertEqual(game.new_games, games)


class MagazineTest(unittest.TestCase):
    def test_figures_never_touch(self):
        # one 1x2 figure, a star at (5,5) with its right side open and empty: up, down and left are equally likely
        odds = FM.fm_odds(11, {(5, 6)}, {(5, 5)}, set(), [2], random.Random(1))
        self.assertEqual({c for c, p in odds.items() if p > 0.01}, {(4, 5), (6, 5), (5, 4)})
        self.assertAlmostEqual(sum(odds.values()), 1, places=6)

    def test_neighbours_of_another_star_are_impossible(self):
        # two pairs, stars at (5,5) and (5,7): a figure on (5,6) would touch the other star
        odds = FM.fm_odds(11, set(), {(5, 5), (5, 7)}, set(), [2, 2], random.Random(1))
        self.assertNotIn((5, 6), odds)

    def test_impossible_data_falls_back(self):
        cell, dens = FM.fm_choose(11, set(), {(0, 0), (1, 1)}, set(), [2, 2])     # touching stars
        self.assertIsNotNone(cell)
        self.assertTrue(dens)

    def test_returns_before_tries_are_full(self):
        zi = {"additional_time_info": {"can_buy_time": False}}
        self.assertLessEqual(FM.fm_wait(zi, tries=0, mx=3, nxt=1200, left=4 * 3600), 1200 + 20 * 60 + 60)
        self.assertLess(FM.fm_wait(zi, tries=0, mx=3, nxt=1200, left=1500), 1500)      # last visit before the zone closes
        self.assertGreater(FM.fm_wait(zi, tries=0, mx=3, nxt=1200, left=1000), 1000)   # no more tries: after it closes
        paid = {"additional_time_info": {"can_buy_time": True, "price": {"emeralds": 10}}}
        self.assertLessEqual(FM.fm_wait(paid, tries=0, mx=3, nxt=1200, left=1800), 1800 - FM.FM_EXTEND_BEFORE_MIN * 60 + 60)


class BingoTest(unittest.TestCase):
    def cells(self, marked):
        return [{"i": i, "n": (i % 5) * 15 + 1 + i // 5, "marked": i in marked} for i in range(25)]

    def test_jokers_are_as_rare_as_they_really_are(self):
        cells = self.cells({0, 1, 2, 3})             # one number (column 5) finishes the first row
        with patch.object(A, "state", {}):
            self.assertAlmostEqual(MM.mm_line_chance(cells, 6000), 1 / 15, delta=0.02)
        with patch.object(A, "state", {"mm_rolls": [3000, 1500]}):     # if jokers did appear often, it would learn
            self.assertGreater(MM.mm_line_chance(cells, 3000), 0.3)


class TimingTest(unittest.TestCase):
    def zone(self, **info):
        page = MagicMock()
        page.evaluate.return_value = dict(zone="x", tries=0, max_tries=3, **info)
        with patch.object(A, "grid_event_task", MagicMock()):
            return A.play_zone(page)

    def test_zone_is_visited_before_tries_are_full(self):
        self.assertLessEqual(self.zone(next_try="19:30", stay="07:59:00"), 40 * 60 + 60)

    def test_last_tile_is_not_lost_when_the_zone_closes(self):
        wait = self.zone(next_try="19:30", stay="35:00")
        self.assertGreater(wait, 19.5 * 60)
        self.assertLess(wait, 35 * 60)
        self.assertGreater(self.zone(next_try="19:30", stay="16:00"), 16 * 60)

    def test_slot_lives_never_stay_full(self):
        self.assertEqual(SL.slot_wait(have=0, mx=5, nxt=600), 600 + 3 * SL.SLOT_TRY_SEC + A.COOLDOWN_BUFFER_SEC)
        self.assertEqual(SL.slot_wait(have=4, mx=5, nxt=600), 600 + A.COOLDOWN_BUFFER_SEC)


class BoardNotesTest(unittest.TestCase):
    """What the window needs to draw the small boards – noted by the bot, read by the window."""
    def setUp(self):
        self.state = {}
        for p in (patch.object(A, "state", self.state), patch.object(A, "save_state", MagicMock())):
            p.start()
            self.addCleanup(p.stop)

    def test_solitaire_board_is_noted(self):
        game = FakeSolitaire(3, free=1, stock=8, game_timer="03:59:00", zone=2)
        _, state, _ = SolitaireGameTest.play(self, game)
        note = state["boards"]["solitaire"]
        self.assertEqual((note["have"], note["total"], note["zone"]), (game.zone, 7, "Zona"))
        self.assertEqual([[c[0] for c in col] for col in note["columns"]], [[c["rank"] for c in col] for col in game.cols])
        self.assertEqual(sum(c[1] for col in note["columns"] for c in col), sum(c["gift"] for col in game.cols for c in col))

    def test_zone_progress_grows_with_found_items(self):
        page = MagicMock()
        classes = [["opened", "reward"], ["opened", "empty"], [], ["opened", "miss"]]
        page.evaluate.side_effect = lambda js, *a: ({"cols": 2, "squares": classes} if js == A.GRID_READ_JS else
                                                    dict(zone="Rūmai", tries=1, max_tries=3, next_try="19:00", stay="05:00:00"))
        self.state["tp_target"] = {"name": "Rūmai", "have": 31, "total": 37}
        with patch.object(A, "grid_event_task", MagicMock()):
            A.play_zone(page)
        note = self.state["boards"]["teleport"]
        self.assertEqual((note["zone"], note["have"], note["total"], note["width"], note["grid"]), ("Rūmai", 32, 37, 2, "xo.o"))

    def test_running_events_and_their_ends_are_listed(self):
        page = MagicMock()
        page.evaluate.return_value = [
            {"type": "solitaire", "href": "/events/solitaire.php?event_id=5", "title": "Siluetas", "kind": "Soliteris", "left": 7200, "flashback": False},
            {"type": "dice", "href": "/events/dice.php?event_id=6", "title": "Perlai", "kind": "Kauliukai", "left": None, "flashback": True}]

        def play(page, ev, href):
            if ev["type"] == "solitaire":
                A.note_board("solitaire", columns=[], have=1, total=7)
            return 600
        self.state["boards"] = {"map": {"have": 3}, "mados_masina": {"grid": "x"}, "dice": {"have": 9, "key": "dice:/events/dice.php?event_id=1"}}
        with patch.multiple(A, on_game_site=lambda p: True, catalog_event_types=lambda p: False, flashback_slot_free=lambda p: False,
                            open_page=MagicMock(), event_play=play):
            A.event_task(page)
        now = self.state["events_now"]
        self.assertEqual([(e["type"], e["title"], e["name"]) for e in now], [("solitaire", "Siluetas", "Soliteris"), ("dice", "Perlai", "Kauliukai")])
        self.assertAlmostEqual(now[0]["ends"], time.time() + 7200, delta=5)
        self.assertIsNone(now[1]["ends"])
        self.assertEqual(set(self.state["boards"]), {"solitaire", "mados_masina"})       # ended or another event's boards are forgotten
        self.assertEqual(self.state["boards"]["solitaire"]["key"], now[0]["key"])

    def test_cards_for_the_window(self):
        now = time.time()
        key = "solitaire:/events/solitaire.php?event_id=5"
        self.state.update(events_now=[{"key": key, "type": "solitaire", "title": "Siluetas", "name": "Soliteris", "ends": now + 90000},
                                      {"key": "map:/x", "type": "map", "title": "Miestas", "name": "", "ends": now - 5}],
                          boards={"solitaire": {"key": key, "columns": [[[5, 1]]], "have": 1, "total": 7, "zone": "Forma", "at": now},
                                  "mados_masina": {"grid": "x" * 25, "width": 5, "have": 2, "total": 13, "at": now}},
                          event_next={key: now + 600}, sol_daily_emeralds=300, sol_spent={"day": A.game_day(), "em": 90})
        with patch.object(A.ctl, "enabled", ["renginys", "mados_masina"]):
            cards = MOD.event_cards(A)
        self.assertEqual([c["type"] for c in cards], ["solitaire", "mados_masina"])      # the finished one is gone
        c = cards[0]
        self.assertEqual((c["name"], c["title"], c["zone"], c["have"], c["total"], c["next"], c["spent"], c["limit"]),
                         ("Soliteris", "Siluetas", "Forma", 1, 7, now + 600, 90, 300))
        with patch.object(A.ctl, "enabled", []):
            self.assertEqual(MOD.event_cards(A), [])
        self.state.clear()
        self.state["events_seen"] = [key]                                                 # just updated: only the old list is known
        with patch.object(A.ctl, "enabled", ["renginys"]):
            self.assertEqual([(c["name"], c["have"]) for c in MOD.event_cards(A)], [("Soliteris", None)])


class TileTest(unittest.TestCase):
    def test_diagonal_neighbour_of_a_found_item_first(self):
        kinds = ["closed"] * 100
        kinds[55] = "found"
        with patch.object(A, "state", {}):
            for _ in range(20):
                self.assertIn(A.choose_square(10, kinds, A.tp_weights()), (44, 46, 64, 66))

    def test_enough_own_results_replace_the_default(self):
        with patch.object(A, "state", {"tp_stats": {"all": [60, 20], "diag": [30, 1], "orth": [30, 20]}}):
            w = A.tp_weights()
            self.assertGreater(w["orth"], w["diag"])


if __name__ == "__main__":
    unittest.main()
