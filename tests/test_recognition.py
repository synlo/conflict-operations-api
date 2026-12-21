import sqlite3
import unittest
from coapi.community import funding, recognition, compact


class Board(unittest.TestCase):
    def test_scoped_amounts(self):
        import json
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        funding.install(db)
        def receive(ref, public, amount):
            data = dict(verification_token="v"*32, amount=amount, type="Donation",
                        currency="USD", timestamp="2026-01-01T00:00:00Z",
                        kofi_transaction_id=ref, is_public=public)
            return funding.receive(db,json.dumps(data),"v"*32,"member",1800000000)
        receive("first", True, "12.34")
        receive("second", False, "40.00")
        funding.recognize(db,"member","Pilot")
        self.assertNotIn("12.34",recognition.page(db,"2026-01"))
        funding.visibility(db,"member","Pilot",amounts=True)
        self.assertIn("12.34",recognition.page(db,"2026-01"))
        self.assertNotIn("52.34",recognition.page(db,"2026-01"))
        self.assertNotIn("Pilot",recognition.queue(db,1800000300)[1])
        funding.visibility(db,"member","Pilot",amounts=True,mentions=True)
        receive("third",True,"1")
        self.assertIn("Pilot",recognition.queue(db,1800000300)[1])
        funding.settle(db,"third",refunded=True)
        self.assertEqual(funding.shared_amounts(db),{"Pilot":1234})
        funding.recognize(db,"member","Crew")
        with self.assertRaises(ValueError):
            funding.visibility(db,"member","Pilot",amounts=True)
        self.assertFalse(funding.shared_amounts(db))
        funding.visibility(db,"member","Crew",amounts=True)
        self.assertFalse(receive("first",False,"12.34"))
        self.assertFalse(receive("first",True,"12.34"))
        self.assertFalse(funding.shared_amounts(db))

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

    def test_small_cohorts(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        funding.install(db)
        for i in range(5):
            db.execute("INSERT INTO credits VALUES(?,?,?,?, '',0,0)",
                       (str(i), str(i), 1234, "2026-12" if i else "2026-11"))
        output = recognition.page(db, "2026-12") + funding.summary(funding.report(db, "2026-12"))
        self.assertIn("USD 60", output)
        self.assertNotIn("49.36", output)
        self.assertNotIn("<progress", output)
        db.execute("UPDATE credits SET refunded=1 WHERE member='0'")
        self.assertNotIn("USD", recognition.page(db, "2026-12"))
        self.assertNotIn("USD", funding.summary(funding.report(db, "2026-12")))

    def test_server_evidence(self):
        import json, hmac, uuid, secrets
        from coapi.api.proofs import attestation, active_leases
        key = secrets.token_bytes(32)
        body = json.dumps(dict(server="sample", verifiedAt=100, identityVerified=True,
                               revocationVerified=True)).encode()
        tag = hmac.digest(key, b"coapi/health/v1\0" + body, "sha256").hex()
        self.assertTrue(attestation(body, tag, key, "sample", 160))
        for host, instant in [("other", 100), ("sample", 161), ("sample", 99)]:
            with self.assertRaises(ValueError):
                attestation(body, tag, key, host, instant)
        with self.assertRaises(ValueError):
            attestation(body + b" ", tag, key, "sample", 100)
        ident = str(uuid.uuid4())
        row = dict(identity=ident, expires=180)
        policy = dict(schemaVersion=2, server="sample", revision=2, validUntil=200, leases=[row])
        self.assertEqual(active_leases(policy, "sample", 1, 100), {ident: 180})
        for change in [dict(revision=1), dict(leases=[row, row]), dict(server="other"),
                       dict(validUntil=230), dict(leases=[dict(row, expires=100)])]:
            with self.assertRaises(ValueError):
                active_leases(dict(policy, **change), "sample", 1, 100)

    def test_workflow_notices(self):
        from coapi.community.activity import render
        def event(value):
            data = dict(id=value, run_number=3, run_attempt=2, conclusion="success", name="@everyone")
            return render(dict(repo=dict(id=9, name="example/project"), public=True,
                               type="WorkflowRun", payload=data), "example/project", 9)
        self.assertIn("Run #3 (attempt 2) passed", event(321))
        self.assertNotIn("@", event(321))
        for invalid in (True, -1, "7", 10**18, None):
            self.assertIsNone(event(invalid))
