"""Read-only signup alert checks using the existing monitor and SNS notifier."""

import unittest
from unittest.mock import patch

import monitor_safe


class SignupMonitorTests(unittest.TestCase):
    def test_ready_probe_uses_fixed_https_url_and_no_candidate_account(self):
        with patch.object(monitor_safe, "command", return_value='{"ready": true}') as command:
            monitor_safe.signup_https()
        args = command.call_args.args[0]
        self.assertEqual(args[-1], "https://enter.careers/api/v1/auth/google/readiness/")
        self.assertIn("--fail", args)
        self.assertNotIn("POST", args)

    def test_unavailable_signup_is_an_alert_issue(self):
        with patch.object(monitor_safe, "command", return_value='{"ready": false}'):
            with self.assertRaisesRegex(RuntimeError, "Google signup unavailable"):
                monitor_safe.signup_https()
        published = []
        state, delivered = monitor_safe.notify(
            ["google_signup_readiness"], {}, 1000,
            lambda subject, message: published.append((subject, message)),
        )
        self.assertTrue(delivered)
        self.assertEqual(state["delivered_issues"], ["google_signup_readiness"])
        self.assertIn("google_signup_readiness", published[0][1])


if __name__ == "__main__":
    unittest.main()
