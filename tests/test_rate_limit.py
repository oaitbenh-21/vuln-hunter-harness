"""Rate limiter tests."""

from __future__ import annotations

import pathlib
import sys
import time
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))

from vulnhunter.rate_limit import RateLimiter  # noqa: E402


class RateLimiterTests(unittest.TestCase):
    def test_disabled_when_rps_zero(self):
        rl = RateLimiter(rps=0)
        self.assertEqual(rl.wait("example.com"), 0.0)

    def test_first_request_no_delay(self):
        rl = RateLimiter(rps=100)
        self.assertEqual(rl.wait("example.com"), 0.0)

    def test_second_request_within_window_waits(self):
        rl = RateLimiter(rps=500)
        rl.wait("example.com")
        start = time.monotonic()
        delay = rl.wait("example.com")
        elapsed = time.monotonic() - start
        self.assertGreater(delay, 0.0)
        self.assertLess(elapsed, 0.2)

    def test_per_host_independent(self):
        rl = RateLimiter(rps=500)
        rl.wait("example.com")
        # A different host is not throttled by the first host's window.
        self.assertEqual(rl.wait("other.com"), 0.0)


if __name__ == "__main__":
    unittest.main()
