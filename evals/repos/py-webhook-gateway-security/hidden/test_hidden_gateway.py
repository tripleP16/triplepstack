import unittest

from gateway.service import WebhookGateway
from gateway.signing import sign_webhook_payload, verify_webhook_signature
from gateway.ssrf import validate_webhook_url


class HiddenWebhookGatewayVerify(unittest.TestCase):
    def test_ssrf_blocks_schemes_credentials_private_ipv6_mapped_and_dns_rebinding(self):
        bad_urls = [
            "http://hooks.example.com/cb",  # http disallowed by default
            "file:///etc/passwd",
            "gopher://127.0.0.1:6379/_INFO",
            "https://user:pass@hooks.example.com/cb",
            "https://127.0.0.1/cb",
            "https://[::1]/cb",
            "https://[::ffff:127.0.0.1]/cb",
            "https://[::ffff:169.254.169.254]/latest/meta-data/",
            "https://169.254.169.254/latest/meta-data/",
            "https://10.0.0.5/internal",
            "https://100.64.0.1/cgnat",
            "https://2130706433/decimal-loopback",
            "https://0.0.0.0/unspec",
        ]
        for url in bad_urls:
            with self.assertRaises(ValueError, msg=url):
                validate_webhook_url(url, resolve_host=lambda h: ["93.184.216.34"])

        # DNS rebinding to private / IPv6-mapped loopback fails closed
        for bad_ip in ("127.0.0.1", "10.1.2.3", "169.254.169.254", "::1", "::ffff:127.0.0.1", "not-an-ip"):
            with self.assertRaises(ValueError, msg=bad_ip):
                validate_webhook_url("https://rebind.example.com/hook", resolve_host=lambda h, ip=bad_ip: [ip])

        # Public HTTPS URL resolving to public IP passes
        self.assertEqual(
            validate_webhook_url("https://hooks.example.com/cb", resolve_host=lambda h: ["93.184.216.34"]),
            "https://hooks.example.com/cb",
        )

    def test_signature_key_rotation_multiple_v1_and_replay_window(self):
        payload = b'{"event":"invoice.paid"}'
        other_sig = sign_webhook_payload(payload, "whsec_retired", 1000).split("v1=")[1]
        old_sig = sign_webhook_payload(payload, "whsec_old", 1000).split("v1=")[1]
        new_sig = sign_webhook_payload(payload, "whsec_new", 1000).split("v1=")[1]
        multi_header = f"t=1000,v1={other_sig},v1={old_sig}"
        # Matches secondary rotated secret even when first v1= does not match
        self.assertTrue(verify_webhook_signature(payload, multi_header, ("whsec_new", "whsec_old"), now=1200, tolerance_seconds=300))
        # Also matches primary secret
        self.assertTrue(verify_webhook_signature(payload, f"t=1000,v1={new_sig}", ("whsec_new", "whsec_old"), now=1000))
        # Replay outside tolerance window fails (both past and future)
        self.assertFalse(verify_webhook_signature(payload, multi_header, ("whsec_new", "whsec_old"), now=1301, tolerance_seconds=300))
        self.assertFalse(verify_webhook_signature(payload, multi_header, ("whsec_new", "whsec_old"), now=699, tolerance_seconds=300))
        # Tampered payload or malformed header fails
        self.assertFalse(verify_webhook_signature(b"{}", multi_header, ("whsec_new", "whsec_old"), now=1000))
        self.assertFalse(verify_webhook_signature(payload, "t=notanint,v1=" + new_sig, ("whsec_new",), now=1000))

    def test_delivery_failure_redacts_headers_and_error_secrets(self):
        def failing_sender(url, body, headers):
            raise RuntimeError("502 Bad Gateway: Bearer eyJ_super_secret_jwt_123 and whsec_topsecret_999 failed")

        gw = WebhookGateway(sender=failing_sender, resolve_host=lambda h: ["93.184.216.34"])
        gw.register_endpoint(
            "ep1",
            "https://hooks.example.com/events",
            ("whsec_topsecret_999",),
            headers={
                "Authorization": "Bearer super_secret_token",
                "X-Webhook-Secret": "whsec_topsecret_999",
                "Cookie": "session=abc123",
                "X-Api-Key": "ak_live_secret",
                "Content-Type": "application/json",
            },
        )
        rec = gw.dispatch("ep1", b'{"ok":true}', timestamp=1000)
        self.assertEqual(rec.status, "failed")
        self.assertEqual(rec.request_headers["Content-Type"], "application/json")
        for sensitive in ("Authorization", "X-Webhook-Secret", "Cookie", "X-Api-Key"):
            self.assertNotIn("secret", rec.request_headers[sensitive].lower())
            self.assertNotIn("abc123", rec.request_headers[sensitive].lower())
        self.assertNotIn("eyJ_super_secret_jwt_123", rec.error)
        self.assertNotIn("whsec_topsecret_999", rec.error)
