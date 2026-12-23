import concurrent.futures
import unittest
from datetime import datetime, timedelta, timezone

from billing.coupons import apply_coupons
from billing.models import Coupon, Plan
from billing.proration import calculate_proration_cents
from billing.service import BillingService


class HiddenBillingVerify(unittest.TestCase):
    def setUp(self):
        self.svc = BillingService()
        self.p1 = Plan("basic", "Basic", 1001, 30)
        self.p2 = Plan("pro", "Pro", 3002, 30)
        self.svc.register_plan(self.p1)
        self.svc.register_plan(self.p2)

    def test_tenant_isolation_get_and_export(self):
        self.svc.create_subscription("s1", "t_alpha", "basic")
        self.svc.create_subscription("s2", "t_beta", "pro")
        inv_a = self.svc.generate_invoice("s1")
        inv_b = self.svc.generate_invoice("s2")
        self.assertEqual(self.svc.get_invoice("t_alpha", inv_a.invoice_id)["tenant_id"], "t_alpha")
        for bad_actor in (None, "", "t_beta"):
            with self.assertRaises(PermissionError):
                self.svc.get_invoice(bad_actor, inv_a.invoice_id)
        with self.assertRaises(PermissionError):
            self.svc.export_tenant_invoices(None)
        with self.assertRaises(PermissionError):
            self.svc.export_tenant_invoices("t_alpha", target_tenant_id="t_beta")
        exported = self.svc.export_tenant_invoices("t_alpha")
        self.assertEqual([r["invoice_id"] for r in exported], [inv_a.invoice_id])
        self.assertNotIn(inv_b.invoice_id, [r["invoice_id"] for r in exported])

    def test_exact_decimal_proration_and_validation(self):
        # (2001 * 15) / 30 = 1000.5 -> ROUND_HALF_UP -> 1001 (Python float round() gives 1000!)
        self.assertEqual(calculate_proration_cents(self.p1, self.p2, 15, 30), 1001)
        self.assertEqual(calculate_proration_cents(self.p2, self.p1, 15, 30), -1001)
        self.assertEqual(calculate_proration_cents(self.p1, self.p1, 15, 30), 0)
        self.assertEqual(calculate_proration_cents(self.p1, self.p2, 0, 30), 0)
        for bad in ((-1, 30), (31, 30), (5, 0), (5, -10)):
            with self.assertRaises(ValueError):
                calculate_proration_cents(self.p1, self.p2, bad[0], bad[1])

    def test_coupon_validation_stacking_and_cap(self):
        now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
        expired = Coupon("OLD", percent_off=10, expires_at=now - timedelta(seconds=1))
        inactive = Coupon("OFF", percent_off=10, active=False)
        solo = Coupon("SOLO", percent_off=20, stackable=False)
        c1 = Coupon("C1", percent_off=60, stackable=True)
        c2 = Coupon("C2", amount_off_cents=800, stackable=True)
        with self.assertRaises(ValueError):
            apply_coupons(1000, [expired], now=now)
        with self.assertRaises(ValueError):
            apply_coupons(1000, [inactive], now=now)
        with self.assertRaises(ValueError):
            apply_coupons(1000, [solo, c1], now=now)
        with self.assertRaises(ValueError):
            apply_coupons(1000, [c1, c1], now=now)
        # Non-stackable alone works
        self.assertEqual(apply_coupons(1000, [solo], now=now), 200)
        # Stacked coupons capped at subtotal (600 + 800 = 1400 -> capped at 1000)
        self.assertEqual(apply_coupons(1000, [c1, c2], now=now), 1000)

    def test_concurrent_idempotent_webhooks_and_partial_overpay(self):
        self.svc.create_subscription("s1", "t_alpha", "pro")
        inv = self.svc.generate_invoice("s1")
        with self.assertRaises(ValueError):
            self.svc.webhooks.process_payment_webhook("e0", inv.invoice_id, 0)
        with self.assertRaises(ValueError):
            self.svc.webhooks.process_payment_webhook("e0", inv.invoice_id, -50)

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            futs = [pool.submit(self.svc.webhooks.process_payment_webhook, "evt_dup", inv.invoice_id, 1500) for _ in range(8)]
            results = [f.result() for f in futs]
        self.assertEqual(inv.paid_cents, 1500)
        self.assertEqual(inv.status, "partially_paid")
        self.assertEqual(len(self.svc.ledger.entries_for_invoice(inv.invoice_id)), 1)
        self.assertEqual(sum(1 for r in results if not r["duplicate"]), 1)

        with self.assertRaises(ValueError):
            self.svc.webhooks.process_payment_webhook("evt_over", inv.invoice_id, 2000)
        res2 = self.svc.webhooks.process_payment_webhook("evt_rest", inv.invoice_id, 1502)
        self.assertEqual(res2["status"], "paid")
        self.assertEqual(inv.paid_cents, 3002)
        self.assertEqual(inv.balance_due_cents, 0)
