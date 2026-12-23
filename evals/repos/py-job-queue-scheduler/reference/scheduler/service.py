"""Thread-safe job queue scheduler service with fencing tokens and DLQ."""
import threading
from typing import Any, Optional

from scheduler.clock import Clock
from scheduler.leases import reclaim_expired_leases
from scheduler.models import Job, Lease, StaleLeaseError
from scheduler.store import JobStore


class JobScheduler:
    def __init__(self, clock: Optional[Clock] = None) -> None:
        self.clock = clock or Clock()
        self.store = JobStore()
        self._lock = threading.Lock()
        self._token_seq = 0

    def enqueue(
        self,
        job_id: str,
        payload: dict[str, Any],
        priority: int = 0,
        delay_seconds: float = 0.0,
        max_attempts: int = 3,
    ) -> Job:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        with self._lock:
            job = Job(
                job_id=job_id,
                payload=dict(payload),
                priority=priority,
                run_at=self.clock.now() + max(0.0, delay_seconds),
                max_attempts=max_attempts,
            )
            return self.store.put(job)

    def sweep_expired(self) -> list[Job]:
        with self._lock:
            return reclaim_expired_leases(self.store, self.clock.now())

    def claim_next(self, worker_id: str, lease_seconds: float = 30.0) -> Optional[Lease]:
        if not worker_id:
            raise ValueError("worker_id is required")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        with self._lock:
            now = self.clock.now()
            reclaim_expired_leases(self.store, now)
            ready = [j for j in self.store.all_jobs() if j.status == "queued" and j.run_at <= now]
            if not ready:
                return None
            ready.sort(key=lambda j: (-j.priority, j.run_at, j.job_id))
            top = ready[0]
            self._token_seq += 1
            top.status = "running"
            top.worker_id = worker_id
            top.attempts += 1
            top.fencing_token = self._token_seq
            top.lease_expires_at = now + lease_seconds
            return Lease(
                job_id=top.job_id,
                worker_id=worker_id,
                fencing_token=top.fencing_token,
                expires_at=top.lease_expires_at,
            )

    def _require_valid_lease(self, job_id: str, worker_id: str, fencing_token: Optional[int], now: float) -> Job:
        job = self.store.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if (
            job.status != "running"
            or job.worker_id != worker_id
            or fencing_token is None
            or job.fencing_token != fencing_token
            or job.lease_expires_at is None
            or job.lease_expires_at <= now
        ):
            raise StaleLeaseError(f"stale lease for job {job_id} worker={worker_id} token={fencing_token}")
        return job

    def heartbeat(self, job_id: str, worker_id: str, fencing_token: Optional[int] = None, extend_seconds: float = 30.0) -> Lease:
        if extend_seconds <= 0:
            raise ValueError("extend_seconds must be positive")
        with self._lock:
            now = self.clock.now()
            job = self._require_valid_lease(job_id, worker_id, fencing_token, now)
            job.lease_expires_at = now + extend_seconds
            return Lease(job_id=job.job_id, worker_id=worker_id, fencing_token=job.fencing_token, expires_at=job.lease_expires_at)

    def ack(self, job_id: str, worker_id: str, fencing_token: Optional[int] = None) -> Job:
        with self._lock:
            now = self.clock.now()
            job = self._require_valid_lease(job_id, worker_id, fencing_token, now)
            job.status = "completed"
            job.worker_id = None
            job.lease_expires_at = None
            return job

    def nack(
        self,
        job_id: str,
        worker_id: str,
        fencing_token: Optional[int] = None,
        error: str = "",
        retry_delay: float = 0.0,
    ) -> Job:
        with self._lock:
            now = self.clock.now()
            job = self._require_valid_lease(job_id, worker_id, fencing_token, now)
            job.last_error = error
            job.worker_id = None
            job.lease_expires_at = None
            if job.attempts >= job.max_attempts:
                job.status = "dead_letter"
                job.history.append(f"dead_letter_nack@{now}")
            else:
                job.status = "queued"
                job.run_at = now + max(0.0, retry_delay)
            return job

    def dead_letter_jobs(self) -> list[Job]:
        with self._lock:
            return [j for j in self.store.all_jobs() if j.status == "dead_letter"]
