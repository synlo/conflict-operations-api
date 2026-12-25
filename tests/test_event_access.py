from dataclasses import replace
from unittest import TestCase

from coapi.framework.event_access import Selection, confirm_rank, event_tools


class EventAccess(TestCase):
    target = Selection("host", "guest", "US", "rank", "captain")

    def check(self, pending, current, seconds=1, **kw):
        return confirm_rank(pending, current, seconds, **dict({"level": 6, "mask": 10}, **kw))

    def test_event_grants_are_distinct(self):
        self.assertEqual(event_tools(6, 10), {"place", "transfer", "rank", "restore"})
        for level, mask in ((1, 1), (0, 0), (6, 62), (6.0, 10), (True, 1), (7, 10)):
            self.assertFalse(event_tools(level, mask))
        self.assertFalse(self.check(self.target, self.target, level=2, mask=2))

    def test_confirmation_binds_the_whole_selection(self):
        t = self.target
        self.assertTrue(self.check(t, t, 7.99))
        for seconds in (-1, True, 8, 8.01, float("nan")):
            self.assertFalse(self.check(t, t, seconds))
        for change in (dict(actor_session="other"), dict(target_session="new"),
                       dict(faction="USSR"), dict(operation="restore"), dict(value="major")):
            self.assertFalse(self.check(t, replace(t, **change)))

    def test_limits(self):
        for change in (dict(faction="FIA"), dict(target_session="host"), dict(value="admin")):
            t = replace(self.target, **change)
            self.assertFalse(self.check(t, t))
        self.assertFalse(self.check(self.target, self.target, issuer="other"))
        t = replace(self.target, operation="restore", value="")
        self.assertTrue(self.check(t, t, issuer="host"))
        self.assertFalse(self.check(t, t, issuer="other"))
