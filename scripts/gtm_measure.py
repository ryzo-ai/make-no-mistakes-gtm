#!/usr/bin/env python3
"""Tell a real result from luck. Rates only: replies per company, leads per click, and so on.

Usage:
  gtm_measure.py goal    --count 3 --total 150 --expected 2%            result against the expectation
  gtm_measure.py compare --a 12 --a-total 400 --b 25 --b-total 410      two variants
  gtm_measure.py size    --from 2% --to 3%                              how many per variant a test needs

Ranges are 95% ranges (Wilson for one rate, Newcombe for a difference). Sample size: 5% level, 80% power.
"""

import argparse
import json
import math
import sys

Z = 1.959964
Z_POWER = 0.841621
WIDE = 0.5  # a range wider than half the expected rate, on either side, says too little


def _rate(value):
    if not 0 < value < 1:
        raise ValueError("a rate must be between 0% and 100%, for example 2% or 0.02")
    return value


def interval(count, total):
    if total <= 0 or not 0 <= count <= total:
        raise ValueError("need 0 <= count <= total, and a total above 0")
    p, z2 = count / total, Z * Z
    middle = p + z2 / (2 * total)
    spread = Z * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total))
    low, high = (middle - spread) / (1 + z2 / total), (middle + spread) / (1 + z2 / total)
    return (0.0 if count == 0 else low), (1.0 if count == total else high)


def goal(count, total, expected):
    _rate(expected)
    low, high = interval(count, total)
    if high < expected:
        verdict = "below expectation"
    elif low > expected:
        verdict = "above expectation"
    elif low >= expected * (1 - WIDE) and high <= expected * (1 + WIDE):
        verdict = "in line with expectation"
    else:
        verdict = "too early to tell"
    return {"rate": count / total, "range": [low, high], "expected": expected, "verdict": verdict}


def compare(a, a_total, b, b_total):
    (al, ah), (bl, bh) = interval(a, a_total), interval(b, b_total)
    pa, pb = a / a_total, b / b_total
    low = pa - pb - math.sqrt((pa - al) ** 2 + (bh - pb) ** 2)
    high = pa - pb + math.sqrt((ah - pa) ** 2 + (pb - bl) ** 2)
    verdict = "A is better" if low > 0 else "B is better" if high < 0 else "no clear difference"
    return {"a": pa, "b": pb, "difference": [low, high], "verdict": verdict}


def size(start, target):
    _rate(start), _rate(target)
    if start == target:
        raise ValueError("the two rates must differ")
    middle = (start + target) / 2
    top = Z * math.sqrt(2 * middle * (1 - middle)) + Z_POWER * math.sqrt(start * (1 - start) + target * (1 - target))
    return math.ceil(top ** 2 / (start - target) ** 2)


def _parse_rate(text):
    text = text.strip()
    try:
        return float(text[:-1]) / 100 if text.endswith("%") else float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("'%s' is not a rate; write 2%% or 0.02" % text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.replace("%", "%%"),
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("goal")
    one.add_argument("--count", type=int, required=True)
    one.add_argument("--total", type=int, required=True)
    one.add_argument("--expected", type=_parse_rate, required=True)
    two = sub.add_parser("compare")
    for name in ("--a", "--a-total", "--b", "--b-total"):
        two.add_argument(name, type=int, required=True)
    need = sub.add_parser("size")
    need.add_argument("--from", dest="start", type=_parse_rate, required=True)
    need.add_argument("--to", dest="target", type=_parse_rate, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "goal":
            result = goal(args.count, args.total, args.expected)
        elif args.command == "compare":
            result = compare(args.a, args.a_total, args.b, args.b_total)
        else:
            result = {"needed_per_variant": size(args.start, args.target)}
    except ValueError as e:
        print("ERROR: %s" % e)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
