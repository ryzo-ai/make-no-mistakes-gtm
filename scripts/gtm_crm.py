#!/usr/bin/env python3
"""Count what is in a CRM export. Reads files only; changes nothing. Output names rows, not companies or people.

Usage:
  gtm_crm.py records contacts.csv --key email          duplicates, empty fields, one value spelled several ways
  gtm_crm.py deals deals.csv [--by source] [--since 2026-01-01] [--idle 30]     open deals and win rate
  gtm_crm.py forecast deals.csv --from 2027-01-01 --to 2027-03-31 [--target 50000]

Deals need these columns: name, status, amount, created, close_date. Extra columns are allowed;
owner, last_activity and currency are checked when they exist.
status is open, won or lost. Dates look like 2027-01-31. Amounts are plain numbers: 1200 or 1200.50.
For a closed deal, close_date is the day it was won or lost.

Rows that aren't clear stop the count, unless you add --skip-unclear.
An export with other names doesn't need retyping. Say what is what; every stage you don't name counts as open:
  --col status=Stage --col "created=Create date" --won "Closed won" --lost "Closed lost"
"""

import argparse
import csv
import datetime
import math
import random
import re
import statistics
import sys
from collections import defaultdict

from gtm_measure import interval

NEEDED = ("name", "status", "amount", "created", "close_date")
KNOWN = NEEDED + ("owner", "last_activity", "currency")
AMOUNT_RX = re.compile(r"\d+(\.\d{1,2})?")
ENOUGH = 10   # deals before "longer than usual" or "similar deals" means anything
FEW = 20      # closed deals below which the win rate is weak
RUNS = 10000


def _date(text):
    text = re.sub(r"[ T]\d{2}:\d{2}.*$", "", text)  # exports often add a time
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError("'%s' is not a date like 2027-01-31" % text)
    try:
        return datetime.datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("'%s' is not an existing date" % text)


def _text(row):
    return {k: (v or "").strip() for k, v in row.items() if isinstance(k, str) and not isinstance(v, list)}


def rename(rows, columns, won=(), lost=()):
    """Give the columns and stages of an export our names. Returns the rows and the stages counted as open."""
    for pair in columns:
        ours, _, theirs = pair.partition("=")
        if ours not in KNOWN or theirs not in rows[0]:
            raise ValueError("--col %s: write ours=theirs, with ours one of %s, and theirs a column in the file" % (
                pair, ", ".join(KNOWN)))
        for row in rows:
            row[ours] = row[theirs]
    if not (won or lost):
        return rows, []
    stages = {w.strip().lower(): name for name, words in (("won", won), ("lost", lost)) for w in words}
    found = {(row.get("status") or "").strip() for row in rows}
    unknown = [w for w in list(won) + list(lost) if w.strip().lower() not in {f.lower() for f in found}]
    if unknown:
        raise ValueError("no deal has the stage: " + ", ".join(unknown))
    for row in rows:
        stage = (row.get("status") or "").strip()
        row["status"] = stages.get(stage.lower(), "open") if stage else ""
    return rows, sorted(f for f in found if f and f.lower() not in stages)


def parse_deals(rows, today):
    """Deals with real dates and numbers, and (row, message) for everything that isn't clear."""
    deals, errors, currency = [], [], None
    for number, row in enumerate(rows, 2):  # row 1 is the header
        deal = {**_text(row), "row": number}
        try:
            deal["status"] = deal["status"].lower()
            if deal["status"] not in ("open", "won", "lost"):
                raise ValueError("status must be open, won or lost, not '%s'" % deal["status"])
            if deal["amount"] and not AMOUNT_RX.fullmatch(deal["amount"]):
                raise ValueError("amount '%s' is not a plain number like 1200 or 1200.50" % deal["amount"])
            deal["amount"] = float(deal["amount"]) if deal["amount"] else None
            deal["created"] = _date(deal["created"])
            deal["close_date"] = _date(deal["close_date"]) if deal["close_date"] else None
            if deal.get("last_activity"):
                deal["last_activity"] = _date(deal["last_activity"])
            if deal["created"] > today:
                raise ValueError("created in the future")
            if deal["status"] != "open":
                if not deal["close_date"]:
                    raise ValueError("closed without a close date")
                if deal["close_date"] > today:
                    raise ValueError("closed in the future")
                if deal["close_date"] < deal["created"]:
                    raise ValueError("closed before it was created")
            if deal.get("currency"):
                currency = currency or deal["currency"].upper()
                if deal["currency"].upper() != currency:
                    raise ValueError("another currency than the rows above; convert first")
            deals.append(deal)
        except ValueError as e:
            errors.append((number, str(e)))
    return deals, errors


def _days(deal):
    return (deal["close_date"] - deal["created"]).days


def problems(deals, today, idle=None):
    """What is wrong with the open deals: {problem: [rows]}."""
    is_open = [d for d in deals if d["status"] == "open"]
    found = {
        "no amount": [d["row"] for d in is_open if d["amount"] is None],
        "no close date": [d["row"] for d in is_open if not d["close_date"]],
        "close date has passed": [d["row"] for d in is_open if d["close_date"] and d["close_date"] < today],
    }
    if any("owner" in d for d in deals):
        found["no owner"] = [d["row"] for d in is_open if not d.get("owner")]
    took = sorted(_days(d) for d in deals if d["status"] == "won")
    if len(took) >= ENOUGH:
        limit = took[math.ceil(0.9 * len(took)) - 1]
        found["open longer than 9 in 10 won deals took (%d days)" % limit] = [
            d["row"] for d in is_open if (today - d["created"]).days > limit]
    if idle is not None:
        found["no activity in the last %d days" % idle] = [
            d["row"] for d in is_open if not d.get("last_activity") or (today - d["last_activity"]).days > idle]
    return found


def history(deals):
    groups = {s: [d for d in deals if d["status"] == s] for s in ("won", "lost", "open")}
    closed = len(groups["won"]) + len(groups["lost"])
    return {
        **{s: len(g) for s, g in groups.items()},
        "won_amount": sum(d["amount"] or 0 for d in groups["won"]),
        "range": interval(len(groups["won"]), closed) if closed else None,
        "days_to_win": statistics.median(map(_days, groups["won"])) if groups["won"] else None,
        "days_to_lose": statistics.median(map(_days, groups["lost"])) if groups["lost"] else None,
    }


def by_column(deals, column):
    groups = defaultdict(list)
    for d in deals:
        groups[str(d.get(column) or "").strip().lower() or "(empty)"].append(d)
    return {k: history(g) for k, g in sorted(groups.items(), key=lambda i: -len(i[1]))}


def _chance(deal, deals, start, end, today, win_rate):
    """Of the deals that were still open at this deal's age, how many were won in the time that is left?

    Deals still open today count as not won, once they are older than this deal will be at the end of the period.
    With few similar deals the overall win rate weighs in as one extra deal.
    """
    age, first, last = ((day - deal["created"]).days for day in (today, max(start, today), end))
    similar = [d for d in deals if (d["status"] != "open" and _days(d) > age)
               or (d["status"] == "open" and (today - d["created"]).days >= last)]
    in_time = sum(d["status"] == "won" and first <= _days(d) <= last for d in similar)
    chance = in_time / len(similar) if len(similar) >= ENOUGH else (in_time + win_rate) / (len(similar) + 1)
    return {"row": deal["row"], "amount": deal["amount"], "age": age, "chance": chance, "won": in_time, "of": len(similar)}


def forecast(deals, start, end, today, target=None):
    """Add up the open deals dated in the period, each at its own chance, and simulate the range around that sum."""
    n_won = sum(d["status"] == "won" for d in deals)
    n_lost = sum(d["status"] == "lost" for d in deals)
    if not n_won:
        raise ValueError("no won deals, so there is nothing to base a chance on")
    booked = sum(d["amount"] or 0 for d in deals if d["status"] == "won" and start <= d["close_date"] <= end)
    is_open = [d for d in deals if d["status"] == "open"]
    due = [d for d in is_open if d["close_date"] and max(start, today) <= d["close_date"] <= end]
    counted = [_chance(d, deals, start, end, today, n_won / (n_won + n_lost)) for d in due if d["amount"] is not None]
    # The history itself is a sample. Moving all chances up or down together shows that; little history moves them more.
    usual = (n_won + 1) / (n_won + n_lost + 2)
    dice, totals, nothing = random.Random(1), [], 0
    for _ in range(RUNS):
        luck = dice.betavariate(n_won + 1, n_lost + 1) / usual
        wins = [d["amount"] for d in counted if dice.random() < d["chance"] * luck]
        nothing += not wins
        totals.append(booked + sum(wins))
    totals.sort()
    open_amount = sum(d["amount"] for d in counted)
    biggest = max(counted, key=lambda d: d["amount"], default=None)
    return {
        "booked": booked, "counted": len(counted), "open_amount": open_amount, "deals": counted,
        "average": booked + sum(d["amount"] * d["chance"] for d in counted),
        "low": totals[RUNS // 10], "high": totals[RUNS * 9 // 10], "nothing": nothing / RUNS,
        "chance": None if target is None else sum(t >= target for t in totals) / RUNS,
        "biggest": (biggest["row"], biggest["amount"] / open_amount) if open_amount else None,
        "overdue": [d["row"] for d in is_open if d["close_date"] and d["close_date"] < today],
        "no_amount": [d["row"] for d in due if d["amount"] is None],
        "no_date": [d["row"] for d in is_open if not d["close_date"]],
        "outside": [d["row"] for d in is_open if d["close_date"] and d["close_date"] >= today and d not in due],
        "won": n_won, "closed": n_won + n_lost,
    }


def records(rows, key):
    rows = [_text(r) for r in rows]
    if key not in rows[0]:
        raise ValueError("no column '%s'" % key)
    same, spellings = defaultdict(list), {}
    for number, row in enumerate(rows, 2):
        if row[key]:
            same[row[key].lower()].append(number)
    for column in rows[0]:
        if column == key:
            continue
        variants = defaultdict(set)
        for row in rows:
            if row.get(column):
                variants[re.sub(r"[\W_]+", "", row[column]).lower()].add(row[column])
        several = [sorted(v) for k, v in variants.items() if k and len(v) > 1]
        if several:
            spellings[column] = several
    return {"duplicates": [n for n in same.values() if len(n) > 1], "spellings": spellings,
            "filled": {c: sum(bool(r.get(c)) for r in rows) for c in rows[0]}}


# ---------------------------------------------------------------- command line

def _rows(numbers):
    shown = ", ".join(map(str, numbers[:15])) + (", ..." if len(numbers) > 15 else "")
    return "row%s %s" % ("" if len(numbers) == 1 else "s", shown)


def _history_line(h):
    line = "%d won, %d lost, %d open, won amount %s" % (h["won"], h["lost"], h["open"], format(h["won_amount"], ",.0f"))
    if h["range"]:
        line += ", win rate %.0f%% (range %.0f%% to %.0f%%)" % (
            100 * h["won"] / (h["won"] + h["lost"]), 100 * h["range"][0], 100 * h["range"][1])
    return line


def _print_deals(deals, args):
    is_open = sum(d["status"] == "open" for d in deals)
    print("OPEN DEALS")
    priced = [d for d in deals if d["status"] == "open" and d["amount"]]
    if priced:
        total, largest = sum(d["amount"] for d in priced), max(priced, key=lambda d: d["amount"])
        print("open amount: %s in %d of %d deals, largest is row %d with %.0f%%" % (
            format(total, ",.0f"), len(priced), is_open, largest["row"], 100 * largest["amount"] / total))
    for name, found in problems(deals, args.today, args.idle).items():
        print("%s: %d of %d%s" % (name, len(found), is_open, " (%s)" % _rows(found) if found else ""))
    past = [d for d in deals if d["status"] == "open" or not args.since or d["close_date"] >= args.since]
    h = history(past)
    print("\nHISTORY%s" % (" since %s" % args.since if args.since else ""))
    print(_history_line(h))
    if h["days_to_win"] is not None:
        print("median days to win: %g" % h["days_to_win"])
    if h["days_to_lose"] is not None:
        print("median days to lose: %g" % h["days_to_lose"])
    if args.by:
        print("\nBY %s" % args.by.upper())
        for name, group in by_column(past, args.by).items():
            print("%s: %s" % (name, _history_line(group)))


def _print_forecast(deals, args):
    f = forecast(deals, args.start, args.end, args.today, args.target)
    money = lambda n: format(n, ",.0f")
    print("already won in the period: %s" % money(f["booked"]))
    print("open deals counted: %d, together %s" % (f["counted"], money(f["open_amount"])))
    for d in sorted(f["deals"], key=lambda d: -d["amount"] * d["chance"]):
        print("  row %d: %s, %d days old, chance %.0f%%, counts for %s (%d of %d similar deals won in time)" % (
            d["row"], money(d["amount"]), d["age"], 100 * d["chance"], money(d["amount"] * d["chance"]), d["won"], d["of"]))
    print("average %s: what was won plus the sum of 'counts for'" % money(f["average"]))
    print("range %s to %s (8 in 10 outcomes)" % (money(f["low"]), money(f["high"])))
    print("chance that none of these deals is won: %.0f%%" % (100 * f["nothing"]))
    if f["chance"] is not None:
        print("chance of reaching %s: %.0f%%" % (money(args.target), 100 * f["chance"]))
    print("win rate behind it: %d of %d closed deals (%.0f%%)" % (f["won"], f["closed"], 100 * f["won"] / f["closed"]))
    for name, label in (("overdue", "close date has passed"), ("no_amount", "no amount"), ("no_date", "no close date"),
                        ("outside", "dated outside the period")):
        if f[name]:
            print("left out, %s: %d (%s)" % (label, len(f[name]), _rows(f[name])))
    if f["biggest"] and f["counted"] > 1 and f["biggest"][1] > 1 / 3:
        print("warning: row %d is %.0f%% of the open amount" % (f["biggest"][0], 100 * f["biggest"][1]))
    if f["closed"] < FEW:
        print("warning: only %d closed deal%s, so the win rate is weak" % (f["closed"], "" if f["closed"] == 1 else "s"))
    few = [d["row"] for d in f["deals"] if d["of"] < ENOUGH]
    if few:
        print("warning: fewer than %d similar deals, so the win rate weighs in: %s" % (ENOUGH, _rows(few)))
    print("note: a chance follows from age and time left. Stage and what you know about a deal are not in it")
    print("note: deals that don't exist yet are not in here")


def _print_records(rows, args):
    r = records(rows, args.key)
    print("%d records" % len(rows))
    for column, count in r["filled"].items():
        print("%s: filled in %d (%.0f%%)" % (column, count, 100 * count / len(rows)))
    print("same %s: %d group%s" % (args.key, len(r["duplicates"]), "" if len(r["duplicates"]) == 1 else "s"))
    for numbers in r["duplicates"][:15]:
        print("  " + _rows(numbers))
    for column, groups in r["spellings"].items():
        print("%s: %d value%s spelled more than one way" % (column, len(groups), "" if len(groups) == 1 else "s"))


def _parser():
    def day(text):
        try:
            return _date(text)
        except ValueError as e:
            raise argparse.ArgumentTypeError(str(e))

    parser = argparse.ArgumentParser(description=__doc__.replace("%", "%%"),
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("records")
    one.add_argument("file")
    one.add_argument("--key", required=True, help="the column that should be unique, such as email or domain")
    two = sub.add_parser("deals")
    two.add_argument("--by", help="split by a column, such as source or owner")
    two.add_argument("--since", type=day, help="count only deals closed on or after this date")
    two.add_argument("--idle", type=int, help="flag open deals without activity for this many days")
    three = sub.add_parser("forecast")
    three.add_argument("--from", dest="start", type=day, required=True)
    three.add_argument("--to", dest="end", type=day, required=True)
    three.add_argument("--target", type=float)
    for command in (two, three):
        command.add_argument("file")
        command.add_argument("--col", action="append", default=[], help="ours=theirs, for example status=Stage")
        command.add_argument("--won", action="append", default=[], help="stage that means won")
        command.add_argument("--lost", action="append", default=[], help="stage that means lost")
        command.add_argument("--skip-unclear", action="store_true", help="leave out rows that can't be read, and name them")
        command.add_argument("--today", type=day, default=datetime.date.today())
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        with open(args.file, newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle)
            rows = list(reader)
        if not rows:
            raise ValueError("the file has no rows")
        if args.command == "records":
            _print_records(rows, args)
            return 0
        rows, still_open = rename(rows, args.col, args.won, args.lost)
        missing = [c for c in NEEDED if c not in rows[0]]
        if missing:
            raise ValueError("missing column: %s. Use --col ours=theirs. The file has: %s" % (
                ", ".join(missing), ", ".join(c for c in rows[0] if c)))
        if args.command == "forecast" and not (args.start <= args.end and args.today <= args.end):
            raise ValueError("--from must be before --to, and the period can't be over yet")
        if getattr(args, "by", None) and args.by not in rows[0]:
            raise ValueError("no column '%s'" % args.by)
        deals, errors = parse_deals(rows, args.today)
        if errors:
            for number, message in errors[:15]:
                print("row %d: %s" % (number, message))
            if not (args.skip_unclear and deals):
                raise ValueError("%d of %d rows are not clear, so nothing was counted. Fix them in the CRM, "
                                 "or leave them out with --skip-unclear" % (len(errors), len(rows)))
            print("left out: %d of %d rows\n" % (len(errors), len(rows)))
        if still_open:
            print("counted as open: %s\n" % ", ".join(still_open))
        (_print_deals if args.command == "deals" else _print_forecast)(deals, args)
    except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
        print("ERROR: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
