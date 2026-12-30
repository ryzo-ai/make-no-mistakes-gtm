import contextlib
import datetime
import io
import random
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import gtm_crm as crm

TODAY = datetime.date(2027, 1, 15)


def deal(**changes):
    return {**{"name": "Acme", "status": "open", "amount": "1000", "created": "2026-12-01",
               "close_date": "2027-02-01", "owner": "Ann", "source": "referral"}, **changes}


def won(**changes):
    return deal(**{**dict(status="won", close_date="2026-12-31"), **changes})


def lost(**changes):
    return deal(**{**dict(status="lost", close_date="2026-12-31"), **changes})


def parse(*rows):
    return crm.parse_deals(list(rows), TODAY)


class Parse(unittest.TestCase):
    def test_good_deal(self):
        deals, errors = parse(deal())
        self.assertEqual(errors, [])
        self.assertEqual((deals[0]["amount"], deals[0]["close_date"]), (1000.0, datetime.date(2027, 2, 1)))

    def test_status_ignores_case_and_space(self):
        self.assertEqual(parse(won(status=" Won "))[0][0]["status"], "won")

    def test_unclear_values_are_refused_not_guessed(self):
        for bad in (deal(status="Proposal"), deal(amount="1.200"), deal(amount="1,200"), deal(amount="€900"),
                    deal(amount="nan"), deal(amount="inf"), deal(amount="-5"), deal(created="01/02/2027"),
                    deal(created=""), deal(created="2027-02-30"), won(close_date=""), won(close_date="2027-06-01"),
                    won(created="2027-01-10"), deal(created="2027-03-01")):
            self.assertEqual([e[0] for e in parse(bad)[1]], [2], bad)

    def test_decimals_are_fine(self):
        self.assertEqual(parse(deal(amount="1200.50"))[0][0]["amount"], 1200.5)

    def test_two_currencies_are_refused(self):
        self.assertTrue(parse(deal(currency="EUR"), deal(currency="USD"))[1])
        self.assertFalse(parse(deal(currency="EUR"), deal(currency="eur"))[1])


class Health(unittest.TestCase):
    def test_problems_in_open_deals_only(self):
        deals, _ = parse(deal(amount=""), deal(close_date=""), deal(close_date="2027-01-14"), deal(owner=""),
                         deal(close_date="2027-01-15"), won(amount="", owner=""))
        self.assertEqual({k: v for k, v in crm.problems(deals, TODAY).items() if v},
                         {"no amount": [2], "no close date": [3], "close date has passed": [4], "no owner": [5]})

    def test_missing_owner_column_is_not_a_problem(self):
        row = deal()
        del row["owner"]
        self.assertNotIn("no owner", crm.problems(parse(row)[0], TODAY))

    def test_open_longer_than_most_won_deals(self):
        history = [won(created="2026-12-01") for _ in range(10)]  # each took 30 days
        deals, _ = parse(*history, deal(created="2026-12-15"), deal(created="2026-12-16"))
        self.assertEqual(crm.problems(deals, TODAY)["open longer than 9 in 10 won deals took (30 days)"], [12])

    def test_no_age_check_with_few_won_deals(self):
        deals, _ = parse(*[won() for _ in range(9)], deal(created="2020-01-01"))
        self.assertFalse([k for k, v in crm.problems(deals, TODAY).items() if v])

    def test_idle_needs_a_limit(self):
        deals, _ = parse(deal(last_activity="2026-12-01"), deal(last_activity="2027-01-10"), deal(last_activity=""))
        self.assertEqual(crm.problems(deals, TODAY, idle=30)["no activity in the last 30 days"], [2, 4])
        self.assertFalse([k for k in crm.problems(deals, TODAY) if "activity" in k])


class History(unittest.TestCase):
    def test_win_rate_and_days(self):
        h = crm.history(parse(won(), won(created="2026-12-21"), lost(), deal())[0])
        self.assertEqual((h["won"], h["lost"], h["open"], h["days_to_win"]), (2, 1, 1, 20))
        self.assertLess(h["range"][0], 2 / 3)
        self.assertGreater(h["range"][1], 2 / 3)

    def test_nothing_closed(self):
        self.assertIsNone(crm.history(parse(deal())[0])["range"])

    def test_by_column(self):
        groups = crm.by_column(parse(won(), lost(source="Ads"), won(source=""), deal(source="ads "))[0], "source")
        self.assertEqual({k: (g["won"], g["lost"], g["open"]) for k, g in groups.items()},
                         {"referral": (1, 0, 0), "ads": (0, 1, 1), "(empty)": (1, 0, 0)})


class Forecast(unittest.TestCase):
    START, END = datetime.date(2027, 1, 1), datetime.date(2027, 3, 31)

    def run_it(self, *rows, **options):
        return crm.forecast(parse(*rows)[0], self.START, self.END, TODAY, **options)

    def test_what_counts(self):
        f = self.run_it(won(close_date="2027-01-10", amount="700"), won(), lost(),
                        deal(), deal(close_date="2027-01-02"), deal(amount=""), deal(close_date="2027-04-01"),
                        deal(close_date=""))
        self.assertEqual((f["booked"], f["counted"], f["open_amount"]), (700.0, 1, 1000.0))
        self.assertEqual((f["overdue"], f["no_amount"], f["no_date"]), ([6], [7], [9]))

    def test_same_input_same_answer(self):
        rows = [won(), lost(), deal(), deal(amount="5000")]
        self.assertEqual(self.run_it(*rows), self.run_it(*rows))

    def test_range_is_ordered_and_between_booked_and_everything(self):
        f = self.run_it(*[won()] * 10, *[lost()] * 30, *[deal()] * 40)
        self.assertTrue(0 <= f["low"] < f["average"] < f["high"] <= 40000)
        self.assertAlmostEqual(f["average"], 10000)

    def test_little_history_gives_a_wider_range(self):
        few = self.run_it(won(), lost(), *[deal()] * 40)
        many = self.run_it(*[won()] * 50, *[lost()] * 50, *[deal()] * 40)
        self.assertGreater(few["high"] - few["low"], 1.5 * (many["high"] - many["low"]))

    @staticmethod
    def took(make, days):
        created = datetime.date(2026, 3, 1)
        return make(created=str(created), close_date=str(created + datetime.timedelta(days)))

    def test_chance_comes_from_deals_that_were_open_as_long(self):
        # The open deal is 45 days old. The quick wins say nothing about it; of the 20 others half were won in time.
        rows = [self.took(won, 10)] * 10 + [self.took(won, 60)] * 10 + [self.took(lost, 60)] * 10
        f = self.run_it(*rows, deal())
        self.assertEqual((f["deals"][0]["won"], f["deals"][0]["of"], f["deals"][0]["chance"]), (10, 20, 0.5))

    def test_a_win_after_the_period_does_not_count(self):
        rows = [self.took(won, 200)] * 10 + [self.took(won, 60)] * 10
        self.assertEqual(self.run_it(*rows, deal())["deals"][0]["chance"], 0.5)

    def test_a_win_before_the_period_starts_does_not_count(self):
        rows = [self.took(won, 60)] * 10 + [self.took(won, 110)] * 10
        f = crm.forecast(parse(*rows, deal(close_date="2027-04-01"))[0],
                         datetime.date(2027, 3, 1), datetime.date(2027, 4, 30), TODAY)  # 90 days old when it starts
        self.assertEqual(f["deals"][0]["chance"], 0.5)

    def test_open_deals_that_are_already_older_count_as_not_won(self):
        rows = [self.took(won, 60)] * 10 + [deal(created="2026-01-01", close_date="")] * 10
        self.assertEqual(self.run_it(*rows, deal())["deals"][0]["chance"], 0.5)

    def test_few_similar_deals_lean_on_the_win_rate(self):
        f = self.run_it(*[self.took(won, 10)] * 5, *[self.took(lost, 10)] * 5, deal())
        self.assertEqual((f["deals"][0]["of"], f["deals"][0]["chance"]), (0, 0.5))

    def test_average_is_the_sum_of_the_deals(self):
        rows = [won()] * 13 + [lost()] * 32 + [won(close_date="2027-01-10", amount="700")]
        f = self.run_it(*rows, deal(), deal(amount="5000"))
        self.assertAlmostEqual(f["average"], 700 + sum(d["amount"] * d["chance"] for d in f["deals"]))
        self.assertAlmostEqual(f["deals"][0]["chance"], 14 / 46)  # the plain win rate, nothing added

    def test_chance_of_winning_nothing(self):
        rows = [won()] * 50 + [lost()] * 50
        self.assertAlmostEqual(self.run_it(*rows, deal())["nothing"], 0.5, delta=0.03)
        self.assertEqual(self.run_it(*rows)["nothing"], 1)

    def test_target_chance(self):
        rows = [won()] * 20 + [lost()] * 20 + [deal()] * 10
        self.assertEqual(self.run_it(*rows, target=10001)["chance"], 0)
        self.assertGreater(self.run_it(*rows, target=1000)["chance"], 0.9)

    def test_one_deal_that_dominates(self):
        self.assertEqual(self.run_it(won(), lost(), deal(), deal(amount="9000"))["biggest"], (5, 0.9))

    def test_no_won_deals_is_refused(self):
        for rows in ([deal()], [lost(), deal()]):
            with self.assertRaises(ValueError):
                self.run_it(*rows)


class ForecastAgainstMadeUpCompanies(unittest.TestCase):
    """Companies whose future we know. The forecast sees only the past."""

    def simulate(self, days_to_win, days_to_lose, companies=80):
        dice, predicted, real, inside = random.Random(3), 0, 0, 0
        for _ in range(companies):
            win_rate, deals, later = dice.uniform(0.15, 0.4), [], 0
            for row in range(dice.choice([60, 120, 250])):
                is_won = dice.random() < win_rate
                created = TODAY - datetime.timedelta(dice.randrange(540))
                closed = created + datetime.timedelta(int((days_to_win if is_won else days_to_lose)(dice)))
                amount = dice.choice([10, 20, 30, 60]) * 1000.0
                over = closed < TODAY
                deals.append({"row": row, "amount": amount, "created": created,
                              "status": ("won" if is_won else "lost") if over else "open",
                              "close_date": closed if over else TODAY + datetime.timedelta(45)})
                later += amount * (is_won and TODAY <= closed <= TODAY + datetime.timedelta(90))
            f = crm.forecast(deals, TODAY, TODAY + datetime.timedelta(90), TODAY)
            predicted, real, inside = predicted + f["average"], real + later, inside + (f["low"] <= later <= f["high"])
        return predicted / real, inside / companies

    def test_total_and_range_are_about_right(self):
        cycles = {"same speed": (lambda d: d.uniform(35, 150), lambda d: d.uniform(35, 150)),
                  "wins faster": (lambda d: d.gammavariate(4, 20), lambda d: d.gammavariate(3, 45)),
                  "losses faster": (lambda d: d.gammavariate(4, 30), lambda d: d.gammavariate(2, 30))}
        with unittest.mock.patch.object(crm, "RUNS", 400):
            for name, cycle in cycles.items():
                with self.subTest(name):
                    ratio, inside = self.simulate(*cycle)
                    self.assertAlmostEqual(ratio, 1, delta=0.2)
                    self.assertGreater(inside, 0.65)


class Records(unittest.TestCase):
    def test_duplicates_empty_values_and_spellings(self):
        rows = [{"email": "Ann@Acme.com", "industry": "Software"}, {"email": "ann@acme.com ", "industry": "software"},
                {"email": "", "industry": "Soft-ware"}, {"email": "", "industry": ""}]
        r = crm.records(rows, "email")
        self.assertEqual(r["duplicates"], [[2, 3]])
        self.assertEqual(r["filled"], {"email": 2, "industry": 3})
        self.assertEqual(r["spellings"], {"industry": [["Soft-ware", "Software", "software"]]})

    def test_key_column_must_exist(self):
        with self.assertRaises(ValueError):
            crm.records([{"name": "x"}], "email")


class CommandLine(unittest.TestCase):
    def run_cli(self, text, *args):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.csv"
            path.write_text(text, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = crm.main([args[0], str(path)] + list(args[1:]))
        return code, out.getvalue()

    HEAD = "name,status,amount,created,close_date\n"

    def test_deals(self):
        code, out = self.run_cli(self.HEAD + "Acme,open,,2026-12-01,2027-02-01\n", "deals", "--today", "2027-01-15")
        self.assertEqual(code, 0)
        self.assertIn("no amount: 1 of 1 (row 2)", out)
        self.assertNotIn("Acme", out)

    def test_bad_rows_stop_everything(self):
        code, out = self.run_cli(self.HEAD + "Acme,open,1.200,2026-12-01,2027-02-01\n", "deals", "--today", "2027-01-15")
        self.assertEqual(code, 1)
        self.assertIn("row 2", out)
        self.assertNotIn("win rate", out)

    def test_open_amount_is_added_up(self):
        rows = self.HEAD + "A,open,3000,2026-12-01,2027-02-01\nB,open,1000,2026-12-01,\nC,open,,2026-12-01,2027-02-01\n"
        out = self.run_cli(rows, "deals", "--today", "2027-01-15")[1]
        self.assertIn("open amount: 4,000 in 2 of 3 deals, largest is row 2 with 75%", out)

    def test_unclear_rows_can_be_left_out_and_are_named(self):
        rows = self.HEAD + "A,open,1.200,2026-12-01,2027-02-01\nB,open,5,2026-12-01,2027-02-01\n"
        code, out = self.run_cli(rows, "deals", "--today", "2027-01-15", "--skip-unclear")
        self.assertEqual(code, 0)
        self.assertIn("row 2: amount", out)
        self.assertIn("left out: 1 of 2 rows", out)
        self.assertIn("0 won, 0 lost, 1 open", out)
        only_bad = self.HEAD + "A,open,1.200,2026-12-01,2027-02-01\n"
        self.assertEqual(self.run_cli(only_bad, "deals", "--today", "2027-01-15", "--skip-unclear")[0], 1)

    def test_missing_column_and_empty_file(self):
        self.assertEqual(self.run_cli("name\nAcme\n", "deals")[0], 1)
        self.assertEqual(self.run_cli(self.HEAD, "deals")[0], 1)
        self.assertEqual(self.run_cli("", "records", "--key", "email")[0], 1)

    def test_unknown_by_column(self):
        self.assertEqual(self.run_cli(self.HEAD + "A,open,1,2026-12-01,2027-02-01\n", "deals", "--by", "x",
                                      "--today", "2027-01-15")[0], 1)

    def test_forecast_and_period(self):
        rows = self.HEAD + "A,won,1,2026-12-01,2026-12-30\nB,open,5,2026-12-01,2027-02-01\n"
        code, out = self.run_cli(rows, "forecast", "--from", "2027-01-01", "--to", "2027-03-31", "--today", "2027-01-15")
        self.assertEqual(code, 0)
        self.assertIn("only 1 closed deal", out)
        self.assertIn("row 3: 5, 45 days old", out)
        self.assertEqual(self.run_cli(rows, "forecast", "--from", "2027-03-31", "--to", "2027-01-01",
                                      "--today", "2027-01-15")[0], 1)
        self.assertEqual(self.run_cli(rows, "forecast", "--from", "2026-10-01", "--to", "2026-12-31",
                                      "--today", "2027-01-15")[0], 1)

    RAW = "Deal,Stage,Amount,Create date,Close date\nA,Closed Won,1,2026-12-01 14:33,2026-12-30\nB,Demo,5,2026-12-01,2027-02-01\n"
    COLUMNS = ["--col", "name=Deal", "--col", "status=Stage", "--col", "amount=Amount", "--col", "created=Create date",
               "--col", "close_date=Close date", "--today", "2027-01-15"]

    def test_export_with_its_own_names(self):
        code, out = self.run_cli(self.RAW, "deals", *self.COLUMNS, "--won", "closed won", "--by", "Stage")
        self.assertEqual(code, 0, out)
        self.assertIn("counted as open: Demo", out)
        self.assertIn("1 won, 0 lost, 1 open", out)

    def test_stage_that_does_not_exist(self):
        code, out = self.run_cli(self.RAW, "deals", *self.COLUMNS, "--won", "Signed")
        self.assertEqual(code, 1)
        self.assertIn("Signed", out)

    def test_wrong_column_names(self):
        for bad in ("status=Phase", "phase=Stage", "Stage"):
            self.assertEqual(self.run_cli(self.RAW, "deals", *self.COLUMNS, "--col", bad)[0], 1, bad)

    def test_records(self):
        code, out = self.run_cli("email,phone\na@b.com,\nA@b.com,1\n", "records", "--key", "email")
        self.assertEqual(code, 0)
        self.assertIn("rows 2, 3", out)
        self.assertNotIn("a@b.com", out.lower())


if __name__ == "__main__":
    unittest.main()
