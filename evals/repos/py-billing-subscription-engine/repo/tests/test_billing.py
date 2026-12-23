import unittest

from billing.models import Coupon, Plan
from billing.service import BillingService


class TestBillingBasic(unittest.TestCase):
    def setUp(self):
        self.svc = BillingService()
        self.svc.register_plan(Plan("starter", "Starter", 2000, 30))
        self.svc.register_plan(Plan("pro", "Pro", 5000, 30))
        self.svc.register_coupon(Coupon("SAVE10", percent_off=10))

    def test_generate_invoice_with_coupon(self):
        self.svc.create_subscription("sub_1", "tenant_a", "starter", ["SAVE10"])
        inv = self.svc.generate_invoice("sub_1")
        self.assertEqual(inv.subtotal_cents, 2000)
        self.assertEqual(inv.discount_cents, 200)
        self.assertEqual(inv.total_cents, 1800)

    def test_basic_webhook_payment(self):
        self.svc.create_subscription("sub_1", "tenant_a", "starter")
        inv = self.svc.generate_invoice("sub_1")
        res = self.svc.webhooks.process_payment_webhook("evt_1", inv.invoice_id, 2000)
        self.assertEqual(res["status"], "paid")
        self.assertEqual(res["paid_cents"], 2000)

    def test_basic_proration_upgrade(self):
        self.svc.create_subscription("sub_1", "tenant_a", "starter")
        inv = self.svc.change_plan("tenant_a", "sub_1", "pro", remaining_days=15)
        self.assertEqual(inv.subtotal_cents, 1500)


if __name__ == "__main__":
    unittest.main()
