"""Lease expiry sweep helpers with dead-letter routing."""
from scheduler.models import Job
from scheduler.store import JobStore


def reclaim_expired_leases(store: JobStore, now: float) -> list[Job]:
    """Reclaim expired running leases, moving exhausted jobs permanently to dead_letter."""
    reclaimed: list[Job] = []
    for job in store.all_jobs():
        if job.status == "running" and job.lease_expires_at is not None and job.lease_expires_at <= now:
            job.worker_id = None
            job.lease_expires_at = None
            if job.attempts >= job.max_attempts:
                job.status = "dead_letter"
                job.history.append(f"dead_letter_lease_expired@{now}")
            else:
                job.status = "queued"
                job.history.append(f"reclaimed@{now}")
            reclaimed.append(job)
    return reclaimed
