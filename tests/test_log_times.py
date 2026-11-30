#!/usr/bin/env python3
"""log.py: a hand-typed HH:MM–HH:MM range that ends in the future is refused. Run: python3 tests/test_log_times.py"""
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helpers import S, Base  # noqa: E402

sys.path.insert(0, S)
import log  # noqa: E402

AT = datetime.datetime(2026, 11, 30, 12, 3)


class FutureEnd(unittest.TestCase):
    def test_end_ahead_of_now_refused(self):
        self.assertEqual(log.future_end("hunt 2 (ran 12:03–12:05)", AT),
                         "REFUSED: end time 12:05 is in the future — log it when it ends")
        self.assertIsNotNone(log.future_end("ran 11:58-12:10", AT))  # hyphen too
        self.assertIsNotNone(log.future_end("ran 9:58 – 12:10", AT))

    def test_past_or_within_a_minute_passes(self):
        for text in ("ran 11:50–12:02", "ran 11:50–12:04", "ran 12:03–12:03", "no range 12:30", "at 12:10"):
            self.assertIsNone(log.future_end(text, AT), text)

    def test_midnight_and_planned_windows_pass(self):
        self.assertIsNone(log.future_end("ran 23:50–00:10", AT))  # end before start: crossed midnight
        self.assertIsNone(log.future_end("ran 23:50–23:58", datetime.datetime(2026, 12, 1, 0, 2)))  # yesterday's
        self.assertIsNone(log.future_end("deploy window 14:00–15:00", AT))  # starts later: planned


class Cli(Base):
    def test_cli_refuses_and_writes_nothing(self):
        g = self.new_goal()
        p = os.path.join(g, "log.md")
        before = self.read(p)
        now = datetime.datetime.now()
        if now.hour == 23 and now.minute >= 50:
            self.skipTest("too near midnight")
        hm = lambda m: (now + datetime.timedelta(minutes=m)).strftime("%H:%M")
        out = self.run_s("log.py", p, "E", f"hunt 1: 0 found — /code-review low (ran {hm(0)}–{hm(4)})", ok=False)
        self.assertIn(f"REFUSED: end time {hm(4)} is in the future", out)
        self.assertEqual(self.read(p), before)
        self.run_s("log.py", p, "E", f"hunt 1: 0 found — /code-review low (ran {hm(-5)}–{hm(0)})")


if __name__ == "__main__":
    unittest.main()
