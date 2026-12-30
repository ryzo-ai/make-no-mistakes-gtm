#!/usr/bin/env python3
"""Check a list of emails before it goes into a sending tool. Changes and sends nothing.

Usage: gtm_sendlist.py send.csv [--blocked do-not-contact.txt]

Columns: email, company, country, basis, and per step subject_1, body_1, body_2, ...
"basis" is why you may write to this person (customer, consent, published address, ...).
The blocked file holds one address or domain per line. A blocked domain covers its subdomains.
Output names rows, not people.
"""

import argparse
import csv
import re
import sys
from collections import defaultdict

NEEDED = ("email", "company", "country", "basis", "subject_1", "body_1")
EMAIL_RX = re.compile(r"[^@\s,;<>\"]+@(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*[a-z0-9]", re.I)
LEFT_RX = re.compile(r"\{\{?[^{}]*\}?\}|\[(?!\d+\])[^\]\n]+\](?!\()|<[a-z][a-z _-]*>", re.I)
ROLES = {"info", "contact", "hello", "sales", "support", "admin", "office", "team", "mail"}


def _blocked(email, blocked):
    parts = email.split("@")[1].split(".")
    return email in blocked or any(".".join(parts[i:]) in blocked for i in range(len(parts)))


def check(rows, blocked):
    found, seen, people = [], set(), defaultdict(list)
    blocked = {b.strip().lower().lstrip("@") for b in blocked}

    def note(level, number, message):
        found.append({"level": level, "row": number, "message": message})

    for number, row in enumerate(rows, 2):  # row 1 is the header
        values = {k: (v or "").strip() for k, v in row.items() if isinstance(k, str) and not isinstance(v, list)}
        email = values["email"].lower()
        if not EMAIL_RX.fullmatch(email):
            note("error", number, "not a valid address")
        else:
            if email in seen:
                note("error", number, "same address as an earlier row")
            elif _blocked(email, blocked):
                note("error", number, "on the do-not-contact list")
            elif email.split("@")[0] in ROLES:
                note("warning", number, "a shared mailbox, not a person")
            seen.add(email)
            people[values["company"].lower() or email.split("@")[1]].append(number)
        for column in ("country", "basis"):
            if not values[column]:
                note("error", number, "no " + column)
        for column, text in values.items():
            if not re.fullmatch(r"(subject|body)_\d+", column):
                continue
            if not text and (column.startswith("body") or column == "subject_1"):
                note("error", number, "empty " + column)
            left = LEFT_RX.search(text)
            if left:
                note("error", number, "%s still contains %s" % (column, left.group(0)))
    for numbers in people.values():
        if len(numbers) > 2:
            note("warning", numbers[0], "%d people at one company (rows %s)" % (len(numbers), ", ".join(map(str, numbers))))
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--blocked", help="file with addresses and domains that must not be contacted")
    args = parser.parse_args(argv)
    try:
        with open(args.file, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            missing = [c for c in NEEDED if c not in (reader.fieldnames or [])]
            if missing:
                raise ValueError("missing column: " + ", ".join(missing))
            rows = list(reader)
        if not rows:
            raise ValueError("the file has no rows")
        blocked = []
        if args.blocked:
            with open(args.blocked, encoding="utf-8-sig") as handle:
                blocked = [line.strip() for line in handle if line.strip() and not line.startswith("#")]
    except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
        print("ERROR: %s" % e)
        return 1
    found = check(rows, blocked)
    for f in found:
        print("%s: row %d: %s" % (f["level"], f["row"], f["message"]))
    errors = sum(f["level"] == "error" for f in found)
    print("%d row%s checked, %d error%s, %d warning%s" % (
        len(rows), "" if len(rows) == 1 else "s", errors, "" if errors == 1 else "s",
        len(found) - errors, "" if len(found) - errors == 1 else "s"))
    print("checked against %d do-not-contact entries" % len(blocked) if args.blocked
          else "warning: no do-not-contact list given")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
