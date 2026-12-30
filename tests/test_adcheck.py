import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import gtm_adcheck as ac


def row(platform, field, text, ad="1"):
    return {"ad": ad, "platform": platform, "field": field, "text": text}


class Check(unittest.TestCase):
    def test_exact_limit_passes_and_one_more_fails(self):
        self.assertEqual(ac.check([row("google", "headline", "x" * 30)]), [])
        found = ac.check([row("google", "headline", "x" * 31)])
        self.assertEqual(found[0]["level"], "error")
        self.assertIn("31", found[0]["message"])

    def test_wide_characters_count_double_on_google_only(self):
        self.assertEqual(len(ac.check([row("google", "headline", "\u65e5" * 16)])), 1)
        self.assertEqual(ac.check([row("linkedin", "headline", "\u65e5" * 16)]), [])

    def test_recommended_length_is_a_warning(self):
        self.assertEqual(ac.check([row("linkedin", "headline", "x" * 71)])[0]["level"], "warning")

    def test_same_line_twice_in_one_ad(self):
        rows = [row("google", "headline", "Close faster"), row("google", "headline", "close faster ")]
        self.assertIn("twice", ac.check(rows)[0]["message"])
        rows[1]["ad"] = "2"
        self.assertEqual(ac.check(rows), [])

    def test_too_many_google_headlines(self):
        rows = [row("google", "headline", "Headline %d" % i) for i in range(16)]
        self.assertIn("16", ac.check(rows)[0]["message"])

    def test_unknown_field_is_an_error(self):
        self.assertEqual(ac.check([row("google", "slogan", "Hi")])[0]["level"], "error")

    def test_empty_text_is_an_error(self):
        self.assertEqual(ac.check([row("meta", "headline", " ")])[0]["level"], "error")


class CommandLine(unittest.TestCase):
    def run_on(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "ads.csv"
            path.write_text(text, encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ac.main([str(path)])
            return code, out.getvalue()

    def test_good_file(self):
        code, out = self.run_on("ad,platform,field,text\n1,google,headline,Close faster\n")
        self.assertEqual((code, out.strip()), (0, "OK, 1 line checked"))

    def test_warning_does_not_fail(self):
        code, out = self.run_on("ad,platform,field,text\n1,meta,headline,%s\n" % ("x" * 28))
        self.assertEqual(code, 0)
        self.assertIn("warning", out)

    def test_error_fails(self):
        self.assertEqual(self.run_on("ad,platform,field,text\n1,google,path,%s\n" % ("x" * 16))[0], 1)

    def test_missing_column_and_missing_file(self):
        code, out = self.run_on("platform,text\ngoogle,Hi\n")
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ac.main(["/nope.csv"]), 1)


if __name__ == "__main__":
    unittest.main()
