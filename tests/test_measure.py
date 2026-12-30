import io
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import gtm_measure as m


class Interval(unittest.TestCase):
    def test_wilson_matches_a_published_value(self):
        low, high = m.interval(10, 100)
        self.assertAlmostEqual(low, 0.0552, places=4)
        self.assertAlmostEqual(high, 0.1744, places=4)

    def test_zero_results_still_leave_room_for_a_real_rate(self):
        low, high = m.interval(0, 150)
        self.assertEqual(low, 0)
        self.assertGreater(high, 0.02)

    def test_refuses_impossible_counts(self):
        for count, total in ((5, 4), (-1, 10), (0, 0)):
            with self.assertRaises(ValueError):
                m.interval(count, total)


class Goal(unittest.TestCase):
    def test_small_campaign_cannot_be_called_a_miss(self):
        self.assertEqual(m.goal(1, 150, 0.02)["verdict"], "too early to tell")

    def test_clear_miss_and_clear_beat(self):
        self.assertEqual(m.goal(2, 1000, 0.02)["verdict"], "below expectation")
        self.assertEqual(m.goal(60, 1000, 0.02)["verdict"], "above expectation")

    def test_enough_data_around_the_goal(self):
        self.assertEqual(m.goal(200, 10000, 0.02)["verdict"], "in line with expectation")

    def test_refuses_a_percentage_written_as_a_whole_number(self):
        with self.assertRaises(ValueError):
            m.goal(3, 150, 2)


class Compare(unittest.TestCase):
    def test_newcombe_matches_the_published_example(self):
        result = m.compare(56, 70, 48, 80)
        self.assertAlmostEqual(result["difference"][0], 0.0524, places=4)
        self.assertAlmostEqual(result["difference"][1], 0.3339, places=4)
        self.assertEqual(result["verdict"], "A is better")

    def test_order_does_not_matter(self):
        self.assertEqual(m.compare(48, 80, 56, 70)["verdict"], "B is better")

    def test_three_against_one_is_not_a_winner(self):
        self.assertEqual(m.compare(3, 100, 1, 100)["verdict"], "no clear difference")


class Size(unittest.TestCase):
    def test_matches_the_standard_formula(self):
        self.assertEqual(m.size(0.05, 0.10), 435)
        self.assertEqual(m.size(0.02, 0.03), 3826)

    def test_refuses_equal_rates(self):
        with self.assertRaises(ValueError):
            m.size(0.02, 0.02)


class CommandLine(unittest.TestCase):
    def run_main(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = m.main(list(args))
        return code, out.getvalue()

    def test_accepts_percentages(self):
        code, out = self.run_main("goal", "--count", "1", "--total", "150", "--expected", "2%")
        self.assertEqual(code, 0)
        self.assertIn("too early to tell", out)

    def test_error_is_readable(self):
        code, out = self.run_main("goal", "--count", "9", "--total", "5", "--expected", "2%")
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)

    def test_size_prints_a_number_per_variant(self):
        code, out = self.run_main("size", "--from", "5%", "--to", "10%")
        self.assertEqual(code, 0)
        self.assertIn("435", out)


if __name__ == "__main__":
    unittest.main()
