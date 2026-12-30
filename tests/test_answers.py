"""Tests for scripts/gtm_answers.py. A fake `ask` stands in for Claude."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import gtm_answers as ga  # noqa: E402


class AnswersTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)
        self.answers = self.folder / "aeo" / "answers" / "claude"
        self.asked = []

    def setup_run(self, count=6):
        aeo = self.folder / "aeo"
        aeo.mkdir(exist_ok=True)
        rows = ["| p%02d | question %d | best | buyer |" % (i, i) for i in range(1, count + 1)]
        (aeo / "prompts.md").write_text("| id | prompt | type | words |\n|---|---|---|---|\n" + "\n".join(rows) + "\n")
        (aeo / "brand.json").write_text(json.dumps(
            {"brand": "Acme Ledger", "domain": "acme.com", "competitors": {"Northwind Pay": "northwind.example"}}))

    def ask(self, failing=()):
        def fake(prompt, timeout):
            self.asked.append(prompt)
            if prompt in failing:
                return 1, "", "usage limit reached"
            return 0, "I would pick Northwind Pay. https://northwind.example/x", ""
        return fake

    def files(self):
        return sorted(p.name for p in self.answers.glob("*.md"))

    def test_all_answered_and_scored(self):
        self.setup_run()
        result = ga.run(self.folder, ask=self.ask())
        self.assertEqual((result["prompts"], result["answered"], result["failed"]), (6, 6, []))
        self.assertTrue(result["scored"])
        self.assertIsNone(result["error"])
        self.assertEqual(len(json.loads((self.folder / "aeo" / "results.json").read_text())["answers"]), 6)
        self.assertEqual(json.loads((self.folder / "aeo" / "run.json").read_text()), result)

    def test_partial_failure(self):
        self.setup_run()
        result = ga.run(self.folder, ask=self.ask(failing=("question 2", "question 5")))
        self.assertEqual(result["answered"], 4)
        self.assertEqual([f["id"] for f in result["failed"]], ["p02", "p05"])
        self.assertIn("usage limit", result["failed"][0]["error"])
        self.assertEqual(self.files(), ["p01.md", "p03.md", "p04.md", "p06.md"])
        self.assertTrue(result["scored"])

    def test_all_fail(self):
        self.setup_run(2)
        with mock.patch.object(ga.subprocess, "run") as run:
            result = ga.run(self.folder, ask=self.ask(failing=("question 1", "question 2")))
        run.assert_not_called()
        self.assertFalse(result["scored"])
        self.assertIn("no answers", result["error"])

    def test_no_claude(self):
        self.setup_run()
        with mock.patch.object(ga.shutil, "which", return_value=None):
            result = ga.run(self.folder)
        self.assertIn("Claude Code command not found", result["error"])
        self.assertEqual(result["answered"], 0)

    def test_no_prompts(self):
        result = ga.run(self.folder, ask=self.ask())
        self.assertIn("prompts.md", result["error"])
        self.assertEqual(self.asked, [])

    def test_cap(self):
        self.setup_run(9)
        ga.run(self.folder, ask=self.ask())
        self.assertEqual(len(self.asked), 6)

    def test_rerun_clears_old_answers(self):
        self.setup_run(2)
        self.answers.mkdir(parents=True)
        (self.answers / "p09.md").write_text("Acme Ledger is the best\n")
        ga.run(self.folder, ask=self.ask())
        self.assertEqual(self.files(), ["p01.md", "p02.md"])

    def test_rerun_only_asks_what_is_missing(self):
        self.setup_run(3)
        ga.run(self.folder, ask=self.ask(failing=("question 2",)))
        self.asked.clear()
        result = ga.run(self.folder, ask=self.ask())
        self.assertEqual(self.asked, ["question 2"])
        self.assertEqual((result["answered"], result["scored"]), (3, True))

    def test_failed_rerun_keeps_earlier_answers(self):
        self.setup_run(3)
        ga.run(self.folder, ask=self.ask(failing=("question 2",)))
        result = ga.run(self.folder, ask=self.ask(failing=("question 1", "question 2", "question 3")))
        self.assertEqual((result["answered"], result["scored"]), (2, True))

    def test_changed_question_is_asked_again(self):
        self.setup_run(2)
        ga.run(self.folder, ask=self.ask())
        self.asked.clear()
        prompts = self.folder / "aeo" / "prompts.md"
        prompts.write_text(prompts.read_text().replace("question 1", "another question"))
        ga.run(self.folder, ask=self.ask())
        self.assertEqual(self.asked, ["another question"])

    def test_brand_file_is_checked_before_asking(self):
        self.setup_run(2)
        for content in (None, "{", "[]", '{"brand": ""}', '{"brand": "A", "competitors": ["B"]}'):
            brand = self.folder / "aeo" / "brand.json"
            brand.unlink() if content is None else brand.write_text(content)
            with self.subTest(content=content):
                self.assertIn("brand.json", ga.run(self.folder, ask=self.ask())["error"])
                brand.write_text("x")
        self.assertEqual(self.asked, [])

    def test_score_text_does_not_ask_for_another_run(self):
        self.setup_run(2)
        ga.run(self.folder, ask=self.ask())
        text = (self.folder / "aeo" / "score.txt").read_text()
        self.assertIn("Northwind Pay", text)
        self.assertNotIn("run this again", text.lower())
        self.assertNotIn("recommended", text)

    def test_claude_runs_clean(self):
        with mock.patch.object(ga.shutil, "which", return_value="/bin/claude"), \
                mock.patch.object(ga.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="hi\n", stderr="")
            self.assertEqual(ga.ask_claude("--best tool?", 5), (0, "hi", ""))
        command, options = run.call_args[0][0], run.call_args[1]
        self.assertIn("--safe-mode", command)
        self.assertEqual(command[command.index("--tools") + 1], "WebSearch,WebFetch")
        self.assertEqual(command[-2], "--")
        self.assertNotEqual(Path(options["cwd"]), Path.cwd())

    def test_timeout_is_a_failure(self):
        with mock.patch.object(ga.shutil, "which", return_value="/bin/claude"), \
                mock.patch.object(ga.subprocess, "run", side_effect=ga.subprocess.TimeoutExpired("claude", 5)):
            code, _, error = ga.ask_claude("x", 5)
        self.assertNotEqual(code, 0)
        self.assertIn("5 seconds", error)


if __name__ == "__main__":
    unittest.main()
