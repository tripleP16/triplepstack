"""Job queue scheduler service."""
from typing import Any, Optional

from scheduler.clock import Clock
from scheduler.leases import reclaim_expired_leases
from scheduler.models import Job, Lease
from scheduler.store import JobStore


class JobScheduler:
    def __init__(self, clock: Optional[Clock] = None) -> None:
        self.clock = clock or Clock()
        self.store = JobStore()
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
        job = Job(
            job_id=job_id,
            payload=dict(payload),
            priority=priority,
            run_at=self.clock.now() + max(0.0, delay_seconds),
            max_attempts=max_attempts,
        )
        return self.store.put(job)

    def sweep_expired(self) -> list[Job]:
        return reclaim_expired_leases(self.store, self.clock.now())

    def claim_next(self, worker_id: str, lease_seconds: float = 30.0) -> Optional[Lease]:
        if not worker_id:
            raise ValueError("worker_id is required")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        self.sweep_expired()
        queued = [j for j in self.store.all_jobs() if j.status == "queued"]
        if not queued:
            return None
        queued.sort(key=lambda j: (-j.priority, j.run_at, j.job_id))
        top = queued[0]
        if top.run_at > self.clock.now():
            return None
        self._token_seq += 1
        top.status = "running"
        top.worker_id = worker_id
        top.attempts += 1
        top.fencing_token = self._token_seq
        top.lease_expires_at = self.clock.now() + lease_seconds
        return Lease(
            job_id=top.job_id,
            worker_id=worker_id,
            fencing_token=top.fencing_token,
            expires_at=top.lease_expires_at,
        )

    def heartbeat(self, job_id: str, worker_id: str, fencing_token: Optional[int] = None, extend_seconds: float = 30.0) -> Lease:
        job = self.store.get(job_id)
        if job is None:
            raise KeyError(job_id)
        job.lease_expires_at = self.clock.now() + extend_seconds
        return Lease(job_id=job.job_id, worker_id=worker_id, fencing_token=job.fencing_token, expires_at=job.lease_expires_at)

    def ack(self, job_id: str, worker_id: str, fencing_token: Optional[int] = None) -> Job:
        job = self.store.get(job_id)
        if job is None:
            raise KeyError(job_id)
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
        job = self.store.get(job_id)
        if job is None:
            raise KeyError(job_id)
        job.last_error = error
        job.status = "queued"
        job.worker_id = None
        job.lease_expires_at = None
        job.run_at = self.clock.now() + max(0.0, retry_delay)
        return job

    def dead_letter_jobs(self) -> list[Job]:
        return [j for j in self.store.all_jobs() if j.status == "dead_letter"]
