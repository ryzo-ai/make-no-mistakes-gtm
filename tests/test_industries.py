"""Every industry guide can be chosen, and every skill that reads the company file uses the chosen one."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDES = sorted(p.stem for p in (ROOT / "guides" / "industries").glob("*.md"))
# These two manage the choice itself.
EXEMPT = {"brain", "industry"}


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


class IndustriesTest(unittest.TestCase):
    def test_every_guide_can_be_chosen(self):
        self.assertTrue(GUIDES)
        offered = re.findall(r"^> \d\. .*\(`([a-z0-9-]+)`\)$", read("skills/industry/SKILL.md"), re.M)
        self.assertEqual(sorted(offered), GUIDES)
        self.assertEqual(sorted(re.findall(r"^\| `([a-z0-9-]+)` \|", read("README.md"), re.M)), GUIDES)

    def test_skills_that_read_the_company_file_use_the_guide(self):
        for path in sorted((ROOT / "skills").glob("*/SKILL.md")):
            text = path.read_text(encoding="utf-8")
            if path.parent.name in EXEMPT or not re.search(r"^Reads:.*`brain/company\.md`", text, re.M):
                continue
            with self.subTest(skill=path.parent.name):
                self.assertIn("${CLAUDE_PLUGIN_ROOT}/guides/industries/", text)

    def test_guides_only_name_skills_that_exist(self):
        skills = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
        for name in GUIDES:
            section = read("guides/industries/%s.md" % name).split("## Skills")[1].split("## ")[0]
            with self.subTest(guide=name):
                self.assertLessEqual(set(re.findall(r"`([a-z-]+)`", section)), skills)


if __name__ == "__main__":
    unittest.main()
