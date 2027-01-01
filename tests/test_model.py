import unittest

from lib import Component, Connection, Stack, Status


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.barrel = ["Eyepiece125::male"]
        self.sleeve = ["Eyepiece125::female"]

    def test_shared_inventory(self):
        spacer = Component("Spacer", optical_length=10, mass=16)
        sub = Stack("Adapter", [spacer])
        train = Stack("Train", [sub, sub])
        self.assertEqual(train.length(), 20)
        self.assertEqual(train.mass(), 32)
        self.assertEqual(train.shortages(), {spacer: 1})
        self.assertFalse(sub.shortages())
        spacer.mass_g = 20
        spacer.name = "Corrected"
        spacer.qty = 2
        self.assertEqual(train.mass(), 40)
        self.assertEqual(sub.mass(), 20)
        self.assertFalse(train.shortages())
        for qty in (-1, 1.2, True):
            with self.assertRaises(ValueError):
                spacer.qty = qty

    def test_cycle(self):
        sub = Stack("Sub")
        train = Stack("Train", [sub])
        for item in (sub, train):
            with self.assertRaises(ValueError):
                sub.add(item)

    def test_connections_and_local_flip(self):
        part = Component("Adapter", tel=self.barrel, cam=self.sleeve, reversible=True)
        sub = Stack("Pair", [part, part])
        train = Stack("Train", [part, sub, part])
        self.assertEqual(train.tel, self.barrel)
        self.assertEqual(train.cam, self.sleeve)
        self.assertEqual([j.match.status for j in train.joints()], [Status.COMPATIBLE]*3)
        sub.flip(0)
        self.assertEqual([j.match.status for j in train.joints()],
                         [Status.INCOMPATIBLE, Status.INCOMPATIBLE, Status.COMPATIBLE])
        self.assertEqual(sub.tel, self.sleeve)
        self.assertEqual(train.tel, self.barrel)
        train.add(Component("Camera"))
        self.assertEqual(train.joints()[-1].match.status, Status.UNKNOWN)
        with self.assertRaises(ValueError):
            train.flip(-1)

    def test_threads(self):
        male = Connection("M54:0.750:male")
        self.assertEqual(male.mate(), "M54:0.75:female")
        self.assertEqual(male.match(Connection("M54:1:female")).status, Status.INCOMPATIBLE)
        self.assertEqual(male.match(Connection("M54::female")).status, Status.COMPATIBLE)
        self.assertEqual(male.match(Connection("M54:0.75:")).status, Status.UNKNOWN)
        self.assertIsNone(Connection("M54::").mate())

    def test_inner_and_outer(self):
        left = Component("Ring", cam=["M48:0.75:male", "M42:0.75:female"])
        right = Component("Plate", tel=["M42:0.75:male", "M48:0.75:female"], reversible=True)
        train = Stack("Test", [left, right])
        match = train.joints()[0].match
        self.assertEqual(match.pairs, ((left.cam[0], right.tel[1]), (left.cam[1], right.tel[0])))
        right.tel = ["M42::male", "M48:0.75:female"]
        self.assertEqual(len(train.joints()[0].match.pairs), 2)
        right.tel = ["M42:1:male"]
        self.assertEqual(train.joints()[0].match.status, Status.INCOMPATIBLE)
        train.flip(1)
        self.assertEqual(train.cam, ["M42:1:male"])

    def test_default_pitch(self):
        male = Connection("M42::male")
        self.assertIsNone(male.pitch)
        self.assertEqual(male.effective_pitch(), 0.75)
        for pitch in ("", "0.75"):
            self.assertEqual(male.match(Connection(f"M42:{pitch}:female")).status, Status.COMPATIBLE)
        explicit = Connection("M42:1:female")
        self.assertEqual(male.match(explicit).status, Status.INCOMPATIBLE)
        self.assertEqual(explicit.match(explicit.mate()).status, Status.COMPATIBLE)
        self.assertEqual(Connection("M68::male").effective_pitch(), 1)
        unknown = Connection("M81::male")
        self.assertEqual(unknown.match(unknown.mate()).status, Status.UNKNOWN)

    def test_extension(self):
        ring = Component("Flush ring", optical_length=0, mass=3)
        rest = Component("Remaining assembly", mass=100)
        train = Stack("Reduced", [ring, rest])
        self.assertIsNone(train.length())
        self.assertEqual(train.missing_measurements(), {rest: ["length"]})
        self.assertEqual(train.mass(), 103)
        rest.optical_length = 96
        train.insert(1, Component("Long", optical_length=21))
        self.assertEqual(train.length(), 117)
        train.remove(1)
        train.insert(1, Component("Short", optical_length=10))
        self.assertEqual(train.length(), 106)
