import unittest

from scheduler.clock import Clock
from scheduler.service import JobScheduler


class TestSchedulerBasic(unittest.TestCase):
    def test_enqueue_claim_and_ack(self):
        clock = Clock(100.0)
        sched = JobScheduler(clock)
        sched.enqueue("j1", {"task": "email"}, priority=5)
        lease = sched.claim_next("w1", lease_seconds=10.0)
        self.assertIsNotNone(lease)
        self.assertEqual(lease.job_id, "j1")
        job = sched.ack("j1", "w1", lease.fencing_token)
        self.assertEqual(job.status, "completed")


if __name__ == "__main__":
    unittest.main()
