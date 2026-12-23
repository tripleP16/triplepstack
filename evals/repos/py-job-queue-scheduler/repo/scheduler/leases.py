"""Lease expiry sweep helpers."""
from scheduler.models import Job
from scheduler.store import JobStore


def reclaim_expired_leases(store: JobStore, now: float) -> list[Job]:
    """Return jobs whose leases expired back to the queue."""
    reclaimed: list[Job] = []
    for job in store.all_jobs():
        if job.status == "running" and job.lease_expires_at is not None and job.lease_expires_at <= now:
            job.status = "queued"
            job.worker_id = None
            job.lease_expires_at = None
            job.history.append(f"reclaimed@{now}")
            reclaimed.append(job)
    return reclaimed
