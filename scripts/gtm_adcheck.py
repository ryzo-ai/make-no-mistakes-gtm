#!/usr/bin/env python3
"""Check the length of ad texts, because language models can't count.

Usage: gtm_adcheck.py ads.csv      columns: ad, platform, field, text

Limits checked on 2026-12-23. "hard" is refused by the platform; "soft" is the platform's own advice.
  Google    https://support.google.com/google-ads/answer/7684791
  LinkedIn  https://business.linkedin.com/advertise/ads/sponsored-content/single-image-ads/specs
  Meta      https://www.facebook.com/business/ads-guide/update/image  (image in Facebook feed)
"""

import csv
import sys
import unicodedata
from collections import Counter

LIMITS = {
    ("google", "headline"): (30, "hard"),
    ("google", "description"): (90, "hard"),
    ("google", "path"): (15, "hard"),
    ("linkedin", "headline"): (70, "soft"),
    ("linkedin", "intro"): (150, "soft"),
    ("meta", "headline"): (27, "soft"),
    ("meta", "primary text"): (150, "soft"),
}
MOST = {("google", "headline"): 15, ("google", "description"): 4, ("google", "path"): 2}


def length(platform, text):
    if platform != "google":
        return len(text)
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def check(rows):
    found, seen, counts = [], set(), Counter()

    def note(level, ad, message):
        found.append({"level": level, "ad": ad, "message": message})

    for row in rows:
        ad, platform, field, text = (str(row[k] or "").strip() for k in ("ad", "platform", "field", "text"))
        kind = (platform.lower(), field.lower())
        if kind not in LIMITS:
            note("error", ad, "unknown field: %s %s" % kind)
            continue
        if not text:
            note("error", ad, "empty %s %s" % kind)
            continue
        limit, strength = LIMITS[kind]
        size = length(kind[0], text)
        if size > limit:
            note("error" if strength == "hard" else "warning", ad,
                 "%s %s is %d characters, limit %d: %s" % (kind + (size, limit, text)))
        same = (ad, kind, text.casefold())
        if same in seen:
            note("error", ad, "%s %s used twice: %s" % (kind + (text,)))
        seen.add(same)
        counts[(ad, kind)] += 1
    for (ad, kind), count in counts.items():
        if count > MOST.get(kind, count):
            note("error", ad, "%d %s %ss, at most %d" % (count, kind[0], kind[1], MOST[kind]))
    return found


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print(__doc__)
        return 1
    try:
        with open(args[0], newline="", encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        found = check(rows)
    except KeyError as e:
        print("ERROR: missing column %s; needed: ad, platform, field, text" % e)
        return 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        print("ERROR: %s" % e)
        return 1
    for f in found:
        print("%s: ad %s: %s" % (f["level"], f["ad"], f["message"]))
    errors = sum(f["level"] == "error" for f in found)
    if not found:
        print("OK, %d line%s checked" % (len(rows), "" if len(rows) == 1 else "s"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
