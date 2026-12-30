import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import gtm_sending as gs

GOOD = {
    ("acme.com", "MX"): ["10 mx.acme.com."],
    ("acme.com", "TXT"): ["site-verification=1", "v=spf1 include:_spf.mail.com -all"],
    ("_spf.mail.com", "TXT"): ["v=spf1 ip4:192.0.2.0/24 ~all"],
    ("google._domainkey.acme.com", "TXT"): ["v=DKIM1; k=rsa; p=MIIB"],
    ("_dmarc.acme.com", "TXT"): ["v=DMARC1; p=quarantine; rua=mailto:d@acme.com"],
}


def run(records, domain="acme.com", selector=None):
    def lookup(name, kind):
        value = records.get((name, kind), [])
        if isinstance(value, Exception):
            raise value
        return value
    return {r["check"]: r for r in gs.check(domain, selector, lookup)}


def changed(**changes):
    names = {"mx": ("acme.com", "MX"), "txt": ("acme.com", "TXT"), "dmarc": ("_dmarc.acme.com", "TXT"),
             "dkim": ("google._domainkey.acme.com", "TXT")}
    return {**GOOD, **{names[k]: v for k, v in changes.items()}}


class Check(unittest.TestCase):
    def test_good_domain(self):
        self.assertEqual({k: v["status"] for k, v in run(GOOD).items()},
                         {"MX": "ok", "SPF": "ok", "DKIM": "ok", "DMARC": "ok"})

    def test_no_mx_means_no_replies(self):
        self.assertEqual(run(changed(mx=[]))["MX"]["status"], "problem")

    def test_null_mx_is_a_problem(self):
        self.assertEqual(run(changed(mx=["0 ."]))["MX"]["status"], "problem")

    def test_missing_and_double_spf(self):
        self.assertEqual(run(changed(txt=[]))["SPF"]["status"], "problem")
        twice = run(changed(txt=["v=spf1 -all", "v=spf1 a ~all"]))["SPF"]
        self.assertEqual(twice["status"], "problem")
        self.assertIn("2", twice["detail"])

    def test_spf_that_allows_everyone(self):
        self.assertEqual(run(changed(txt=["v=spf1 +all"]))["SPF"]["status"], "problem")
        self.assertEqual(run(changed(txt=["v=spf1 all"]))["SPF"]["status"], "problem")

    def test_spf_with_more_than_ten_lookups(self):
        ten = " ".join("a:h%d.com" % i for i in range(10))
        self.assertEqual(run(changed(txt=["v=spf1 %s -all" % ten]))["SPF"]["status"], "ok")
        self.assertEqual(run(changed(txt=["v=spf1 %s mx -all" % ten]))["SPF"]["status"], "problem")

    def test_spf_lookups_are_counted_inside_includes(self):
        records = changed(txt=["v=spf1 include:big.com -all"])
        records[("big.com", "TXT")] = ["v=spf1 %s -all" % " ".join("a:h%d.com" % i for i in range(10))]
        self.assertEqual(run(records)["SPF"]["status"], "problem")

    def test_spf_that_includes_itself_stops(self):
        self.assertEqual(run(changed(txt=["v=spf1 include:acme.com -all"]))["SPF"]["status"], "problem")

    def test_unknown_dkim_selector_is_not_called_missing(self):
        self.assertEqual(run(changed(dkim=[]))["DKIM"]["status"], "unknown")

    def test_named_selector_without_a_key_is_a_problem(self):
        self.assertEqual(run(GOOD, selector="s9")["DKIM"]["status"], "problem")

    def test_revoked_dkim_key(self):
        self.assertEqual(run(changed(dkim=["v=DKIM1; p="]), selector="google")["DKIM"]["status"], "problem")

    def test_dmarc_missing_double_and_monitoring_only(self):
        self.assertEqual(run(changed(dmarc=[]))["DMARC"]["status"], "problem")
        self.assertEqual(run(changed(dmarc=["v=DMARC1; p=none", "v=DMARC1; p=none"]))["DMARC"]["status"], "problem")
        none = run(changed(dmarc=["v=DMARC1; p=none"]))["DMARC"]
        self.assertEqual(none["status"], "ok")
        self.assertIn("none", none["detail"])

    def test_subdomain_uses_the_dmarc_record_above_it(self):
        found = run(GOOD, domain="mail.acme.com")["DMARC"]
        self.assertEqual(found["status"], "ok")
        self.assertIn("acme.com", found["detail"])

    def test_failed_lookup_is_unknown_not_missing(self):
        broken = {k: OSError("timeout") for k in GOOD}
        self.assertEqual({v["status"] for v in run(broken).values()}, {"unknown"})


class Parsing(unittest.TestCase):
    def test_split_txt_strings_are_joined(self):
        self.assertEqual(gs.unquote('"v=DKIM1; p=AB" "CD"'), "v=DKIM1; p=ABCD")
        self.assertEqual(gs.unquote("v=spf1 -all"), "v=spf1 -all")

    def test_bad_domain(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gs.main(["not a domain"]), 1)
        self.assertIn("ERROR", out.getvalue())


if __name__ == "__main__":
    unittest.main()
