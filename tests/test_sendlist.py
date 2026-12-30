import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import gtm_sendlist as sl


def row(**changes):
    return {**{"email": "ann@acme.com", "company": "Acme", "country": "NL", "basis": "customer",
               "subject_1": "Payouts", "body_1": "Hi Ann, a question."}, **changes}


def levels(rows, blocked=()):
    return [(f["level"], f["row"]) for f in sl.check(rows, blocked)]


class Check(unittest.TestCase):
    def test_good_row(self):
        self.assertEqual(sl.check([row()], []), [])

    def test_invalid_addresses(self):
        for bad in ("", "ann", "ann@acme", "ann @acme.com", "a@b@c.com", "ann@acme..com"):
            self.assertEqual(levels([row(email=bad)]), [("error", 2)], bad)

    def test_same_address_twice_ignores_case(self):
        self.assertEqual(levels([row(), row(email="ANN@acme.com")]), [("error", 3)])

    def test_blocked_address_and_blocked_domain(self):
        self.assertEqual(levels([row()], ["Ann@Acme.com"]), [("error", 2)])
        self.assertEqual(levels([row()], ["acme.com"]), [("error", 2)])
        self.assertEqual(levels([row(email="ann@mail.acme.com")], ["acme.com"]), [("error", 2)])
        self.assertEqual(levels([row(email="ann@notacme.com")], ["acme.com"]), [])

    def test_placeholders_left_in_the_text(self):
        for left in ("Hi {{first_name}},", "Hi {first_name},", "Hi [first name],", "[needs proof: result]", "Hi <name>,"):
            self.assertEqual(levels([row(body_1=left)]), [("error", 2)], left)

    def test_normal_brackets_are_fine(self):
        self.assertEqual(levels([row(body_1="We grew (a lot) in Q3 [1].")]), [])

    def test_empty_text(self):
        self.assertEqual(levels([row(body_1="")]), [("error", 2)])

    def test_later_subject_may_be_empty(self):
        self.assertEqual(levels([row(subject_2="", body_2="One more thing.")]), [])

    def test_country_and_basis_are_needed(self):
        self.assertEqual(levels([row(country="")]), [("error", 2)])
        self.assertEqual(levels([row(basis="")]), [("error", 2)])

    def test_several_people_at_one_company_is_a_warning(self):
        rows = [row(email="p%d@acme.com" % i, body_1="Hi %d" % i) for i in range(3)]
        self.assertEqual([f["level"] for f in sl.check(rows, [])], ["warning"])

    def test_role_address_is_a_warning(self):
        self.assertEqual(levels([row(email="info@acme.com")]), [("warning", 2)])


class CommandLine(unittest.TestCase):
    def run_on(self, text, blocked=None):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "send.csv"
            path.write_text(text, encoding="utf-8")
            args = [str(path)]
            if blocked is not None:
                other = Path(folder) / "no.txt"
                other.write_text(blocked, encoding="utf-8")
                args += ["--blocked", str(other)]
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = sl.main(args)
            return code, out.getvalue()

    HEAD = "email,company,country,basis,subject_1,body_1\n"

    def test_good_file(self):
        code, out = self.run_on(self.HEAD + "ann@acme.com,Acme,NL,customer,Hi,Text\n", "# left\nother.com\n")
        self.assertEqual(code, 0)
        self.assertIn("1 row", out)

    def test_says_when_no_blocked_list_was_given(self):
        self.assertIn("no do-not-contact list", self.run_on(self.HEAD + "ann@acme.com,Acme,NL,customer,Hi,Text\n")[1])

    def test_errors_fail_and_addresses_are_not_printed(self):
        code, out = self.run_on(self.HEAD + "ann@acme.com,Acme,NL,customer,Hi,Text\n", "acme.com")
        self.assertEqual(code, 1)
        self.assertNotIn("ann@", out)

    def test_missing_column_empty_file_and_missing_file(self):
        self.assertEqual(self.run_on("email\nann@acme.com\n")[0], 1)
        self.assertEqual(self.run_on(self.HEAD)[0], 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sl.main(["/nope.csv"]), 1)


if __name__ == "__main__":
    unittest.main()
