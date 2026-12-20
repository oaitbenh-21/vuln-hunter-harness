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


class RequestGovernorTests(unittest.TestCase):
    def setUp(self):
        from vulnhunter.rate_limit import RequestGovernor

        self.RequestGovernor = RequestGovernor

    def test_request_budget_is_exhausted(self):
        from vulnhunter.rate_limit import BudgetExceeded

        gov = self.RequestGovernor(max_requests=2, max_requests_per_minute=None, max_concurrency=None)
        with gov.slot():
            pass
        with gov.slot():
            pass
        with self.assertRaises(BudgetExceeded) as ctx:
            with gov.slot():
                pass
        self.assertEqual(ctx.exception.reason_code, "request_budget_exhausted")
        self.assertEqual(gov.snapshot()["used"], 2)

    def test_cancellation_event_stops_request(self):
        import threading
        from vulnhunter.rate_limit import RequestCancelled

        cancel = threading.Event()
        cancel.set()
        gov = self.RequestGovernor(max_requests=10, max_requests_per_minute=None, max_concurrency=1)
        with self.assertRaises(RequestCancelled):
            with gov.slot(cancel_event=cancel):
                pass

    def test_rpm_limit_times_out_closed(self):
        from vulnhunter.rate_limit import BudgetExceeded

        gov = self.RequestGovernor(
            max_requests=10, max_requests_per_minute=1, max_concurrency=None, window_seconds=60
        )
        with gov.slot():
            pass
        with self.assertRaises(BudgetExceeded) as ctx:
            with gov.slot(wait_timeout=0.05):
                pass
        self.assertEqual(ctx.exception.reason_code, "rate_limit_timeout")

    def test_explicit_deadline_denied(self):
        from vulnhunter.rate_limit import BudgetExceeded

        gov = self.RequestGovernor(max_requests=10, max_requests_per_minute=None)
        with self.assertRaises(BudgetExceeded) as ctx:
            with gov.slot(deadline_monotonic=time.monotonic() - 1):
                pass
        self.assertEqual(ctx.exception.reason_code, "deadline_exceeded")

    def test_concurrency_limit_serializes(self):
        import threading
        from vulnhunter.rate_limit import BudgetExceeded

        gov = self.RequestGovernor(max_requests=10, max_requests_per_minute=None, max_concurrency=1)
        entered = threading.Event()
        release = threading.Event()

        def holder():
            with gov.slot(wait_timeout=1):
                entered.set()
                release.wait(2)

        t = threading.Thread(target=holder)
        t.start()
        self.assertTrue(entered.wait(1))
        outcomes = []

        def contender():
            try:
                with gov.slot(wait_timeout=0.05):
                    outcomes.append("entered")
            except BudgetExceeded as exc:
                outcomes.append(exc.reason_code)

        t2 = threading.Thread(target=contender)
        t2.start()
        t2.join(1)
        self.assertEqual(outcomes, ["concurrency_limit"])
        release.set()
        t.join(1)
        self.assertEqual(gov.snapshot()["active"], 0)

    def test_waiting_contender_cancelled(self):
        import threading
        from vulnhunter.rate_limit import RequestCancelled

        gov = self.RequestGovernor(max_requests=10, max_requests_per_minute=None, max_concurrency=1)
        entered = threading.Event()
        release = threading.Event()
        cancel = threading.Event()
        outcomes = []

        def holder():
            with gov.slot(wait_timeout=1):
                entered.set()
                release.wait(2)

        t = threading.Thread(target=holder)
        t.start()
        self.assertTrue(entered.wait(1))

        def contender():
            try:
                with gov.slot(cancel_event=cancel, wait_timeout=2):
                    outcomes.append("entered")
            except RequestCancelled:
                outcomes.append("cancelled")

        t2 = threading.Thread(target=contender)
        t2.start()
        time.sleep(0.02)
        cancel.set()
        t2.join(1)
        self.assertEqual(outcomes, ["cancelled"])
        release.set()
        t.join(1)


if __name__ == "__main__":
    unittest.main()
