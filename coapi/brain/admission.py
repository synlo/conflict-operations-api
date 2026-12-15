"""Disabled-by-default participation in existing VPS leases, never a new queue."""
from contextlib import contextmanager
from pathlib import Path
import shutil
import sys
import time

from .contracts import require, sha

_quarantined_leases = {}


class ResourceLease:
    def __init__(self, *, enabled=False, staging_root=str(Path.home() / ".coapi"), state_root=str(Path.home() / ".coapi" / "brain"), seconds=120):
        require(type(enabled) is bool and type(seconds) is int and 1 <= seconds <= 900, "LEASE_CONFIG")
        self.enabled = enabled
        self.staging = Path(staging_root)
        self.state = Path(state_root)
        self.seconds = seconds
        self.owner = None
        self.deadline = None
        self.worker_drained = True
        self._worker_owner = None
        self._artifact_sha = None

    def check(self):
        require(self.enabled and sys.platform == "linux", "SHARED_CAPACITY_NOT_COORDINATED")
        require(not (self.staging / "quiet.request").exists(), "NATIVE_QUIET_WINDOW")
        if self.deadline is not None: require(time.monotonic() < self.deadline, "WORKER_DEADLINE")
        memory = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        reserve = 16 if self.deadline is None else 8
        require(int(memory["MemAvailable"].split()[0]) * 1024 >= reserve * 1024**3, "MEMORY_RESERVE")
        require(shutil.disk_usage(self.state).free >= 8 * 1024**3, "DISK_RESERVE")

    def __enter__(self):
        require(self.owner is None, "LEASE_ALREADY_OWNED")
        self.deadline = None
        self.check()
        # Installation must pre-provision these shared lock files and permissions.
        # Never create or replace a release-owned lock from this component.
        for name in ("measurement.lock", "background-0.lock", "background-1.lock"):
            p = self.staging / name
            require(p.is_file() and not p.is_symlink(), "SHARED_LOCK_NOT_PROVISIONED")
        from .framework_modules import qualification_module
        lock_context = qualification_module("staging_lanes").background_slot(self.staging)
        lock_context.__enter__()
        self.owner = lock_context
        self.deadline = time.monotonic() + self.seconds
        try: self.check()
        except BaseException:
            try: self.owner.__exit__(*sys.exc_info())
            finally:
                self.owner = None
                self.deadline = None
            raise
        return self

    def __exit__(self, *args):
        if self.owner:
            if not self.worker_drained:
                # Retain the actual lock context after an uncertain worker exit.
                # Only explicit owner reconciliation may release it. A process
                # crash still requires canonical owner reconciliation externally.
                _quarantined_leases[id(self)] = self
                require(False, "WORKER_DRAIN_UNKNOWN_LEASE_QUARANTINED")
            self.owner.__exit__(*args); self.owner = None
            self.deadline = None
            self._worker_owner = None
            self._artifact_sha = None
            _quarantined_leases.pop(id(self), None)

    def release_after_reconciliation(self, worker_owner):
        require(id(self) in _quarantined_leases, "LEASE_NOT_QUARANTINED")
        require(worker_owner is self._worker_owner, "RECONCILIATION_OWNER_MISMATCH")
        worker_owner.verify(self._artifact_sha)
        require(worker_owner.drain_and_verify(timeout_seconds=5) is True, "WORKER_DRAIN_UNPROVED")
        self.worker_drained = True
        self.__exit__(None, None, None)


@contextmanager
def owned_job(lease, worker_owner, artifact_sha, timeout_seconds):
    """Keep admission until the qualified owner positively verifies worker exit."""
    require(isinstance(lease, ResourceLease) and worker_owner is not None, "OWNED_JOB_CONTRACT")
    sha(artifact_sha)
    with lease:
        lease._worker_owner = worker_owner
        lease._artifact_sha = artifact_sha
        lease.worker_drained = False
        try:
            worker_owner.verify(artifact_sha)
            with worker_owner.cancellation_guard(lease, timeout_seconds=timeout_seconds):
                yield
                lease.check()
        finally:
            require(worker_owner.drain_and_verify(timeout_seconds=5) is True, "WORKER_DRAIN_UNPROVED")
            lease.worker_drained = True


def require_vps_root(root):
    require(sys.platform == "linux", "REAL_DATA_VPS_ONLY")
    path = Path(root).resolve()
    require(path.is_relative_to(Path(str(Path.home() / ".coapi" / "brain"))), "VPS_STATE_ROOT_REQUIRED")
