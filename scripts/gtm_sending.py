#!/usr/bin/env python3
"""Check the public mail records of a sending domain: MX, SPF, DKIM and DMARC.

Usage: gtm_sending.py acme.com [--selector google]

It only reads public DNS, through https://dns.google, so Google sees which domain is looked up.
"ok" means the record is there and readable. It doesn't mean that mail arrives in the inbox.
"unknown" means it couldn't be checked, which isn't the same as missing.
"""

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from gtm_collect import normalise_domain

SELECTORS = ("google", "selector1", "selector2", "default", "k1", "k2", "s1", "s2", "dkim", "mail")
TYPES = {"MX": 15, "TXT": 16}
SPF_LIMIT = 10  # RFC 7208, section 4.6.4: at most ten terms that need a DNS lookup


def unquote(data):
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', data)
    return "".join(parts) if parts else data


def dns(name, kind):
    query = urllib.parse.urlencode({"name": name, "type": kind})
    with urllib.request.urlopen("https://dns.google/resolve?" + query, timeout=10) as response:
        answer = json.load(response)
    if answer.get("Status") not in (0, 3):  # 3: the name doesn't exist, so there is no record
        raise OSError("DNS error %s" % answer.get("Status"))
    return [unquote(a["data"]) for a in answer.get("Answer", []) if a.get("type") == TYPES[kind]]


def _spf(name, lookup):
    return [t for t in lookup(name, "TXT") if re.match(r"v=spf1(\s|$)", t, re.I)]


def _spf_lookups(record, lookup, budget):
    """Terms that need a lookup, also inside includes. Stops once there are more than `budget`."""
    count = 0
    for term in record.split()[1:]:
        term = term.lstrip("+-~?").lower()
        if not re.match(r"(include:|a([:/]|$)|mx([:/]|$)|ptr(:|$)|exists:|redirect=)", term):
            continue
        count += 1
        if count > budget:
            return count
        nested = re.match(r"(?:include:|redirect=)([^%]+)$", term)
        if nested:
            for inner in _spf(nested.group(1), lookup)[:1]:
                count += _spf_lookups(inner, lookup, budget - count)
    return count


def check_mx(domain, selector, lookup):
    hosts = [h.split()[-1].rstrip(".") for h in lookup(domain, "MX")]
    if not any(hosts):
        return "problem", "no mail server, so replies can't arrive"
    return "ok", ", ".join(sorted(hosts)[:3])


def check_spf(domain, selector, lookup):
    records = _spf(domain, lookup)
    if not records:
        return "problem", "no SPF record"
    if len(records) > 1:
        return "problem", "%d SPF records; only one is allowed" % len(records)
    if re.search(r"\s\+?all(\s|$)", records[0], re.I):
        return "problem", "allows every server to send: " + records[0]
    if _spf_lookups(records[0], lookup, SPF_LIMIT) > SPF_LIMIT:
        return "problem", "needs more than %d DNS lookups, so receivers may reject it: %s" % (SPF_LIMIT, records[0])
    return "ok", records[0]


def check_dkim(domain, selector, lookup):
    names = (selector,) if selector else SELECTORS
    with ThreadPoolExecutor(5) as pool:
        answers = list(pool.map(lambda s: lookup("%s._domainkey.%s" % (s, domain), "TXT"), names))
    keys = {s: t for s, found in zip(names, answers) for t in found if re.search(r"(^|;)\s*p=", t)}
    live = [s for s, t in keys.items() if re.search(r"(^|;)\s*p=\s*[^;\s]", t)]
    if live:
        return "ok", "key found for selector " + ", ".join(live)
    if keys:
        return "problem", "the key for %s is withdrawn (empty)" % ", ".join(keys)
    if selector:
        return "problem", "no key for selector " + selector
    return "unknown", "no key under the usual names; look up the selector in the mail provider and use --selector"


def check_dmarc(domain, selector, lookup):
    labels = domain.split(".")
    for start in range(len(labels) - 1):
        name = ".".join(labels[start:])
        records = [t for t in lookup("_dmarc." + name, "TXT") if re.match(r"v=DMARC1\s*(;|$)", t, re.I)]
        if len(records) > 1:
            return "problem", "%d DMARC records on %s; only one is allowed" % (len(records), name)
        if records:
            policy = re.search(r";\s*p=\s*(none|quarantine|reject)", records[0], re.I)
            if not policy:
                return "problem", "no valid policy: " + records[0]
            where = "" if name == domain else " (from %s)" % name
            reports = "" if re.search(r";\s*rua=", records[0], re.I) else ", without reports"
            return "ok", "policy %s%s%s" % (policy.group(1).lower(), reports, where)
    return "problem", "no DMARC record"


CHECKS = (("MX", check_mx), ("SPF", check_spf), ("DKIM", check_dkim), ("DMARC", check_dmarc))


def check(domain, selector=None, lookup=dns):
    results = []
    for name, function in CHECKS:
        try:
            status, detail = function(domain, selector, lookup)
        except (OSError, ValueError) as e:
            status, detail = "unknown", "couldn't look it up: %s" % e
        results.append({"check": name, "status": status, "detail": detail})
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("domain")
    parser.add_argument("--selector", help="DKIM selector, as the mail provider shows it")
    args = parser.parse_args(argv)
    try:
        domain = normalise_domain(args.domain)
        if args.selector and not re.fullmatch(r"[A-Za-z0-9._-]{1,120}", args.selector):
            raise ValueError("not a DKIM selector: %r" % args.selector)
    except ValueError as e:
        print("ERROR: %s" % e)
        return 1
    results = check(domain, args.selector)
    for r in results:
        print("%-7s %-5s %s" % (r["status"], r["check"], r["detail"]))
    return 1 if any(r["status"] == "problem" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
