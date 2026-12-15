import asyncio
import sqlite3
import tempfile
from pathlib import Path
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from coapi.community import activity as a, reliability as r


class TestOperations(IsolatedAsyncioTestCase):
    def test_previous_state_and_bad_input(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "status.json"
            r.persist(target, {"state": "first"})
            r.persist(target, {"state": "second"})
            target.write_bytes(b"{")
            self.assertEqual(r.load_state(target), {"state": "first"})
            target.with_suffix(".previous").write_bytes(b"[]")
            with self.assertRaises(ValueError):
                r.load_state(target)
            self.assertTrue(r.stale(101, 10, 100))
            self.assertTrue(r.stale(None, 10, 100))
            self.assertFalse(r.stale(91, 10, 100))

    async def test_bounded_worker_and_independent_jobs(self):
        status = {}
        retries = []
        async def fail():
            raise OSError("private details")
        async def delay(seconds):
            retries.append(seconds)
        await r.supervise("hub", fail, lambda: len(retries) >= 9, status, delay)
        self.assertEqual(retries[:3], [5, 10, 20])
        self.assertEqual(max(retries), 300)
        self.assertFalse(await r.isolated(status, "one", fail))
        self.assertTrue(await r.isolated(status, "two", AsyncMock()))
        self.assertNotIn("private details", str(status))
        with self.assertRaises(asyncio.CancelledError):
            await r.isolated(status, "two", AsyncMock(side_effect=asyncio.CancelledError()))

    def test_bursts_and_missing_cursor(self):
        get = lambda url: [{"id": x} for x in (range(100, 200) if "page=2" in url else range(100))]
        rows, cursor, gap = a.collect_pages(get, "/events", None, "163")
        self.assertEqual((len(rows), cursor, gap), (200, "0", False))
        self.assertTrue(a.collect_pages(get, "/events", None, "999")[2])

    async def test_unsent_and_single_delivery(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        event = dict(id="1", type="PushEvent", public=True, created_at="2030",
                     repo=dict(id=1, name="example/tools"), payload=dict(ref="refs/heads/main"))
        with self.assertRaises(a.Unsent):
            await a.deliver(db,[event],"example/tools",1,AsyncMock(side_effect=a.Unsent()),"2025")
        send = AsyncMock()
        for _ in range(2):
            await a.deliver(db,[event],"example/tools",1,send,"2025")
        send.assert_awaited_once()
