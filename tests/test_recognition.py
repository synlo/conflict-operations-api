import sqlite3
import unittest
from coapi.community import funding, recognition, compact


class Board(unittest.TestCase):
    def test_private(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        funding.install(db)
        db.execute("INSERT INTO credits VALUES('ref','internal-id',300,'2026-12','',0,0)")
        db.execute("INSERT INTO thanks VALUES('ref',12)")
        db.commit()
        self.assertIsNone(recognition.queue(db, 11))
        self.assertNotIn("internal-id", recognition.queue(db, 12)[1])
        self.assertIsNone(recognition.queue(db, 13))
        self.assertNotIn("internal-id", recognition.page(db,"2026-12"))
        funding.recognize(db, "internal-id", "Pilot")
        self.assertIn("Pilot", recognition.page(db, "2026-12"))
        funding.recognize(db, "internal-id")
        self.assertNotIn("Pilot", recognition.page(db, "2026-12"))

    def test_messages(self):
        texts = compact.panels({"channels": {"roles": "1"}},
                               {"channels": {"tickets": "2", "live_health": "3"},
                                "handbooks": {"publicChannelId": "4"}})
        self.assertEqual(set(texts), {"welcome", "roles"})
        for text in texts.values():
            self.assertLess(len(compact.assert_text(text)), 400)
        for topic in compact.TOPICS.values():
            self.assertTrue(0 < len(topic) < 180)
        self.assertEqual(compact.normal_size("## QUICK HELP"), "**Quick Help**")
