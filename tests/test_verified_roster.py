import sqlite3
import unittest

from coapi.framework.verified_roster import verified_roster


class Roster(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE links(member TEXT PRIMARY KEY, game TEXT UNIQUE)")

    def test_first_start_and_missing_evidence(self):
        self.assertEqual(verified_roster(self.db, "one", 2), {})
        self.db.execute("INSERT INTO links VALUES ('A', 'game-A')")
        with self.assertRaises(sqlite3.OperationalError):
            verified_roster(self.db, "one", 2)

    def test_binding_and_removal(self):
        self.db.execute("INSERT INTO links VALUES ('A', 'game-A')")
        self.db.execute("CREATE TABLE link_verified(member, game, server, verified)")
        self.db.execute("INSERT INTO link_verified VALUES ('A','game-A','one',5)")
        self.assertEqual(verified_roster(self.db, "two", 9), {})
        self.assertEqual(verified_roster(self.db, "one", 3), {})
        self.assertEqual(verified_roster(self.db, "one", 5), {"A": "game-A"})
        self.db.execute("UPDATE links SET game='game-B'")
        self.assertEqual(verified_roster(self.db, "one", 6), {})
        self.db.execute("DELETE FROM links")
        self.assertEqual(verified_roster(self.db, "one", 7), {})
