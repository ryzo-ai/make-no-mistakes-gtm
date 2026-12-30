"""Tests for scripts/gtm_cohort.py."""

import contextlib
import datetime
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import gtm_cohort as g  # noqa: E402

D = datetime.date


class CohortTest(unittest.TestCase):
    def file(self, body, head="user,signup,active\n"):
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        self.addCleanup(Path(f.name).unlink)
        with f:
            f.write(head + body)
        return f.name

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = g.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_counts_activity_during_the_period_only(self):
        # Both signed up on Monday 2 November. a is active on day 7, b only on day 20.
        users = g.load(self.file("a,2026-11-02,2026-11-09\nb,2026-11-02,2026-11-22\n"))
        self.assertEqual(g.cohorts(users, 7, 3, D(2026, 12, 31)), [(D(2026, 11, 2), 2, [1, 1, 0])])

    def test_boundaries(self):
        users = {"a": (D(2026, 11, 2), {D(2026, 11, 8)}), "b": (D(2026, 11, 2), {D(2026, 11, 15)})}
        self.assertEqual(g.cohorts(users, 7, 2, D(2026, 12, 31))[0][2], [1, 0])

    def test_unfinished_period_is_empty_not_low(self):
        users = {"a": (D(2026, 11, 2), {D(2026, 11, 9)})}
        # Someone in this group could sign up on 8 November, so week 1 ends on 21 November.
        self.assertEqual(g.cohorts(users, 7, 2, D(2026, 11, 20))[0][2], [None, None])
        self.assertEqual(g.cohorts(users, 7, 2, D(2026, 11, 21))[0][2], [1, None])

    def test_row_dated_tomorrow_without_as_of(self):
        today = datetime.date.today()
        body = "a,%s,%s\n" % (today - datetime.timedelta(days=30), today + datetime.timedelta(days=1))
        code, out, _ = self.run_main(self.file(body))
        self.assertEqual(code, 0)
        self.assertIn("Data up to %s" % today, out)

    def test_never_active_users_stay_in_the_group(self):
        users = g.load(self.file("a,2026-11-02,\nb,2026-11-02,2026-11-10\n"))
        self.assertEqual(g.cohorts(users, 7, 1, D(2026, 12, 31))[0][1:], (2, [1]))

    def test_bad_input_is_refused(self):
        for body, word in (("jo@x.com,2026-11-02,\n", "email"), ("a,02/11/2026,\n", "line 2"), ("", "no rows"),
                           ("a,2026-11-02,2026-11-01\n", "before"), ("a,2026-11-02,\na,2026-11-03,\n", "two sign-up"), ("a,2026-11-02,2999-01-01\n", "future")):
            with self.subTest(body=body):
                code, _, err = self.run_main(self.file(body))
                self.assertEqual(code, 1)
                self.assertIn(word, err)
        self.assertIn("missing column: active", self.run_main(self.file("a,b\n", "user,signup\n"))[2])

    def test_command_line(self):
        code, out, _ = self.run_main(self.file("a,2026-11-02,2026-11-09\n"), "--as-of", "2026-11-30", "--periods", "2")
        self.assertEqual(code, 0)
        self.assertIn("| 2026-11-02 | 1 | 100.0% | 0.0% |", out)
        self.assertIn("by chance", out)
        self.assertIn("nothing happened in the file after 2026-11-09", out)

    def test_last_complete_day(self):
        path = self.file("a,2026-11-02,2026-11-09\n")
        self.assertIn("no --as-of given", self.run_main(path)[1])
        for day in ("2026-10-01", "2999-01-01"):
            self.assertEqual(self.run_main(path, "--as-of", day)[0], 1)


if __name__ == "__main__":
    unittest.main()
