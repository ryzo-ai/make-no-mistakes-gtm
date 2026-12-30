#!/usr/bin/env python3
"""How many users were active during each period after they signed up. Unfinished periods are left out.

The CSV has one row per user per active day, with the columns user, signup and active (dates like 2026-12-01).
Leave active empty for someone who never came back.

Usage: gtm_cohort.py export.csv [--period day|week|month] [--periods 8] [--as-of 2026-12-20]
"""

import argparse
import csv
import datetime
import sys
from collections import defaultdict

DAYS = {"day": 1, "week": 7, "month": 30}
SMALL = 100


def load(path):
    """{user: (signup date, {active dates})}"""
    users = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = {"user", "signup", "active"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError("missing column: %s (the columns must be separated by commas)" % ", ".join(sorted(missing)))
        for n, row in enumerate(reader, 2):
            user = (row["user"] or "").strip()
            if not user:
                raise ValueError("line %d: no user" % n)
            if "@" in user:
                raise ValueError("line %d: use a random ID, not an email address" % n)
            try:
                signup = datetime.date.fromisoformat((row["signup"] or "").strip()[:10])
                text = (row["active"] or "").strip()[:10]
                active = datetime.date.fromisoformat(text) if text else None
            except ValueError:
                raise ValueError("line %d: dates must look like 2026-12-01" % n)
            if max(signup, active or signup) > datetime.date.today() + datetime.timedelta(days=1):
                raise ValueError("line %d: date in the future" % n)
            if users.setdefault(user, (signup, set()))[0] != signup:
                raise ValueError("line %d: user has two sign-up dates" % n)
            if active and active < signup:
                raise ValueError("line %d: active before sign-up" % n)
            if active:
                users[user][1].add(active)
    if not users:
        raise ValueError("no rows")
    return users


def cohorts(users, length, periods, as_of):
    """[(first sign-up day of the week, size, [active users or None if the period isn't over for everyone])]"""
    groups = defaultdict(list)
    for signup, active in users.values():
        if signup <= as_of:
            groups[signup - datetime.timedelta(days=signup.weekday())].append((signup, active))
    out = []
    for start in sorted(groups):
        members = groups[start]
        last_signup = start + datetime.timedelta(days=6)
        counts = []
        for p in range(1, periods + 1):
            if last_signup + datetime.timedelta(days=(p + 1) * length - 1) > as_of:
                counts.append(None)
                continue
            counts.append(sum(any(p * length <= (d - s).days < (p + 1) * length for d in a) for s, a in members))
        out.append((start, len(members), counts))
    return out


def table(rows, period, periods):
    share = lambda a, n: "%.1f%%" % (100.0 * a / n)
    head = ["signed up in week of", "users"] + ["%s %d" % (period, p) for p in range(1, periods + 1)]
    lines = [head, ["---"] * len(head)]
    for start, size, counts in rows:
        lines.append([start.isoformat(), str(size)] + ["" if c is None else share(c, size) for c in counts])
    return "\n".join("| " + " | ".join(l) + " |" for l in lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv")
    parser.add_argument("--period", choices=sorted(DAYS), default="week")
    parser.add_argument("--periods", type=int, default=8)
    parser.add_argument("--as-of", type=datetime.date.fromisoformat, help="last complete day in the data")
    args = parser.parse_args(argv)
    if not 1 <= args.periods <= 60:
        parser.error("--periods must be 1 to 60")
    try:
        users = load(args.csv)
    except UnicodeDecodeError:
        print("error: save the file as CSV with UTF-8 encoding", file=sys.stderr)
        return 1
    except (OSError, ValueError, csv.Error) as e:
        print("error: %s" % e, file=sys.stderr)
        return 1
    last = max(d for s, a in users.values() for d in a | {s})
    as_of = args.as_of or min(last, datetime.date.today())
    if as_of > datetime.date.today() or as_of < min(s for s, _ in users.values()):
        print("error: --as-of must be between the first sign-up and today", file=sys.stderr)
        return 1
    rows = cohorts(users, DAYS[args.period], args.periods, as_of)
    print(table(rows, args.period, args.periods))
    print("\nData up to %s. %s 1 starts %d day(s) after sign-up. A share counts people active during that period, "
          "not people who came back at any time after it. Empty means the period isn't over for the whole group."
          % (as_of, args.period.capitalize(), DAYS[args.period]))
    if not args.as_of:
        print("Note: no --as-of given. If %s isn't a complete day, the newest numbers are too low." % last)
    elif as_of > last:
        print("Note: nothing happened in the file after %s. If the export stops there, use --as-of %s." % (last, last))
    if any(size < SMALL for _, size, _ in rows):
        print("Groups under %d users move a lot by chance." % SMALL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
