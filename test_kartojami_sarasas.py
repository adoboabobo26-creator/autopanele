"""Run with python test_kartojami_sarasas.py. The whole list of repeatable events must be read before one is picked.

A real headless browser with a small imitation of the list window (no game, no network). The list loads the next batch
only when it is scrolled to the bottom, and the batch arrives after some time. Time in the imitation moves only when
the bot waits (nap), so the results do not depend on the speed of the computer.
"""
import re
import unittest
from unittest.mock import patch
import autopanele as A

PAGE = """<html><body>
<div class="flashbacks-slots"><a class="choose-flashback-button-js" data-type="event_types" onclick="show()">+</a></div>
<div class="more-flashbacks-scroller-container-js" id="box" style="height:300px;overflow-y:auto;display:none">
  <div class="more-flashbacks-list-js" id="list"></div></div>
<div id="popup" style="display:none"><p id="popupMessage">Ar nori aktyvuoti?</p>
  <button onclick="activated=chosen">Aktyvuoti</button></div>
<script>
var batches=%(batches)s, size=10, delay=%(delay)s, last='%(last)s', loaded=0, left=null, chosen='', activated='';
function add(){ loaded++; for (let i=1; i<=size; i++) { const n=(loaded-1)*size+i, end=n===batches*size;
  const type=end ? last : 'map';
  document.getElementById('list').insertAdjacentHTML('beforeend',
    `<div class="flashback-item-js" data-id="${n}" style="height:100px"><b class="item-title">${end ? 'Paskutinis' : 'Nr. '+n}</b>
     <span class="view-event-button"><a href="/events/${type}.php?event_id=${n}">?</a></span>
     <span class="all-rewards-button-label">0/35</span>
     <button class="unlock-event-button" onclick="chosen='${n}';document.getElementById('popup').style.display='block'">Nemokamai</button></div>`); } }
function show(){ document.getElementById('box').style.display='block'; add(); }
function advance(s){ const b=document.getElementById('box');
  if (left===null && loaded && loaded<batches && b.scrollTop+b.clientHeight>=b.scrollHeight-5) left=delay;
  if (left!==null) { left-=s; if (left<=0) { left=null; add(); } } }
</script></body></html>"""


class WholeListTest(unittest.TestCase):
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
        self.waited = 0
        self.addCleanup(self.page.close)
        self.addCleanup(patch.stopall)
        patch.object(A, "state", {}).start()
        patch.object(A, "stats", {"total": {"map_opened": 5}}).start()  # maps were played, gifts never
        for name in ("save_state", "random_delay", "count"):
            patch.object(A, name).start()
        patch.object(A, "nap", side_effect=self.nap).start()
        self.info = patch.object(A.log, "info").start()

    def nap(self, seconds):
        self.waited += seconds
        self.page.evaluate("s => advance(s)", seconds)

    def choose(self, batches, delay=0.5, last="gifts"):
        self.page.set_content(PAGE % {"batches": batches, "delay": delay, "last": last})
        return A.choose_flashback(self.page, set())

    def logged(self):
        return "\n".join(c.args[0] % c.args[1:] for c in self.info.call_args_list)

    def test_event_at_the_end_of_a_long_list_is_found(self):
        self.assertEqual(self.choose(batches=15), "Paskutinis")
        self.assertEqual(self.page.evaluate("activated"), "150")

    def test_slow_batches_are_waited_for(self):
        self.assertEqual(self.choose(batches=8, delay=2.5), "Paskutinis")

    def test_log_says_how_many_events_were_seen(self):
        self.choose(batches=15)
        self.assertRegex(self.logged(), r"peržiūrėtas visas sąrašas.*150")

    def test_short_list_does_not_wait_long(self):
        self.assertEqual(self.choose(batches=1), "Paskutinis")
        self.assertLess(self.waited, 25)

    def test_endless_list_stops_and_is_not_called_whole(self):
        self.assertTrue(self.choose(batches=10 ** 6))
        self.assertLess(self.waited, 240)
        self.assertNotIn("peržiūrėtas visas", self.logged())
        self.assertTrue(re.search(r"ne visas", self.logged()))


if __name__ == "__main__":
    unittest.main()
