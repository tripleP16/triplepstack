import unittest

from gateway.service import WebhookGateway
from gateway.signing import sign_webhook_payload


class TestWebhookGatewayBasic(unittest.TestCase):
    def test_register_dispatch_and_verify(self):
        sent = []
        gw = WebhookGateway(
            sender=lambda url, body, hdrs: sent.append((url, body, hdrs)),
            resolve_host=lambda host: ["93.184.216.34"],
        )
        gw.register_endpoint("ep1", "https://hooks.example.com/events", ("whsec_primary",))
        rec = gw.dispatch("ep1", b'{"ok":true}', timestamp=1000)
        self.assertEqual(rec.status, "delivered")
        self.assertEqual(len(sent), 1)
        hdr = sign_webhook_payload(b'{"ok":true}', "whsec_primary", 1000)
        self.assertTrue(gw.verify_inbound("ep1", b'{"ok":true}', hdr, now=1050))


if __name__ == "__main__":
    unittest.main()
