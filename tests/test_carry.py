import unittest
from coapi.framework.carry import BeltSample, Item, allow, count


class AirDefenseTests(unittest.TestCase):
    def setUp(self):
        self.items = {"aa1": Item(1, ("projectile",), True, True),
                      "aa2": Item(1, (), True, True), "spent": Item(0, (), True, True),
                      "spares": Item(2), "rpg": Item(1, (), True),
                      "bag": Item(contents=("aa1", "spares"))}

    def test_captured_launcher_and_nested_bags(self):
        self.assertFalse(allow(self.items, ("bag",), ("bag", "aa2")))
        self.assertTrue(allow(self.items, ("aa1",), ("aa2",)))
        self.assertTrue(allow(self.items, ("aa1",), ("spent", "aa2")))

    def test_independent_counts_and_repeated_references(self):
        self.assertTrue(allow(self.items, (), ("bag", "rpg", "aa1")))
        self.assertEqual(count(self.items, ("bag", "rpg")), 3)
        self.assertFalse(allow({**self.items, "extra": Item(1)}, (), ("bag", "rpg", "extra")))

    def test_invalid_aa(self):
        with self.assertRaises(ValueError):
            count({"bad": Item(1, air_defense=True)}, ("bad",))


class BeltAccountingTest(unittest.TestCase):
    def test_link_interrupt_fire_and_drop(self):
        shots = 0
        for sample in (BeltSample(0, 250, 0, 500, 0),
                       BeltSample(0, 500, 0, 250, 0),
                       BeltSample(60, 440, 0, 250, 0),
                       BeltSample(60, 250, 0, 250, 190)):
            sample.check(previous_fired=shots)
            shots = sample.fired

    def test_duplicates_and_lost_rounds(self):
        for ground in (189, 191, 380):
            with self.assertRaisesRegex(ValueError, "unaccounted"):
                BeltSample(60, 250, 0, 250, ground).check()

    def test_invalid_trial_does_not_pass_even_if_the_sum_matches(self):
        for sample in (BeltSample(0, 750, 0, 0, 0), BeltSample(0, 250, True, 499, 0),
                       BeltSample(0, 250, -1, 501, 0), BeltSample(0, 250, 0, 500, None)):
            with self.assertRaises(ValueError):
                sample.check()
        with self.assertRaises(ValueError):
            BeltSample(40, 210, 0, 500, 0).check(previous_fired=60)


class CarryTest(unittest.TestCase):
    def setUp(self):
        self.items = {
            "pack": Item(contents=("vest", "b")),
            "vest": Item(contents=("a",)),
            "loaded": Item(1, ("chamber",), tube=True),
            "chamber": Item(1), "a": Item(1), "b": Item(1),
            "captured": Item(1, tube=True), "spent": Item(0, tube=True),
            "crate": Item(8), "empty": Item(),
        }
        self.stock = ("pack", "loaded")

    def test_chamber_and_spares(self):
        self.assertEqual(count(self.items, self.stock), 3)
        self.assertEqual(count(self.items, self.stock + ("a",)), 3)
        self.assertTrue(allow(self.items, self.stock, self.stock + ("spent",)))
        self.assertFalse(allow(self.items, self.stock, self.stock + ("captured",)))

    def test_bag_exchange_and_transfers(self):
        self.assertTrue(allow(self.items, self.stock, ("a", "b", "loaded")))
        self.assertTrue(allow(self.items, self.stock, ("pack", "captured")))
        self.assertFalse(allow(self.items, ("loaded", "captured"), self.stock + ("captured",)))
        self.assertFalse(allow(self.items, (), ("crate",)))

    def test_legacy_excess_can_be_removed(self):
        self.assertTrue(allow(self.items, ("crate", "a"), ("crate",)))
        self.assertFalse(allow(self.items, ("crate",), ("crate", "a")))

    def test_sequential_authority(self):
        bag = ("pack",)
        for shot in ("loaded", "captured"):
            if allow(self.items, bag, bag + (shot,)):
                bag += (shot,)
        self.assertEqual(bag, self.stock)

    def test_incomplete_snapshots_are_not_evidence(self):
        with self.assertRaises(ValueError):
            count(self.items, ("missing",))
        with self.assertRaises(ValueError):
            count({"bad": Item(-1)}, ("bad",))
