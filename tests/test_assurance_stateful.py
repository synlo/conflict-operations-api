"""Offline models. No players, grants or live inventory. Run with the pinned QA interpreter."""
import os
import unittest
try:
    from hypothesis import settings, strategies as st
    from hypothesis.stateful import RuleBasedStateMachine, invariant, rule
except ImportError:
    raise unittest.SkipTest("Install the development QA lock to exercise state machines")

from coapi.framework.provider_trials import Transfer, check_transfer
from coapi.framework.carry import Item, allow, BeltSample

EXAMPLES = 500 if os.environ.get("COAPI_EXPANDED_QA") == "1" else 100
PROFILE = settings(max_examples=EXAMPLES, stateful_step_count=50, deadline=None,
                   derandomize=True, database=None, print_blob=True)


class Inventory(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.counts = dict(assistant=250, gun=250, ground=0, pending=0)
        self.active = None
        self.done = set()
        self.fired = 0
        self.online = True

    @rule(tx=st.integers(0,8), n=st.integers(1,250))
    def begin(self, tx, n):
        if not self.online or self.active is not None or tx in self.done:
            return
        count = min(n, self.counts["assistant"])
        if count:
            self.active = tx
            self.counts["assistant"] -= count
            self.counts["pending"] = count

    @rule(tx=st.integers(0,8), cancel=st.booleans(), fire=st.integers(0,12))
    def finish(self, tx, cancel, fire):
        if self.active != tx or not self.online:
            return
        before = self.counts.copy()
        count = 0 if cancel else before["pending"]
        fire = min(before["gun"], fire)
        self.counts["gun"] += count-fire
        self.counts["pending"] -= count
        self.fired += fire
        check_transfer(Transfer(before, self.counts, "pending", "gun", count, fire, cancel),
                       [dict(self.counts),dict(self.counts)])
        self.refund()

    def refund(self):
        if self.active is not None:
            self.done.add(self.active)
        self.active = None
        self.counts["assistant"] += self.counts["pending"]
        self.counts["pending"] = 0

    @rule()
    def reconnect(self):
        self.refund()
        self.online = not self.online

    @rule(drop=st.booleans(), n=st.integers(1,50))
    def move(self, drop, n):
        if not self.online:
            return
        source, target = ("assistant","ground") if drop else ("ground","assistant")
        qty = min(self.counts[source], n)
        self.counts[source] -= qty
        self.counts[target] += qty

    @rule(n=st.integers(0,50))
    def shoot(self,n):
        shots = min(n,self.counts["gun"])
        self.counts["gun"] -= shots
        self.fired += shots

    @invariant()
    def conservation(self):
        c = self.counts
        assert min(c.values()) >= 0 and sum(c.values()) + self.fired == 500
        assert (self.active is None) == (c["pending"] == 0)
        if self.active is None:
            BeltSample(self.fired, c["gun"], 0, c["assistant"], c["ground"]).check(initial=500)


class Lifecycle(RuleBasedStateMachine):
    """Synthetic reference rules for interleavings that require later native replay."""
    def __init__(self):
        super().__init__()
        self.stock = 120
        self.gear = set()
        self.saved = set()
        self.owner = {}
        self.member = None
        self.code = None
        self.lease = None
        self.now = 0
        self.spent = set()
        self.chutes = 0
        self.landed = 0

    @rule(item=st.integers(0,6), buy=st.booleans())
    def arsenal(self,item,buy):
        new = self.gear | {item} if buy else self.gear - {item}
        items = {str(n):Item(shots=1) for n in range(7)}
        permitted = allow(items, tuple(map(str,self.gear)), tuple(map(str,new)))
        assert permitted == (len(new) <= 3)
        if permitted:
            self.stock -= 10*(len(new)-len(self.gear))
            self.gear = new

    @rule(save=st.booleans())
    def kit(self,save):
        if save:
            self.saved = self.gear.copy()
        else:
            self.stock += 10*(len(self.gear)-len(self.saved))
            self.gear = self.saved.copy()

    @rule(player=st.integers(1,3),seat=st.integers(1,3),leave=st.booleans())
    def seat(self,player,seat,leave):
        if leave or seat not in self.owner:
            self.owner = {s:p for s,p in self.owner.items() if p!=player}
            if not leave:
                self.owner[seat] = player

    @rule(issue=st.booleans())
    def parachute(self,issue):
        if issue and self.chutes == self.landed:
            self.chutes += 1
        elif not issue and self.chutes > self.landed:
            self.landed += 1

    @rule(action=st.sampled_from(["issue","consume","grant","revoke","advance","reconnect"]),
          seq=st.integers(1,5))
    def identity(self,action,seq):
        if action=="issue" and seq not in self.spent:
            self.code = seq, self.now+2
        elif action=="consume" and self.code and self.code[0]==seq and self.code[1]>self.now:
            assert seq not in self.spent
            self.member, self.code, self.lease = seq, None, None
            self.spent.add(seq)
        elif action=="grant" and self.member == seq:
            self.lease = seq, self.now+1
        elif action=="revoke":
            self.member = self.lease = self.code = None
        elif action=="advance":
            self.now += 1
            if self.lease and self.lease[1] <= self.now:
                self.lease = None
        elif action=="reconnect":
            self.lease = None
            self.owner.clear()

    @invariant()
    def valid(self):
        assert len(self.gear)<=3 and self.stock+10*len(self.gear)==120
        assert len(set(self.owner.values()))==len(self.owner)
        assert 0 <= self.chutes-self.landed <= 1
        assert not self.lease or self.lease[0]==self.member and self.lease[1]>self.now
        assert not self.code or self.code[0] not in self.spent


TestInventory, TestLifecycle = Inventory.TestCase, Lifecycle.TestCase
TestInventory.settings = TestLifecycle.settings = PROFILE


class MinimizedCases(unittest.TestCase):
    def test_delayed_finish_after_disconnect(self):
        m = Inventory()
        m.begin(3,100)
        m.shoot(2)
        m.reconnect()
        m.reconnect()
        m.finish(3,False,4)
        m.conservation()
        self.assertEqual((m.counts["assistant"],m.counts["gun"],m.fired),(250,248,2))

    def test_duplicate_detected_even_if_peers_agree(self):
        a = dict(assistant=2, gun=0)
        b = dict(assistant=2, gun=2)
        with self.assertRaises(ValueError):
            check_transfer(Transfer(a,b,"assistant","gun",2), [b,b])
