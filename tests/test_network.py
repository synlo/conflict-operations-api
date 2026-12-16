import unittest

from coapi.framework.network import (REGIONS, PERIOD, WEEK, stats, compare,
                                              transition, summarize)


def week():
    for t in range(0, WEEK, PERIOD):
        for cities in REGIONS.values():
            for city in cities:
                yield t, city, 100, 84


class NetworkTests(unittest.TestCase):
    def test_matches(self):
        outcome = compare(week(), WEEK)
        self.assertTrue(outcome["shortlist"])
        self.assertFalse(outcome["moveAuthorized"])

    def test_separate_protections(self):
        for key, more in (("AU", 6), ("EU", 6), ("NA", 11)):
            rows = [(t, c, a, a+more if c in REGIONS[key] else b) for t, c, a, b in week()]
            self.assertFalse(compare(rows, WEEK)["shortlist"])

    def test_no_gain(self):
        out = compare(((t,c,a,a) for t,c,a,_ in week()), WEEK)
        self.assertEqual(["NO_QUALIFIED_GAIN"], out["reasons"])

    def test_tail(self):
        out = compare(((t,c,a,140 if c=="Paris" and t%1800==0 else b) for t,c,a,b in week()), WEEK)
        self.assertIn("EU_p95Ms", out["reasons"])

    def test_single_city_regression(self):
        changed = [(t,c,150 if c=="London" else a,157 if c=="London" else b)
                   for t,c,a,b in week()]
        self.assertIn("London_LOCAL_REGRESSION", compare(changed, WEEK)["reasons"])

    def test_partial(self):
        self.assertFalse(compare(list(week())[:-1100], WEEK)["shortlist"])
        self.assertFalse(compare([p for p in week() if p[1]!="Perth"], WEEK)["shortlist"])
        self.assertFalse(compare(list(week()), 2*WEEK)["shortlist"])
        self.assertFalse(compare([(0, "London", 90, 60)] * 700, WEEK)["shortlist"])
        self.assertEqual(stats([True, 0, -1, None, float("nan"), float("inf")]), {"count":0})

    def test_alarms(self):
        state = {}
        for n, value in enumerate((True, True, None, True, True, True, None, False, False)):
            state = transition(state, n*PERIOD, value)
            self.assertEqual(state["active"], 5 <= n < 8)
            self.assertEqual(transition(state, n*PERIOD, not value), state)
        self.assertEqual(transition({"bad":2,"at":0},1800,True)["bad"], 1)
