import unittest
from coapi.framework.carry import Item, allow, count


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
