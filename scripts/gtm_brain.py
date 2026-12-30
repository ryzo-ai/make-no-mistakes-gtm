#!/usr/bin/env python3
"""The brain: plain Markdown files with one sourced fact per line.

  - [guess] Reconciles payouts for online marketplaces (source: https://acme.com, 2026-12-22)

Usage: gtm_brain.py init | status | check | add --from facts.json | import <old context file>
       (all take --project <folder>, default: the current folder)
"""

import argparse
import datetime
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

TEMPLATE = Path(__file__).resolve().parent.parent / "brain-template"
STATUSES = ("guess", "confirmed", "wrong")
FACT_RX = re.compile(r"^[-*] \[(guess|confirmed|wrong)\]\s+(.+) \(source: (.+), (\d{4}-\d{2}-\d{2})\)\s*$", re.I)
BULLET_RX = re.compile(r"^\s*[-*] ")
TEARDOWN_RX = re.compile(r"^(.+)-(\d{4}-\d{2}-\d{2})(?:-(\d+))?$")


class Fact(NamedTuple):
    status: str
    text: str
    source: str
    date: str


def _one_line(value):
    return re.sub(r"\s+", " ", str(value)).strip()


def _same(text):
    return _one_line(text).casefold().rstrip(".!?;:, ")


def _parse_line(line):
    m = FACT_RX.match(line)
    return Fact(m.group(1).lower(), m.group(2).strip(), m.group(3).strip(), m.group(4)) if m else None


def parse_facts(text):
    return [f for f in map(_parse_line, text.splitlines()) if f]


def _loose_text(line):
    """The text of any bullet, also one the user edited by hand and that lost its tag or source."""
    fact = _parse_line(line)
    if fact:
        return fact.text
    if not BULLET_RX.match(line):
        return None
    return re.sub(r"\s*\(source:.*$", "", re.sub(r"^\s*[-*]\s+(\[\w+\]\s*)?", "", line), flags=re.I)


def format_fact(fact):
    return "- [%s] %s (source: %s, %s)" % fact


def _clean(fact):
    fact = Fact(*map(_one_line, fact))
    if fact.status not in STATUSES:
        raise ValueError("status must be guess, confirmed or wrong, not '%s'" % fact.status)
    if not fact.text or not fact.source:
        raise ValueError("a fact needs text and a source")
    try:
        datetime.datetime.strptime(fact.date, "%Y-%m-%d")
        if len(fact.date) != 10:
            raise ValueError
    except ValueError:
        raise ValueError("date must look like 2026-12-22, not '%s'" % fact.date)
    return fact


def _brain_file(project, name):
    """The path of a brain file; refuses anything that isn't a known file inside brain/."""
    parts = Path(name).parts
    known = {p.name for p in TEMPLATE.glob("*.md")}
    inside = len(parts) == 2 and parts[0] in ("accounts", "campaigns") and parts[1].endswith(".md")
    if not (inside or (len(parts) == 1 and name in known)):
        raise ValueError("not a brain file: %s" % name)
    return Path(project) / "brain" / name


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(tmp, 0o644)
        os.replace(tmp, str(path))
    except BaseException:
        os.unlink(tmp)
        raise


def init(project):
    created = []
    for template in sorted(TEMPLATE.glob("*.md")):
        path = Path(project) / "brain" / template.name
        if not path.exists():
            _write(path, template.read_text(encoding="utf-8"))
            created.append(path)
    return created


def _insert(lines, section, line):
    """Add line at the end of '## section', creating the section when it is missing."""
    heading = "## " + section
    at = next((i for i, l in enumerate(lines) if l.strip().casefold() == heading.casefold()), None)
    if at is None:
        return lines + ["", heading, line]
    end = next((i for i in range(at + 1, len(lines)) if lines[i].startswith(("# ", "## "))), len(lines))
    while end > at + 1 and not lines[end - 1].strip():
        end -= 1
    return lines[:end] + [line] + lines[end:]


def add(project, file, section, fact):
    """Add one fact. False when it is already known or was rejected; confirmed and wrong replace an earlier status."""
    path, fact = _brain_file(project, file), _clean(fact)
    init(project)
    if path.exists():
        lines = path.read_text(encoding="utf-8").splitlines()
    else:
        lines = ["# " + path.stem]
    for i, line in enumerate(lines):
        text = _loose_text(line)
        if text and _same(text) == _same(fact.text):
            known = _parse_line(line)
            if fact.status == "guess" or (known and known.status == fact.status):
                return False
            lines[i] = format_fact(fact)
            _write(path, "\n".join(lines) + "\n")
            return True
    _write(path, "\n".join(_insert(lines, _one_line(section), format_fact(fact))) + "\n")
    return True


def check(project):
    brain = Path(project) / "brain"
    if not brain.is_dir():
        return ["no brain folder in %s" % project]
    errors = []
    for path in sorted(brain.rglob("*.md")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if BULLET_RX.match(line) and not _parse_line(line):
                errors.append("%s:%d: needs [guess], [confirmed] or [wrong], and (source: ..., date)"
                              % (path.relative_to(brain).as_posix(), number))
    return errors


def status(project):
    files, brain = {}, Path(project) / "brain"
    for path in sorted(brain.rglob("*.md")):
        facts = parse_facts(path.read_text(encoding="utf-8"))
        files[path.relative_to(brain).as_posix()] = {
            "confirmed": sum(f.status == "confirmed" for f in facts),
            "guess": sum(f.status == "guess" for f in facts),
            "newest": max((f.date for f in facts), default=None),
        }
    newest = {}  # finished teardowns only
    for folder in (Path(project) / "teardowns").glob("*"):
        m = TEARDOWN_RX.match(folder.name)
        if m and (folder / "teardown.md").exists():
            run = (m.group(2), int(m.group(3) or 1), folder.name)
            newest[m.group(1)] = max(run, newest.get(m.group(1), run))
    return {"files": files, "teardowns": {domain: run[2] for domain, run in sorted(newest.items())}}


# ---------------------------------------------------------------- importing an older context file

# First match wins. Matched against a heading or a "**Label**:" in the old file.
IMPORT_MAP = [
    (r"pricing", "company.md", "Pricing"),
    (r"^stage", "company.md", "Stage"),
    (r"objection", "objections.md", "Objections and answers"),
    (r"win case|proof|case stud|testimonial|results", "proof.md", "Results"),
    (r"campaign", "campaigns/imported.md", "History"),
    (r"internal lingo|brand voice", "language.md", "Words we use"),
    (r"customer language|call insights", "language.md", "Words customers use"),
    (r"influencer|blocker", "personas.md", "Influencers"),
    (r"persona", "personas.md", "Buyers"),
    (r"trigger", "icp.md", "Triggers"),
    (r"icp|ideal customer|firmographic|target audience", "icp.md", "Firmographics"),
    (r"compet", "company.md", "Market"),
    (r"overview|product|service|differentiat", "company.md", "What we sell"),
]
UNSORTED = ("company.md", "Imported, to sort")
PLACEHOLDER_RX = re.compile(r"^\[[^\]]*\]$")
LABEL_RX = re.compile(r"^\*\*(.+?)\*\*:?\s*(.*)$")


def _place(heading):
    return next(((f, s) for rx, f, s in IMPORT_MAP if re.search(rx, heading, re.I)), None)


def _import_value(line, following):
    """The fact in one line of the old file as (label, text), or None when there is nothing in it."""
    line = line.strip()
    if not line or line.startswith(("```", "_Last updated", "---")):
        return None
    if line.startswith("|"):
        cells = [c.strip() for c in line.strip("|").split("|")]
        if re.match(r"^\s*\|[\s:|-]*-[\s:|-]*$", following) or re.match(r"^\|[\s:|-]*$", line):
            return None  # header, separator or empty row
        cells = [c for c in cells if c]
        text = ": ".join(cells[:2]) + (" (%s)" % ", ".join(cells[2:]) if cells[2:] else "")
        return None, text
    line = re.sub(r"^([-*]|\d+\.)\s+", "", line)
    m = LABEL_RX.match(line)
    label, text = (m.group(1).rstrip(":"), m.group(2).strip()) if m else (None, line)
    return None if not text or PLACEHOLDER_RX.match(text) else (label, text)


def import_context(project, source):
    source = Path(source)
    try:
        origin = source.resolve().relative_to(Path(project).resolve()).as_posix()
    except ValueError:
        origin = source.name
    today, count, top, sub = datetime.date.today().isoformat(), 0, "", ""
    lines = source.read_text(encoding="utf-8").splitlines()
    for i, line in enumerate(lines):
        heading = re.match(r"^(#{1,6})\s+(.*)", line)
        if heading:
            if len(heading.group(1)) <= 2:
                top, sub = heading.group(2).strip(), ""
            else:
                sub = heading.group(2).strip()
            continue
        value = _import_value(line, lines[i + 1] if i + 1 < len(lines) else "")
        if not value:
            continue
        label, text = value
        if label:
            text = "%s: %s" % (label, text)
        place = _place(sub) if sub else None
        if not place:
            place = _place(top)
            prefix = sub if place else (sub or top)
            if prefix and "[" not in prefix:
                text = "%s: %s" % (prefix, text)
        if label and place and place[0] in ("company.md", "personas.md"):
            place = _place(label) or place
        file, section = place or UNSORTED
        count += add(project, file, section, Fact("guess", text, origin, today))
    return count


# ---------------------------------------------------------------- command line

def _add_from(project, path):
    today = datetime.date.today().isoformat()
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        raise ValueError("%s must hold a list of facts" % path)
    ready = []
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError("fact %d: must be an object with file, section, text and source" % number)
        try:
            fact = _clean(Fact(row.get("status", "guess"), row["text"], row["source"], row.get("date", today)))
            _brain_file(project, row["file"])
            ready.append((row["file"], row["section"], fact))
        except KeyError as e:
            raise ValueError("fact %d: missing %s" % (number, e))
        except ValueError as e:
            raise ValueError("fact %d: %s" % (number, e))
    added = sum(add(project, *item) for item in ready)
    return "%d added, %d already known" % (added, len(ready) - added)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "status", "check", "add", "import"):
        command = sub.add_parser(name)
        command.add_argument("--project", default=".")
        if name == "add":
            command.add_argument("--from", dest="source", required=True, help="JSON list of facts")
        if name == "import":
            command.add_argument("source")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            print("%d files created" % len(init(args.project)))
        elif args.command == "status":
            print(json.dumps(status(args.project), indent=2))
        elif args.command == "check":
            errors = check(args.project)
            print("\n".join(errors) or "OK")
            return 1 if errors else 0
        elif args.command == "add":
            print(_add_from(args.project, args.source))
        else:
            print("%d facts imported" % import_context(args.project, args.source))
    except (ValueError, OSError) as e:
        print("ERROR: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
