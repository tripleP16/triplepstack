"""Job and lease domain models."""
from dataclasses import dataclass, field
from typing import Any, Optional


class StaleLeaseError(ValueError):
    """Raised when a worker operates on an expired, replaced, or non-owned job lease."""


@dataclass
class Job:
    job_id: str
    payload: dict[str, Any]
    priority: int = 0
    run_at: float = 0.0
    max_attempts: int = 3
    attempts: int = 0
    status: str = "queued"
    worker_id: Optional[str] = None
    lease_expires_at: Optional[float] = None
    fencing_token: int = 0
    last_error: str = ""
    history: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Lease:
    job_id: str
    worker_id: str
    fencing_token: int
    expires_at: float
