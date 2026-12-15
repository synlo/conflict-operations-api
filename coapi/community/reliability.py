"""Independent task supervision and crash-safe JSON snapshots. Standard library only."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import time


def atomic(path, data):
    path = Path(path)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
        if os.name == 'posix':
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
    finally:
        Path(temporary).unlink(missing_ok=True)


def load_state(path, valid=lambda obj: isinstance(obj, dict)):
    path = Path(path)
    for candidate in (path, path.with_suffix(".previous")):
        try:
            obj = json.loads(candidate.read_bytes())
            if valid(obj):
                return obj
        except (OSError, ValueError, TypeError):
            continue
    if path.exists() or path.with_suffix(".previous").exists():
        raise ValueError("NO_VALID_STATE")
    return {}


def persist(path, state, valid=lambda obj: isinstance(obj, dict)):
    path = Path(path)
    if not valid(state):
        raise ValueError("INVALID_STATE")
    data = json.dumps(state, allow_nan=False, separators=(",", ":")).encode()
    if path.exists():
        try:
            old = path.read_bytes()
            if valid(json.loads(old)):
                atomic(path.with_suffix(".previous"), old)
        except (ValueError, TypeError):
            pass
    atomic(path, data)


def stale(stamp, seconds, now):
    return type(stamp) not in (int, float) or not 0 <= now - stamp <= seconds


async def supervise(name, start, stopped, status, sleep=asyncio.sleep):
    """Retry one worker only, retaining failure counts. Cancellation propagates."""
    row = status.setdefault(name, {})
    streak = 0
    while not stopped():
        began = time.monotonic()
        row.update(state="running", started=int(time.time()))
        try:
            await start()
            if stopped():
                return
            raise RuntimeError("UNEXPECTED_EXIT")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if stopped():
                return
            streak = 1 if time.monotonic() - began >= 300 else streak + 1
            delay = min(300, 5 * 2 ** min(streak - 1, 6))
            row.update(state="retrying", failed=int(time.time()), error=type(exc).__name__,
                       failures=row.get("failures", 0) + 1, retry=int(time.time()) + delay)
            await sleep(delay)


async def isolated(records, label, work, timeout=40):
    """One failed dependency cannot prevent the next job from running."""
    row = records.setdefault(label, {})
    row.update(attempt=int(time.time()))
    try:
        await asyncio.wait_for(work(), timeout)
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        row.update(error=type(exc).__name__, failures=row.get("failures", 0) + 1,
                   consecutive=row.get("consecutive", 0) + 1)
        return False
    row.update(success=int(time.time()), consecutive=0)
    row.pop("error", None)
    return True
