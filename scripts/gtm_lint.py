#!/usr/bin/env python3
"""Check that every skill declares its brain files, points to things that exist, and holds nothing private.

Names that must stay out go in .private-terms, one per line. That file is never committed.

Usage: python3 scripts/gtm_lint.py [repo folder]
"""

import re
import sys
from pathlib import Path

PRIVATE_TERMS = ["/users/", "op://"]
TERMS_FILE = ".private-terms"
EXEMPT = {"scripts/gtm_lint.py", "tests/test_lint.py", TERMS_FILE}
SKIP_DIRS = {".git", ".superpowers", "__pycache__"}
BRAIN_FOLDERS = ("brain/accounts/", "brain/campaigns/")


def _brain_errors(rel, text, known):
    section = re.search(r"^## Brain[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not section:
        return ["%s: no '## Brain' section" % rel]
    errors = []
    for label in ("Reads:", "Writes:"):
        lines = re.findall(r"^%s[ \t]*(.*)$" % label, section.group(1), re.M)
        if len(lines) != 1:
            errors.append("%s: needs exactly one '%s' line, found %d" % (rel, label, len(lines)))
            continue
        names = re.findall(r"`([^`]+)`", lines[0])
        if not names and lines[0].strip().rstrip(".").lower() != "none":
            errors.append("%s: '%s' must list brain files or say none" % (rel, label))
        for name in names:
            if name not in known and not name.startswith(BRAIN_FOLDERS):
                errors.append("%s: '%s' lists unknown file %s" % (rel, label, name))
    return errors


def _reference_errors(root, rel, text):
    """A header that can't be read, and skills or files the text points to that don't exist."""
    errors = []
    if re.search(r"^description: (?![\"']).*: ", text, re.M):
        errors.append("%s: a colon plus space in the description breaks the header" % rel)
    # A permission rule matches the command literally, and Claude writes the path with or without quotes.
    rules = re.findall(r"Bash\(python3 (\"?)\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)\"? \*\)", text)
    for path in sorted({path for _, path in rules}):
        if len({quote for quote, name in rules if name == path}) < 2:
            errors.append("%s: allow %s both with and without quotes" % (rel, path))
    for name in sorted(set(re.findall(r"\bgtm:([a-z][a-z-]*)", text))):
        if not (root / "skills" / name / "SKILL.md").exists():
            errors.append("%s: mentions gtm:%s, which doesn't exist" % (rel, name))
    for path in sorted(set(re.findall(r"\$\{CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", text))):
        if not (root / path).exists():
            errors.append("%s: points to %s, which doesn't exist" % (rel, path))
    return errors


def lint(root):
    root = Path(root)
    known = {"brain/" + p.name for p in (root / "brain-template").glob("*.md")}
    terms = list(PRIVATE_TERMS)
    if (root / TERMS_FILE).exists():
        lines = (root / TERMS_FILE).read_text(encoding="utf-8").splitlines()
        terms += [l.strip().casefold() for l in lines if l.strip() and not l.startswith("#")]
    errors = []
    for path in sorted(root.rglob("SKILL.md")):
        rel = path.relative_to(root)
        if not SKIP_DIRS & set(rel.parts):
            text = path.read_text(encoding="utf-8")
            errors += _brain_errors(rel.as_posix(), text, known) + _reference_errors(root, rel.as_posix(), text)
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if not path.is_file() or SKIP_DIRS & set(rel.parts) or rel.as_posix() in EXEMPT:
            continue
        try:
            text = path.read_text(encoding="utf-8").casefold()
        except UnicodeDecodeError:
            continue  # binary file
        errors += ["%s: contains private term '%s'" % (rel.as_posix(), t) for t in terms if t in text]
    return errors


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    root = Path(args[0]) if args else Path(__file__).resolve().parent.parent
    errors = lint(root)
    if not (root / TERMS_FILE).exists():
        print("note: no %s file, so only general patterns were checked" % TERMS_FILE)
    print("\n".join(errors) if errors else "OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
