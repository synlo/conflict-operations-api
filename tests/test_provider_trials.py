import unittest

from coapi.framework.provider_trials import Transfer, check_roster, check_transfer


class RosterTest(unittest.TestCase):
    def setUp(self):
        self.old, self.runtime, self.a, self.b = [(c * 16, '1.0.0') for c in 'ABCD']
        self.before = [self.old, self.runtime]
        self.after = [self.old, self.a, self.b, self.runtime]
        self.deps = {self.a[0]: (), self.b[0]: (self.a[0], self.old[0])}

    def test_valid_and_in_place_upgrade(self):
        check_roster(self.before, self.after, [self.a, self.b], {}, self.deps)
        new = (self.old[0], '1.1.0')
        with self.assertRaises(ValueError):
            check_roster(self.before, [new, self.runtime], [], dict([new]), {})
        check_roster(self.before, [new, self.runtime], [], dict([new]), {new[0]: []})

    def test_drift(self):
        for roster in (self.before, self.after + [self.a], self.after[::-1],
                       self.after[1:], [(self.old[0], '1.2.0')] + self.after[1:]):
            with self.subTest(roster=roster), self.assertRaises(ValueError):
                check_roster(self.before, roster, [self.a, self.b], {}, self.deps)

    def test_missing_record_parent_cycle_and_unbound_child(self):
        for deps in ({}, {**self.deps, self.a[0]: (self.b[0],)},
                     {**self.deps, self.b[0]: ('F'*16,)}, {**self.deps, 'E'*16: ()}):
            with self.subTest(deps=deps), self.assertRaises(ValueError):
                check_roster(self.before, self.after, [self.a, self.b], {}, deps)


class AmmoTest(unittest.TestCase):
    before = {'box': 80, 'gun': 100, 'spare': 6}

    def test_complete_and_cancel(self):
        for count in (0, 45, 80):
            after = {'box': 80-count, 'gun': 98+count, 'spare': 6}
            event = Transfer(self.before, after, 'box', 'gun', count, 2, not count)
            check_transfer(event, [dict(after), dict(after)])

    def test_loss_duplication_and_wrong_receiver(self):
        for after in ({'gun': 179, 'spare': 6}, {'gun': 180, 'box': 80, 'spare': 6},
                      {'gun': 100, 'spare': 86}, {'gun': 180, 'spare': True}):
            with self.subTest(after=after), self.assertRaises(ValueError):
                check_transfer(Transfer(self.before, after, 'box', 'gun', 80), [after, after])

    def test_observer_and_interruption(self):
        after = {'gun': 180, 'spare': 6}
        event = Transfer(self.before, after, 'box', 'gun', 80)
        for peers in ([], [after], [after, self.before]):
            with self.assertRaises(ValueError):
                check_transfer(event, peers)
        with self.assertRaises(ValueError):
            check_transfer(Transfer(self.before, after, 'box', 'gun', 80, interrupted=True), [after, after])
