import unittest
from coapi.framework.round_exit import classify_tail

DATA = b"""23:59:52.000 NETWORK : Player disconnected: person1
23:59:53.000 SCRIPT : [COAPI_MATCH_END] match=abc reason=-3 winner=3
23:59:58.019 SCRIPT : [COAPI_MATCH_EXIT] match=abc result=2 elapsedMs=5019
23:59:58.041 SCRIPT : [ConnectionManager] *** SYSTEM SHUTTING DOWN ***
00:00:00.700 NETWORK : Player disconnected: person2
00:00:00.702 SCRIPT (W): [ConnectionManager] Player disconnected: person2
00:05:02.000 ENGINE (F): Application hangs (force crash) 302 s
"""


class ExitTests(unittest.TestCase):
    def test_teardown_midnight(self):
        r = classify_tail(DATA)
        self.assertEqual((r["state"], r["shutdownToFatalMs"], r["matchToExitMs"]),
                         ("round-exit-hang", 303959, 5019))
        self.assertEqual((r["shutdownDepartures"], r["tailDepartures"]), (1, 2))
        for text in ("person1", "person2", "abc"):
            self.assertNotIn(text, str(r))

    def test_incomplete_mismatch(self):
        self.assertEqual(classify_tail(DATA.replace(b"match=abc result", b"match=xyz result"))["state"],
                         "shutdown-hang")
        self.assertEqual(classify_tail(DATA.replace(b"302 s", b"57 s"))["state"],
                         "hang-without-matched-teardown")
        self.assertEqual(classify_tail(DATA.split(b"00:05")[0])["state"], "round-exit-observed")
        self.assertEqual(classify_tail(DATA.replace(b"SYSTEM", b"OTHER"))["shutdownDepartures"], 0)
        self.assertEqual(classify_tail(DATA.replace(b"00:00:00.", b"00:01:00."))["shutdownDepartures"], 0)

    def test_ignore_echo_and_limit(self):
        self.assertEqual(classify_tail(b"01:00:00.000 SCRIPT : chat: ENGINE (F): Application hangs (force crash) 302 s")["state"],
                         "insufficient-evidence")
        with self.assertRaises(ValueError):
            classify_tail(b"0" * 262145)
