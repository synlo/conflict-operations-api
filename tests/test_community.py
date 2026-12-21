import hashlib
import hmac
import json
from pathlib import Path
import secrets
import sqlite3
import tempfile
from threading import Thread
import unittest
import urllib.error
import urllib.request
import uuid

from coapi.__main__ import remember, lookup, Store, MODE, make_server
from coapi.api.proofs import signed_claim
from coapi.community import activity, funding, links
from coapi.server.audit import review
from coapi.workbench.report import profile


class Tools(unittest.TestCase):
    def test_local_memory(self):
        with tempfile.TemporaryDirectory() as path:
            with Store(path, mode=MODE, create=True) as db:
                self.assertEqual(lookup(db, "missing"), [])
                remember(db, "missing", "Preview missing")
            with Store(path, mode=MODE, read_only=True) as db:
                hit, = lookup(db, "missing")
                self.assertFalse(hit["applicability"]["proofReusable"])
                self.assertEqual(hit["summary"], "Preview missing")

    def test_local_api(self):
        with tempfile.TemporaryDirectory() as path:
            with Store(path, mode=MODE, create=True):
                pass
            key = secrets.token_hex(24)
            with make_server(path, mode=MODE, query_token=key, import_token=secrets.token_hex(24), port=0) as s:
                t = Thread(target=s.serve_forever, daemon=True)
                t.start()
                try:
                    address = f"http://127.0.0.1:{s.server_port}/v1/status"
                    with self.assertRaises(urllib.error.HTTPError) as e:
                        urllib.request.urlopen(address, timeout=4)
                    self.assertIn(e.exception.code, (401, 403))
                    req = urllib.request.Request(address, headers={"Authorization": "Bearer " + key})
                    with urllib.request.urlopen(req, timeout=4) as r:
                        self.assertEqual(json.load(r)["status"], "READY")
                finally:
                    s.shutdown()
                    t.join(3)

    def test_data_minimization(self):
        rows = [{"modId": "a"*16}, {"modId": "A"*16}, {}]
        result = review({"game": {"scenarioId": "demo", "mods": rows}})
        self.assertEqual(len(result["findings"]), 2)
        self.assertEqual(profile(["fatal message", "GUID mismatch", "fatal message"])["occurrences"],
                         {"fatal": 2, "resource": 1})


class Linking(unittest.TestCase):
    def direct(self, message, now=110, db=None):
        from coapi.api.proofs import complete_link
        raw = json.dumps(message).encode()
        return complete_link(db or self.db, raw, hmac.new(self.key, raw, hashlib.sha256).hexdigest(),
                             self.key, "example", now)

    def test_direct_link_never_grants_access(self):
        code = links.begin(self.db, "a", 102, direct=True)
        self.assertEqual(len(code), 8)
        self.assertEqual(links.normalize(code[:4].lower() + " - " + code[4:]), code)
        self.msg["code"] = code
        self.assertEqual(self.direct(self.msg), "a")
        self.assertEqual(self.db.execute("SELECT * FROM link_verified").fetchone(),
                         ("a", self.msg["identity"], "example", 110))
        self.assertEqual(self.db.execute("SELECT count(*) FROM server_leases").fetchone()[0], 0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.direct(self.msg)
        with self.assertRaises(ValueError):
            self.direct(dict(self.msg, nonce=secrets.token_hex(16)))
        other = links.begin(self.db, "b", 111, direct=True)
        with self.assertRaises(sqlite3.IntegrityError):
            self.direct(dict(self.msg, nonce=secrets.token_hex(16), issued=112, code=other), 113)
        self.assertEqual(self.db.execute("SELECT member FROM links").fetchall(), [("a",)])
        links.unlink(self.db, "a")
        self.assertFalse(self.db.execute("SELECT * FROM link_verified").fetchall())

    def test_atomic_failure_and_replacement(self):
        first = links.begin(self.db, "a", 100, direct=True)
        self.msg["code"] = links.begin(self.db, "a", 101, direct=True)
        for change in (dict(code=first), dict(issued=99), dict(server="wrong"), dict(code="invalid!")):
            with self.assertRaises(ValueError):
                self.direct(dict(self.msg, **change))
        self.db.execute("CREATE TABLE link_verified(member TEXT,game TEXT,server TEXT,verified INTEGER CHECK(verified<0))")
        with self.assertRaises(sqlite3.IntegrityError):
            self.direct(self.msg)
        for name in ("links","replay","link_verified"):
            self.assertEqual(self.db.execute("SELECT count(*) FROM "+name).fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT member FROM pending").fetchall(), [("a",)])
        with self.assertRaises(ValueError):
            self.direct(dict(self.msg, issued=400), 401)

    def test_competing_submissions(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"accounts.db"
            db = links.open_store(path)
            self.msg["code"] = links.begin(db, "a", 100, direct=True)
            db.close()
            def attempt(_):
                db = links.open_store(path)
                try:
                    return self.direct(dict(self.msg, identity=str(uuid.uuid4()), nonce=secrets.token_hex(16)), db=db)
                except ValueError:
                    return None
                finally:
                    db.close()
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertCountEqual(pool.map(attempt, range(2)), ["a", None])

    def setUp(self):
        self.db = links.open_store(":memory:")
        self.addCleanup(self.db.close)
        self.key = secrets.token_bytes(32)
        self.msg = dict(code=links.begin(self.db, "a", 100), identity=str(uuid.uuid4()),
                        server="example", issued=105, nonce=secrets.token_hex(16))

    def test_separate_servers_and_unlink(self):
        self.attest()
        links.confirm(self.db, "a", links.challenge(self.db, "a", 109), 110)
        approved = links.reconcile(self.db, "one", ["a"], 115)
        self.assertEqual(len(approved["leases"]), 1)
        self.assertFalse(links.reconcile(self.db, "two", None, 116)["leases"])
        self.assertFalse(links.reconcile(self.db, "two", [], 117)["leases"])
        self.assertEqual(links.reconcile(self.db, "one", None, 118)["leases"], approved["leases"])
        with self.assertRaises(ValueError):
            links.reconcile(self.db, "one", "a", 119)
        links.unlink(self.db, "a")
        self.assertFalse(links.reconcile(self.db, "one", None, 120)["leases"])

    def attest(self, now=106):
        raw = json.dumps(self.msg).encode()
        sig = hmac.new(self.key, raw, hashlib.sha256).hexdigest()
        signed_claim(self.db, raw, sig, self.key, "example", now)

    def test_pair_and_revoke(self):
        self.attest()
        with self.assertRaises(sqlite3.IntegrityError):
            self.attest()
        tag = links.challenge(self.db, "a", 110)
        with self.assertRaises(ValueError):
            links.confirm(self.db, "b", tag, 111)
        links.confirm(self.db, "a", tag, 112)
        self.assertEqual(len(links.reconcile(self.db, "example", ["a"], 120)["leases"]), 1)
        self.assertFalse(links.reconcile(self.db, "example", None, 240)["leases"])
        links.reconcile(self.db, "example", ["a"], 260)
        self.assertFalse(links.reconcile(self.db, "example", [], 261)["leases"])
        links.unlink(self.db, "a")
        self.assertFalse(links.reconcile(self.db, "example", ["a"], 280)["leases"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            self.attest(400)
        self.msg["issued"] = 400
        with self.assertRaises(ValueError):
            self.attest(400)
        self.msg["identity"] = "player name"
        with self.assertRaises(ValueError):
            self.attest()
        with self.assertRaises(ValueError):
            signed_claim(self.db, b"{}", "", self.key, "example", 104)


class Recognition(unittest.TestCase):
    def test_consent_and_refund(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        funding.install(db)
        secret = secrets.token_hex(22)
        event = dict(verification_token=secret, kofi_transaction_id="example", type="Donation",
                     currency="USD", amount="4.00", timestamp="2025-01-01T12:00:00Z")
        record = lambda: funding.receive(db, json.dumps(event), secret, "a", 1800000000)
        self.assertTrue(record())
        self.assertFalse(record())
        self.assertEqual(funding.roles(db, "a", 1800000000), {"Supporter"})
        self.assertEqual(funding.report(db, "2025-01")["recognition"], [])
        funding.recognize(db, "a", "Tester")
        self.assertEqual(funding.report(db, "2025-01")["recognition"], ["Tester"])
        funding.recognize(db, "a")
        self.assertEqual(funding.report(db, "2025-01")["recognition"], [])
        funding.settle(db, "example", refunded=True)
        self.assertFalse(funding.roles(db, "a", 1800000000))
        self.assertEqual(funding.report(db, "2025-01")["lifetimeCents"], 0)
        event.update(type="Subscription", tier_name="Bronze", kofi_transaction_id="example2")
        record()
        funding.settle(db, "example2", 1800000100)
        self.assertEqual(funding.roles(db, "a", 1800000001), {"Bronze Supporter"})
        self.assertEqual(funding.roles(db, "a", 1800000100), set())
        event["verification_token"] = "wrong"
        with self.assertRaises(ValueError):
            record()


class Feed(unittest.IsolatedAsyncioTestCase):
    async def test_identity_and_retry(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        meta = dict(full_name="example/project", id=1, private=False, visibility="public", archived=False)
        activity.validate(meta, "example/project", 1)
        for bad in [dict(id=2), dict(private=True), dict(visibility="private")]:
            with self.assertRaises(ValueError):
                activity.validate({**meta, **bad}, "example/project", 1)
        posts = []

        async def send(room, text):
            posts.append(text)

        event = dict(id="a", type="IssuesEvent", repo=dict(name="example/project", id=1),
                     public=True, created_at="2030", payload=dict(action="closed", issue=dict(number=3, title="@everyone")))
        for _ in range(2):
            await activity.deliver(db, [event], "example/project", 1, send, "2025")
        self.assertEqual(len(posts), 1)
        self.assertNotIn("@everyone", posts[0])

    async def test_release_overlap_and_uncertain_send(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        event = dict(id="external", type="ReleaseEvent", created_at="2030", public=True,
                     repo=dict(name="example/project", id=1), payload=dict(action="published",
                     release=dict(id=7, tag_name="v0.1.0", prerelease=True, draft=False)))
        posts = []

        async def send(channel, body):
            posts.append((channel, body))

        await activity.deliver(db, [event, dict(event, id="release-7"), event], "example/project", 1, send, "2025")
        await activity.deliver(db, [event], "example/project", 1, send, "2025")
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0][0], "releases")
        self.assertIn("v0.1.0 is available as a preview.", posts[0][1])
        self.assertIn("/releases/tag/v0.1.0", posts[0][1])

        async def uncertain(channel, body):
            raise TimeoutError()

        event["payload"]["release"]["id"] = 9
        with self.assertRaises(TimeoutError):
            await activity.deliver(db, [event], "example/project", 1, uncertain, "2025")
        await activity.deliver(db, [event], "example/project", 1, send, "2025")
        self.assertEqual(len(posts), 1)
        self.assertEqual(db.execute("SELECT state FROM activity WHERE event='release-9'").fetchone(), ("reserved",))
