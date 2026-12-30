"""Tests for scripts/gtm_brain.py."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import gtm_brain as gb  # noqa: E402

LINE = "- [guess] Reconciles payouts for online marketplaces (source: https://acme.com, 2026-12-22)"
OLD_CONTEXT = """# Company Context: Acme
_Last updated: 2026-01-01_

## Company Overview
Acme reconciles card payments for online shops.

## Product / Service
- **Pricing model**: per transaction
- **Stage**:

## Ideal Customer Profile (ICP)
### Firmographics
- **Industries**: marketplaces
- **Company size**:

### Buyer Persona
- **Primary**: [Title, seniority, department]
- **Influencers**: head of engineering

### Purchase Triggers
- [Trigger 1]
- A failed audit

## Win Cases
### Northwind - 2025-11
- **Deciding factor**: live in two weeks

## Objection Handling
| Objection | Response | Source |
|-----------|----------|--------|
| Too expensive | Compare with one hire | call 12 |
| | | |

## Office Plants
- Two ferns
"""


def fact(text="Reconciles payouts for online marketplaces", status="guess"):
    return gb.Fact(status, text, "https://acme.com", "2026-12-22")


class BrainTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = Path(self._tmp.name)
        self.brain = self.project / "brain"

    def read(self, name):
        return (self.brain / name).read_text(encoding="utf-8")

    def test_parse_round_trip(self):
        self.assertEqual(gb.parse_facts(LINE), [fact()])
        self.assertEqual(gb.format_fact(fact()), LINE)

    def test_parse_accepts_hand_edits(self):
        facts = gb.parse_facts("* [Confirmed]  Sells to marketplaces (source: user, 2026-12-22)  \n")
        self.assertEqual(facts, [gb.Fact("confirmed", "Sells to marketplaces", "user", "2026-12-22")])

    def test_init_creates_a_valid_brain(self):
        created = gb.init(self.project)
        self.assertEqual(len(created), 10)
        self.assertEqual(gb.check(self.project), [])

    def test_init_never_overwrites(self):
        gb.init(self.project)
        (self.brain / "icp.md").write_text("mine\n")
        self.assertEqual(gb.init(self.project), [])
        self.assertEqual(self.read("icp.md"), "mine\n")

    def test_add_goes_under_its_section(self):
        self.assertTrue(gb.add(self.project, "company.md", "Market", fact()))
        text = self.read("company.md")
        self.assertLess(text.index("## Market"), text.index(LINE))
        self.assertLess(text.index(LINE), text.index("## Pricing"))

    def test_add_same_text_twice(self):
        self.assertTrue(gb.add(self.project, "company.md", "Market", fact()))
        self.assertFalse(gb.add(self.project, "company.md", "Market", fact("reconciles payouts for ONLINE marketplaces.")))
        self.assertEqual(len(gb.parse_facts(self.read("company.md"))), 1)

    def test_confirmed_survives_new_guess(self):
        gb.add(self.project, "company.md", "Market", fact())
        path = self.brain / "company.md"
        path.write_text(path.read_text().replace("[guess]", "[confirmed]"))
        self.assertFalse(gb.add(self.project, "company.md", "Market", fact()))
        self.assertEqual([f.status for f in gb.parse_facts(self.read("company.md"))], ["confirmed"])

    def test_confirming_upgrades_the_guess(self):
        gb.add(self.project, "company.md", "Market", fact())
        self.assertTrue(gb.add(self.project, "company.md", "Market", fact(status="confirmed")))
        self.assertEqual([f.status for f in gb.parse_facts(self.read("company.md"))], ["confirmed"])

    def test_rejected_guess_stays_rejected(self):
        gb.add(self.project, "company.md", "Market", fact())
        self.assertTrue(gb.add(self.project, "company.md", "Market", fact(status="wrong")))
        self.assertFalse(gb.add(self.project, "company.md", "Market", fact()))
        self.assertEqual([f.status for f in gb.parse_facts(self.read("company.md"))], ["wrong"])
        counts = gb.status(self.project)["files"]["company.md"]
        self.assertEqual((counts["guess"], counts["confirmed"]), (0, 0))

    def test_hand_edited_line_without_source_is_recognised(self):
        gb.init(self.project)
        path = self.brain / "company.md"
        path.write_text(path.read_text().replace("## Market\n", "## Market\n- [confirmed] Reconciles payouts for online marketplaces\n"))
        self.assertFalse(gb.add(self.project, "company.md", "Market", fact()))
        self.assertEqual(self.read("company.md").count("Reconciles payouts"), 1)

    def test_add_keeps_line_shape(self):
        gb.add(self.project, "company.md", "Market", fact("Two\nlines | and a pipe (source: x, 2020-01-01)"))
        facts = gb.parse_facts(self.read("company.md"))
        self.assertEqual(facts[0].text, "Two lines | and a pipe (source: x, 2020-01-01)")
        self.assertEqual(facts[0].source, "https://acme.com")

    def test_add_rejects_outside_brain(self):
        for name in ("../x.md", "/tmp/x.md", "accounts/../../x.md", "nope.md", "accounts/x.sh"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                gb.add(self.project, name, "Market", fact())
        self.assertFalse((self.project / "x.md").exists())

    def test_add_rejects_facts_without_a_source_or_date(self):
        for bad in (gb.Fact("guess", "x", "", "2026-12-22"), gb.Fact("guess", "x", "user", "today"),
                    gb.Fact("guess", "x", "user", "20261222"),
                    gb.Fact("sure", "x", "user", "2026-12-22"), gb.Fact("guess", " ", "user", "2026-12-22")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gb.add(self.project, "company.md", "Market", bad)

    def test_check_reports_line(self):
        gb.init(self.project)
        (self.brain / "icp.md").write_text("# ICP\n\n## Triggers\n- A failed audit\n")
        errors = gb.check(self.project)
        self.assertEqual(len(errors), 1)
        self.assertIn("icp.md:4", errors[0])

    def test_check_without_brain(self):
        self.assertEqual(len(gb.check(self.project)), 1)

    def test_import_old_context(self):
        source = self.project / "company-context.md"
        source.write_text(OLD_CONTEXT)
        count = gb.import_context(self.project, source)
        found = {n: [f.text for f in gb.parse_facts(self.read(n))]
                 for n in ("company.md", "icp.md", "personas.md", "objections.md", "proof.md")}
        self.assertEqual(found["icp.md"], ["Industries: marketplaces", "A failed audit"])
        self.assertEqual(found["personas.md"], ["Influencers: head of engineering"])
        self.assertEqual(found["objections.md"], ["Too expensive: Compare with one hire (call 12)"])
        self.assertEqual(found["proof.md"], ["Northwind - 2025-11: Deciding factor: live in two weeks"])
        self.assertEqual(found["company.md"], ["Acme reconciles card payments for online shops.",
                                               "Pricing model: per transaction", "Office Plants: Two ferns"])
        self.assertEqual(count, sum(len(v) for v in found.values()))
        facts = gb.parse_facts(self.read("icp.md"))
        self.assertEqual({(f.status, f.source) for f in facts}, {("guess", "company-context.md")})
        self.assertEqual(gb.import_context(self.project, source), 0)

    def test_status(self):
        self.assertEqual(gb.status(self.project), {"files": {}, "teardowns": {}})
        gb.add(self.project, "company.md", "Market", fact())
        for name in ("acme.com-2026-12-21", "acme.com-2026-12-22", "acme.com-2026-12-22-2", "notes", "rival.com-2026-12-24"):
            (self.project / "teardowns" / name).mkdir(parents=True)
            (self.project / "teardowns" / name / "teardown.md").write_text("# T\n")
        (self.project / "teardowns" / "acme.com-2026-12-25").mkdir()  # a run that never finished
        result = gb.status(self.project)
        self.assertEqual(result["files"]["company.md"], {"confirmed": 0, "guess": 1, "newest": "2026-12-22"})
        self.assertEqual(result["teardowns"], {"acme.com": "acme.com-2026-12-22-2", "rival.com": "rival.com-2026-12-24"})

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = gb.main(list(args) + ["--project", str(self.project)])
        return code, out.getvalue()

    def test_cli_add_from_file(self):
        rows = [{"file": "company.md", "section": "Market", "text": "Costs $(whoami) `id`", "source": "user", "status": "confirmed"}]
        facts = self.project / "facts.json"
        facts.write_text(json.dumps(rows))
        code, out = self.run_cli("add", "--from", str(facts))
        self.assertEqual((code, out.strip()), (0, "1 added, 0 already known"))
        self.assertIn("[confirmed] Costs $(whoami) `id` (source: user, ", self.read("company.md"))

    def test_cli_add_explains_a_wrong_file_shape(self):
        facts = self.project / "facts.json"
        for content in ('{"facts": []}', '["x"]', "not json"):
            facts.write_text(content)
            code, out = self.run_cli("add", "--from", str(facts))
            self.assertEqual(code, 1)
            self.assertIn("ERROR", out)

    def test_cli_add_writes_nothing_when_one_fact_is_bad(self):
        rows = [{"file": "company.md", "section": "Market", "text": "ok", "source": "user"},
                {"file": "../x.md", "section": "Market", "text": "bad", "source": "user"}]
        facts = self.project / "facts.json"
        facts.write_text(json.dumps(rows))
        code, out = self.run_cli("add", "--from", str(facts))
        self.assertEqual(code, 1)
        self.assertIn("fact 2", out)
        self.assertFalse(self.brain.exists())


if __name__ == "__main__":
    unittest.main()
