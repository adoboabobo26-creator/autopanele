"""Run with python test_kortu_renginys.py. The emerald "Laimingos kortos" event: what may be spent and when to stop.

A real headless browser with a small imitation of /luckycards.php (no game, no network). The imitation follows the
2026-12-22 screenshots (6 emeralds a card, a refresh button that is grey until a card is opened) and the selectors of
the regular decks; the event's own HTML has not been seen, so the task must refuse whatever it does not recognise.
"""
import time
import unittest
from unittest.mock import patch
import autopanele as A
import autopanele_moduliai as M
from renginiai import kortos as K

PAGE = """<html><body>
<ul id="packs" class="packsOfCards">%(event)s
  <li class="pack" id="cardsDeck1" onclick="wrong=true">1</li><li class="pack locked" id="cardsDeck2">2</li></ul>
<div id="deckContainer" class="deck-lucky-cards-%(deck)s" style="display:none"><ul id="cards"></ul>
  <a id="deck-refresh-button" class="btn-disabled" onclick="refresh()">%(refresh)s</a></div>
<div id="luckyCardsDeckItems">%(prizes)s</div>
<script>
var wrong=false, clicks=0, price=%(price)s, step=%(step)s, stat={emeralds:%(emeralds)s, credits:854};
var LadyHeader={getLadyStat:k=>stat[k]};
function deal(){ document.getElementById('cards').innerHTML=[0,1,2].map(i=>
  `<li class="luckyCard-big" onclick="pick(this)"><div class="lc-award-info"></div>
   <span class="thumbnail-currency thumbnail-currency-diamonds hidden" style="display:none"></span>
   %(tag)s</li>`.replace('PRICE',price).replace('btn-price_emeralds', deals() ? 'btn-price_diamonds' : 'btn-price_emeralds')).join('');
  document.getElementById('deck-refresh-button').className='btn-disabled'; }
function show(){ document.getElementById('packs').style.display='none';
  document.getElementById('deckContainer').style.display='block'; deal(); }
function deals(){ return clicks>=%(cheap)s ? 'diamonds' : ''; }
function pick(li){ clicks++; if(%(dead)s) return; stat.emeralds-=price+%(extra)s; stat.credits-=%(diamonds)s; price+=step;
  li.classList.add('opened'); li.querySelector('.btn-price').remove();
  li.querySelector('.lc-award-info').textContent='Sveikiname!';
  li.insertAdjacentHTML('beforeend','<i class="thumbnail-currency thumbnail-currency-dollars"></i><b class="thumbnail-resource-amount-js">591</b>');
  document.getElementById('deck-refresh-button').className=''; }
function refresh(){ if(!document.getElementById('deck-refresh-button').className) deal(); }
</script></body></html>"""
EVENT = '<li class="pack event-pack" id="cardsDeckSpecial" onclick="show()"><i class="clock"></i></li>'
EMERALD = '<span class="btn-price btn-price_emeralds">PRICE</span>'


def html(**kw):
    return PAGE % dict(dict(event=EVENT, deck="special", tag=EMERALD, price=6, step=0, emeralds=1553, extra=0, diamonds=0,
                            dead="false", refresh="", prizes="", cheap=99), **kw)


class CardEventTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = A.sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.counts = {}
        self.addCleanup(self.page.close)
        self.addCleanup(patch.stopall)
        patch.object(A, "state", {"emerald_reserve": 500}).start()
        for name in ("save_state", "random_delay", "notify_problem", "count_earnings"):
            patch.object(A, name).start()
        patch.object(A, "nap", side_effect=lambda s: self.page.wait_for_timeout(5)).start()
        patch.object(A, "count", side_effect=lambda k, n=1, **kw: self.counts.update({k: self.counts.get(k, 0) + n})).start()
        self.want_html = patch.object(A, "want_html").start()

    def play(self, limit=100, **kw):
        A.state["cards_event_daily_emeralds"] = limit
        patch.object(A, "open_page", side_effect=lambda page, path, **k: page.set_content(html(**kw))).start()
        return K.cards_event_task(self.page)

    def js(self, code):
        return self.page.evaluate(code)

    def test_stops_at_the_daily_limit(self):
        wait = self.play(limit=20)
        self.assertEqual(self.js("clicks"), 3)                    # 18 of 20 emeralds, a fourth card would be 24
        self.assertEqual(K.cards_event_spent_today(), 18)
        self.assertEqual(self.counts["cards_event_emeralds"], 18)
        self.assertEqual(self.counts["cards_event_opened"], 3)
        self.assertGreater(wait, 0)
        self.assertFalse(self.js("wrong"))                        # a regular deck was not touched

    def test_limit_counts_across_visits(self):
        self.play(limit=20)
        self.play(limit=20)
        self.assertEqual(K.cards_event_spent_today(), 18)

    def test_zero_limit_opens_nothing(self):
        self.play(limit=0)
        self.assertEqual(self.counts, {})

    def test_keeps_the_reserve(self):
        self.play(emeralds=513)
        self.assertEqual(self.js("stat.emeralds"), 501)

    def test_unknown_price_is_refused_and_page_saved(self):
        for tag in ('<span class="btn-price btn-price_dollars">PRICE</span>',
                    '<span class="btn-price">PRICE</span>'):
            with self.subTest(tag):
                self.want_html.reset_mock()
                self.play(tag=tag)
                self.assertEqual(self.js("clicks"), 0)
                self.want_html.assert_called()

    def test_diamond_price_is_refused(self):
        for tag in ('<span class="btn-price btn-price_diamonds">PRICE</span>',
                    '<span class="btn-price"><i class="icon-emeralds"></i>PRICE</span><i class="icon-credits">1</i>'):
            with self.subTest(tag):
                self.play(tag=tag)
                self.assertEqual(self.js("clicks"), 0)

    def test_emerald_cards_run_out_and_it_looks_again_after_the_daily_reset(self):
        """2026-12-22 23:08: after a few emerald cards the game asks for diamonds. Normal, not an unknown page."""
        with patch.object(A, "next_reset_ts", return_value=time.time() + 7000):
            wait = self.play(cheap=2)
        self.assertEqual(self.js("clicks"), 2)
        self.assertEqual(K.cards_event_spent_today(), 12)
        self.assertAlmostEqual(wait, 7000, delta=60)
        self.want_html.assert_not_called()

    def test_icon_next_to_the_number_is_read(self):
        self.play(limit=6, tag='<span class="btn-price"><i class="icon-currency-emeralds">&nbsp;</i> PRICE</span>')
        self.assertEqual(self.js("clicks"), 1)

    def test_price_above_the_cap_stops(self):
        self.play(step=3)                                          # 6, 9, then 12
        self.assertEqual(self.js("clicks"), 2)
        self.assertEqual(K.cards_event_spent_today(), 15)

    def test_diamonds_dropping_stops_at_once(self):
        self.play(diamonds=1)
        self.assertEqual(self.js("clicks"), 1)
        A.notify_problem.assert_called_once()

    def test_paying_more_than_shown_stops_and_is_counted(self):
        self.play(extra=4)
        self.assertEqual(self.js("clicks"), 1)
        self.assertEqual(K.cards_event_spent_today(), 10)

    def test_card_that_does_not_open_is_not_clicked_again(self):
        self.play(dead="true")
        self.assertEqual(self.js("clicks"), 1)
        self.want_html.assert_called()

    def test_no_event_deck(self):
        wait = self.play(event="")
        self.assertEqual(self.js("clicks"), 0)
        self.assertGreaterEqual(wait, 3600)
        self.assertFalse(self.js("wrong"))

    def test_regular_deck_is_never_paid_with_emeralds(self):
        self.play(deck="7")
        self.assertEqual(self.js("clicks"), 0)

    def test_paid_refresh_is_not_pressed(self):
        self.play(refresh='<i class="price">5</i>')
        self.assertEqual(self.js("clicks"), 1)

    def test_all_prizes_collected(self):
        self.play(prizes="""<i data-reward='{"owned":1,"total":1}'></i>""")
        self.assertEqual(self.js("clicks"), 0)


class WiringTest(unittest.TestCase):
    def test_off_until_switched_on(self):
        self.assertIn("kortu_renginys", A.TASKS)
        self.assertIn("kortu_renginys", A.DEFAULT_OFF)
        self.assertNotIn("kortu_renginys", A.ADDED_TASKS)

    def test_default_limit_and_settings(self):
        with patch.object(A, "state", {}):
            self.assertEqual(K.cards_event_daily_limit(), 60)
            cfg = M.read_current(A)
            self.assertEqual(cfg["cards_event_daily_emeralds"], 60)
            self.assertNotIn("kortu_renginys", M.PRESETS[0]["enabled"])
            self.assertEqual(M.PRESETS[0]["values"]["cards_event_daily_emeralds"], 0)

    def test_every_task_has_a_tile(self):
        self.assertEqual(set(M.MODULES), set(A.TASKS))
        self.assertEqual({m for _, ms in M.GROUPS for m in ms}, set(A.TASKS))


if __name__ == "__main__":
    unittest.main()
