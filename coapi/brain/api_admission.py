"""Short cooperative API budget using the native worker's existing lock namespace."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import sys
import time

from .admission import ResourceLease
from .contracts import BrainError, require


class ApiUnavailable(BrainError):
    pass


class ApiBudget:
    def __init__(self, *, mode, state):
        self.mode = mode; self.state = Path(state); self.deadline = time.monotonic() + 2
    def check(self):
        if time.monotonic() >= self.deadline: raise ApiUnavailable("API_DEADLINE")
        if self.mode == "VERIFIED_EXPORT":
            require(sys.platform == "linux", "REAL_DATA_VPS_ONLY")
            if Path(str(Path.home() / ".coapi" / "quiet.request")).exists(): raise ApiUnavailable("NATIVE_QUIET_WINDOW")
            memory = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
            if int(memory["MemAvailable"].split()[0])*1024 < 8*1024**3: raise ApiUnavailable("MEMORY_RESERVE")
            if shutil.disk_usage(self.state).free < 8*1024**3: raise ApiUnavailable("DISK_RESERVE")
    def progress(self):
        try: self.check(); return 0
        except BrainError: return 1


@contextmanager
def api_window(mode, state):
    budget = ApiBudget(mode=mode, state=state)
    if mode == "SYNTHETIC":
        budget.check(); yield budget; budget.check()
        return
    class ApiLease(ResourceLease):
        def check(self): budget.check()
    try:
        with ApiLease(enabled=True, state_root=state, seconds=2):
            budget.check(); yield budget; budget.check()
    except BlockingIOError as exc:
        raise ApiUnavailable("API_ADMISSION_BUSY") from exc
    except ValueError as exc:
        if str(exc).startswith(("WORKER_", "SHARED_LOCK_")):
            raise ApiUnavailable("API_ADMISSION_BUSY") from exc
        raise
