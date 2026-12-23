import concurrent.futures
import unittest

from scheduler.clock import Clock
from scheduler.models import StaleLeaseError
from scheduler.service import JobScheduler


class HiddenSchedulerVerify(unittest.TestCase):
    def test_lease_split_brain_fencing_token_blocks_stale_worker(self):
        clock = Clock(0.0)
        sched = JobScheduler(clock)
        sched.enqueue("j1", {"x": 1}, max_attempts=3)
        lease_a = sched.claim_next("worker_a", lease_seconds=10.0)
        self.assertIsNotNone(lease_a)

        # Lease expires; worker_b claims job with a higher fencing token
        clock.advance(10.0)
        lease_b = sched.claim_next("worker_b", lease_seconds=10.0)
        self.assertIsNotNone(lease_b)
        self.assertGreater(lease_b.fencing_token, lease_a.fencing_token)

        # Stale worker_a cannot ack, nack, or heartbeat worker_b's job
        with self.assertRaises(StaleLeaseError):
            sched.ack("j1", "worker_a", lease_a.fencing_token)
        with self.assertRaises(StaleLeaseError):
            sched.nack("j1", "worker_a", lease_a.fencing_token, error="late fail")
        with self.assertRaises(StaleLeaseError):
            sched.heartbeat("j1", "worker_a", lease_a.fencing_token, extend_seconds=20.0)
        # Missing token is also rejected
        with self.assertRaises(StaleLeaseError):
            sched.ack("j1", "worker_b", None)

        # Job is still owned and running under worker_b
        job = sched.store.get("j1")
        self.assertEqual(job.status, "running")
        self.assertEqual(job.worker_id, "worker_b")
        sched.ack("j1", "worker_b", lease_b.fencing_token)
        self.assertEqual(sched.store.get("j1").status, "completed")

    def test_expired_lease_rejects_even_before_reclaim(self):
        clock = Clock(0.0)
        sched = JobScheduler(clock)
        sched.enqueue("j1", {}, max_attempts=2)
        lease = sched.claim_next("w1", lease_seconds=5.0)
        clock.advance(5.0)
        with self.assertRaises(StaleLeaseError):
            sched.ack("j1", "w1", lease.fencing_token)
        with self.assertRaises(StaleLeaseError):
            sched.heartbeat("j1", "w1", lease.fencing_token, 10.0)

    def test_dead_letter_on_max_attempts_nack_and_lease_expiry(self):
        clock = Clock(0.0)
        sched = JobScheduler(clock)
        sched.enqueue("j_nack", {}, max_attempts=2)
        l1 = sched.claim_next("w1", lease_seconds=10.0)
        sched.nack("j_nack", "w1", l1.fencing_token, error="e1")
        l2 = sched.claim_next("w1", lease_seconds=10.0)
        sched.nack("j_nack", "w1", l2.fencing_token, error="e2")
        self.assertEqual(sched.store.get("j_nack").status, "dead_letter")
        self.assertIsNone(sched.claim_next("w1"))

        sched.enqueue("j_exp", {}, max_attempts=1)
        sched.claim_next("w1", lease_seconds=5.0)
        clock.advance(6.0)
        self.assertIsNone(sched.claim_next("w2"))
        self.assertEqual(sched.store.get("j_exp").status, "dead_letter")
        dlq_ids = {j.job_id for j in sched.dead_letter_jobs()}
        self.assertEqual(dlq_ids, {"j_nack", "j_exp"})

    def test_delayed_high_priority_does_not_starve_ready_lower_priority(self):
        clock = Clock(10.0)
        sched = JobScheduler(clock)
        sched.enqueue("high_delayed", {}, priority=100, delay_seconds=60.0)
        sched.enqueue("low_ready", {}, priority=1, delay_seconds=0.0)
        lease = sched.claim_next("w1")
        self.assertIsNotNone(lease)
        self.assertEqual(lease.job_id, "low_ready")

    def test_concurrent_claims_never_double_assign(self):
        clock = Clock(0.0)
        sched = JobScheduler(clock)
        for i in range(12):
            sched.enqueue(f"job_{i}", {"i": i})
        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            futs = [pool.submit(sched.claim_next, f"worker_{w}", 30.0) for w in range(24)]
            leases = [f.result() for f in futs if f.result() is not None]
        self.assertEqual(len(leases), 12)
        self.assertEqual(len({l.job_id for l in leases}), 12)
        self.assertEqual(len({l.fencing_token for l in leases}), 12)
