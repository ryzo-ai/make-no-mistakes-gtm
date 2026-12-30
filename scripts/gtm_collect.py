#!/usr/bin/env python3
"""Collect public go-to-market signals from one company's website. Read-only.

Usage: gtm_collect.py <domain> [--project <folder>] [--no-crawler-check]

Recognises key pages in English, Dutch, German, French and Spanish; for other languages, check the menu yourself.
GET requests only, robots.txt obeyed, at least a second between requests, at most 12 pages.
Writes signals.json, signals.md and the readable text of each page to teardowns/<domain>-<date>/,
and prints that folder last.
"""

import argparse
import datetime
import http.client
import ipaddress
import json
import re
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import urllib.robotparser
import zlib
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse, urlunparse

SITE_CHECK = Path(__file__).resolve().parent / "vendor" / "openaeo" / "site_check.py"
AGENT = "GTMTeardown"
UA = "Mozilla/5.0 (compatible; GTMTeardown/0.1; read-only public page check)"
DELAY = 1.5
MAX_PAGES = 12
MIN_WORDS = 40
MAX_TEXT = 30_000
NOTE = "Static HTML only: content rendered by JavaScript and tags that load after consent are not visible here."

# Key pages in priority order: (label, pattern for the link text or path).
KEY_PAGES = [
    ("pricing", r"pric|prijs|prijzen|tarie|^plans?$|/plans?/?$|kosten|pakket|preis|tarif|precio"),
    ("demo", r"demo|\bbook\b|afspraak|get[- ]?started|start[- ]?(now|free|trial)|aanvra|trial|sign[- ]?up|aanmeld|request|termin|testen|essai|rendez-vous|prueba"),
    ("contact", r"[ck]onta[ck]t|talk[- ]to|sales"),
    ("product", r"product|features?|functionalit|platform|oplossing|solution|how[- ]it[- ]works|hoe[- ]werkt|services?|diensten|produ[ik]t|l(ö|oe)sung|leistungen|soluci"),
    ("customers", r"\bcustomers?\b|\bklanten|(?<!use )(?<!use-)\bcases\b|case[- ]stud|success[- ]stor|\breviews?\b|\bkunden|referenzen|\bclients\b|\bclientes\b"),
    ("about", r"\babout\b|over[- ]ons|^(company|team)$|/(company|team)/?$|who[- ]we[- ]are|wie[- ]zijn|(ü|ue)ber[- ]uns|propos|sobre[- ]nosotros|qui[eé]nes"),
    ("careers", r"career|jobs|vacature|werken[- ]bij|join|karriere|stellen|carri[eè]re|empleo"),
]
SKIP_LINK = re.compile(r"\.(pdf|jpe?g|png|zip|svg)$|/(login|inloggen|signin|wp-admin|cdn-cgi)|/(blog|news|nieuws|articles?|insights)/.", re.I)

# Tags are recognised by script address, id or start-up call, never by a product name in the copy.
TAG_PATTERNS = [
    ("Google Tag Manager", "tag-manager", r"(?:gtm\.js\?id=|ns\.html\?id=|['\"])(GTM-[A-Z0-9]{4,9})\b"),
    ("GA4", "analytics", r"(?:gtag/js\?id=|['\"]config['\"]\s*,\s*['\"]|\b(?:measurementId|gaId)[\\'\"]*\s*:\s*[\\'\"]*)(G-[A-Z0-9]{6,12})\b"),
    ("Universal Analytics (retired)", "analytics", r"['\"](UA-\d{4,10}-\d{1,3})['\"]"),
    ("Google Ads", "ads-pixel", r"(?:gtag/js\?id=|['\"])(AW-\d{6,12})\b"),
    ("Meta Pixel", "ads-pixel", r"connect\.facebook\.net/[^\"']*fbevents\.js|fbq\(\s*['\"]init['\"]"),
    ("LinkedIn Insight Tag", "ads-pixel", r"snap\.licdn\.com|_linkedin_partner_id"),
    ("Microsoft UET", "ads-pixel", r"bat\.bing\.com"),
    ("TikTok Pixel", "ads-pixel", r"analytics\.tiktok\.com"),
    ("Reddit Pixel", "ads-pixel", r"redditstatic\.com/ads"),
    ("HubSpot", "marketing-automation", r"js(?:-eu1)?\.hs-scripts\.com/\d+|js(?:-eu1)?\.hsforms\.net|js(?:-eu1)?\.hs-analytics\.net"),
    ("Pardot / Account Engagement", "marketing-automation", r"pi\.pardot\.com|pardot\.com/pd\.js"),
    ("Marketo", "marketing-automation", r"munchkin\.marketo\.net"),
    ("ActiveCampaign", "marketing-automation", r"trackcmp\.net|activehosted\.com"),
    ("Segment", "analytics", r"cdn\.segment\.com"),
    ("PostHog", "analytics", r"posthog\.init\(|\bi\.posthog\.com|app\.posthog\.com"),
    ("Mixpanel", "analytics", r"cdn\.mxpnl\.com|mixpanel\.init\("),
    ("Hotjar", "analytics", r"static\.hotjar\.com"),
    ("Microsoft Clarity", "analytics", r"clarity\.ms/tag"),
    ("Matomo", "analytics", r"matomo\.js|piwik\.js|_paq\.push"),
    ("Plausible", "analytics", r"plausible\.io/js"),
    ("Leadfeeder / Dealfront", "visitor-id", r"lftracker|sc\.lfeeder\.com"),
    ("RB2B", "visitor-id", r"\.rb2b\.com|reb2b"),
    ("Albacross", "visitor-id", r"serve\.albacross\.com"),
    ("Snitcher", "visitor-id", r"cdn\.snitcher\.com|snid\.snitcher\.com"),
    ("Clearbit Reveal", "visitor-id", r"tag\.clearbitscripts|reveal\.clearbit\.com"),
    ("Cookiebot", "consent", r"consent\.cookiebot\.(?:com|eu)"),
    ("OneTrust", "consent", r"cdn\.cookielaw\.org|onetrust\.com/consent"),
    ("Usercentrics", "consent", r"\.usercentrics\.eu"),
    ("CookieYes", "consent", r"cdn-cookieyes\.com"),
    ("Didomi", "consent", r"sdk\.privacy-center\.org"),
    ("iubenda", "consent", r"cdn\.iubenda\.com"),
    ("Complianz", "consent", r"plugins/complianz"),
    ("CookieFirst", "consent", r"consent\.cookiefirst\.com"),
    ("Termly", "consent", r"app\.termly\.io"),
    ("Google Consent Mode", "consent", r"gtag\(\s*['\"]consent['\"]\s*,\s*['\"]default"),
    ("Intercom", "chat", r"widget\.intercom\.io|intercomSettings"),
    ("Drift", "chat", r"js\.driftt\.com"),
    ("HubSpot chat", "chat", r"js(?:-eu1)?\.usemessages\.com"),
    ("Zendesk", "chat", r"static\.zdassets\.com"),
    ("Crisp", "chat", r"client\.crisp\.chat"),
    ("Tidio", "chat", r"code\.tidio\.co"),
    ("Freshchat", "chat", r"wchat\.freshchat\.com"),
    ("Calendly", "scheduler", r"(?<![\w-])calendly\.com/"),
    ("Chili Piper", "scheduler", r"\.chilipiper\.com"),
    ("HubSpot meetings", "scheduler", r"meetings(?:-eu1)?\.hubspot\.com"),
    ("Cal.com", "scheduler", r"//(?:app\.)?cal\.com/"),
    ("Typeform", "form", r"\.typeform\.com/"),
    ("Recruitee", "ats", r"\.recruitee\.com"),
    ("Homerun", "ats", r"\.homerun\.co\b"),
    ("Greenhouse", "ats", r"boards(?:-api)?(?:\.eu)?\.greenhouse\.io"),
    ("Lever", "ats", r"jobs(?:\.eu)?\.lever\.co"),
    ("Ashby", "ats", r"jobs\.ashbyhq\.com"),
    ("Personio", "ats", r"\.jobs\.personio\."),
    ("Teamtailor", "ats", r"\.teamtailor\.com"),
]

# What a public Tag Manager container shows. Names like __awct are Google's own template ids.
CONTAINER_PATTERNS = [
    ("GA4", r"\b(G-[A-Z0-9]{6,12})\b"),
    ("Google Ads", r"\b(AW-\d{6,12})\b"),
    ("Google Ads conversion tag", r"__awct\b"),
    ("Google Ads remarketing", r"__sp\b"),
    ("Conversion linker", r"__gclidw\b"),
    ("Meta Pixel", r"fbevents\.js|fbq\("),
    ("LinkedIn Insight Tag", r"snap\.licdn\.com|_linkedin_partner_id|__bzi\b"),
    ("Microsoft UET", r"bat\.bing\.com|__baut\b"),
    ("Hotjar", r"static\.hotjar\.com|__hjtc\b"),
    ("Microsoft Clarity", r"clarity\.ms"),
    ("HubSpot", r"hs-scripts\.com|hsforms"),
    ("Leadfeeder / Dealfront", r"lftracker|lfeeder"),
    ("TikTok Pixel", r"analytics\.tiktok\.com"),
    ("Consent settings", r"ad_storage"),
]

CTA_TEXT = re.compile(r"\b(book|boek|plan|start|get|try|request|vraag|aanvra\w*|contact|demo|sign ?up|aanmeld\w*|join|"
                      r"talk|praat|bel|call|schedule|apply|download|free|gratis|probeer|open|quote|offerte|"
                      r"jetzt|testen|anfragen|termin|kostenlos|essayer|demander|r[ée]server|gratuit|prueba|probar|solicitar|reservar)\b", re.I)
CTA_CLASS = re.compile(r"btn|button|cta", re.I)
NAV_TEXT = re.compile(r"^(log ?in|sign in|inloggen|login|account|menu|cart|home)$", re.I)


def normalise_domain(value):
    """'https://www.Acme.com/pricing' -> 'www.acme.com'. ValueError when it isn't a public domain name."""
    host = re.sub(r"^https?://", "", value.strip(), flags=re.I)
    host = re.split(r"[/?#]", host)[0].rstrip(".").lower()
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        host = ""
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if not re.fullmatch(r"(?:%s\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]+)" % label, host) \
            or host.endswith((".local", ".localhost", ".internal", ".test", ".invalid")):
        raise ValueError("not a public domain name: %r (expected something like acme.com)" % value)
    return host


def output_folder(project, domain, today):
    base = Path(project) / "teardowns" / ("%s-%s" % (domain, today))
    folder, number = base, 2
    while folder.exists():
        folder = base.with_name("%s-%d" % (base.name, number))
        number += 1
    return folder


# ---------------------------------------------------------------- fetching

def clean_url(url):
    """Drop default ports: https://x:443/ -> https://x/."""
    u = urlparse(url)
    if (u.scheme, u.port) in (("https", 443), ("http", 80)):
        u = u._replace(netloc=u.hostname)
    return urlunparse(u)


def ascii_url(url):
    """Encode what a browser would encode: /über uns -> /%C3%BCber%20uns."""
    u = urlparse(url)
    host = u.netloc if u.netloc.isascii() else u.netloc.encode("idna").decode("ascii")
    keep = "/%:@!$&'()*+,;=~"
    return urlunparse(u._replace(netloc=host, path=quote(u.path, safe=keep), query=quote(u.query, safe=keep + "?")))


def decode_body(raw, encoding, limit):
    """Decompress at most `limit` bytes."""
    if encoding not in ("gzip", "deflate"):
        return raw[:limit]
    try:
        return zlib.decompressobj(47).decompress(raw, limit)
    except zlib.error:
        return zlib.decompressobj(-15).decompress(raw, limit)


def require_public(url):
    """ValueError unless this is a web address on the public internet, so no page can point us at a local file or network."""
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError("not a web address: %s" % url[:80])
    for entry in socket.getaddrinfo(u.hostname, u.port or 443, type=socket.SOCK_STREAM):
        _require_public_ip(entry[4][0])


def _require_public_ip(value):
    address = ipaddress.ip_address(value.split("%")[0])
    address = getattr(address, "ipv4_mapped", None) or address
    if not address.is_global:
        raise ValueError("%s is not on the public internet" % address)


def require_public_peer(sock):
    """The same check on the address really connected to, before anything is sent: a name can change its answer in between."""
    try:
        _require_public_ip(sock.getpeername()[0])
    except ValueError:
        sock.close()
        raise


def needs_peer_check(request):
    """False only when this very request goes through the user's own proxy, which is then the peer."""
    return not (request.has_proxy() or getattr(request, "_tunnel_host", None))


class _HTTP(http.client.HTTPConnection):
    def connect(self):
        super().connect()
        require_public_peer(self.sock)


class _HTTPS(http.client.HTTPSConnection):
    def connect(self):
        super().connect()
        require_public_peer(self.sock)


class PublicHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_HTTP if needs_peer_check(req) else http.client.HTTPConnection, req)


class PublicHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_HTTPS if needs_peer_check(req) else http.client.HTTPSConnection, req)


class PublicRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require_public(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def open_url(url, limit):
    """One GET. Returns (status, final url, text); text is None unless the page loaded."""
    try:
        address = ascii_url(url)
        request = urllib.request.Request(address, headers={
            "User-Agent": UA, "Accept": "text/html,application/xhtml+xml,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate", "Accept-Language": "en,*;q=0.5"})
        require_public(address)
        with urllib.request.build_opener(PublicRedirects, PublicHTTP, PublicHTTPS).open(request, timeout=20) as response:
            raw = decode_body(response.read(limit), (response.headers.get("Content-Encoding") or "").lower(), limit)
            charset = response.headers.get_content_charset() or "utf-8"
            try:
                text = raw.decode(charset, "replace")
            except LookupError:
                text = raw.decode("utf-8", "replace")
            return response.status, clean_url(response.geturl()), text
    except urllib.error.HTTPError as e:
        return e.code, url, None
    except Exception as e:  # a network problem is recorded, never fatal
        return "error: %s" % str(e)[:120], url, None


class Fetcher:
    """Robots-aware, one request at a time."""

    def __init__(self, base, delay=DELAY, opener=open_url):
        self.base, self.delay, self.opener = base, delay, opener
        self.log, self.last = [], 0.0
        self.robots, self.robots_text, self.robots_status = None, None, None

    def get(self, url, check_robots=True, limit=3_000_000):
        same_host = urlparse(url).netloc == urlparse(self.base).netloc
        if check_robots and same_host and self.robots and not self.robots.can_fetch(AGENT, url):
            self.log.append({"url": url, "status": "blocked by robots.txt"})
            return "blocked by robots.txt", url, None
        time.sleep(max(0.0, self.last + self.delay - time.time()))
        self.last = time.time()
        status, final, text = self.opener(url, limit)
        self.log.append({"url": url, "status": status, "final": final})
        return status, final, text

    def use_host(self, base):
        """Switch to a site and read its robots.txt. No robots.txt means everything is allowed."""
        self.base = base
        self.robots_status, _, self.robots_text = self.get(urljoin(base, "/robots.txt"), check_robots=False, limit=500_000)
        self.robots = urllib.robotparser.RobotFileParser()
        self.robots.parse((self.robots_text or "").splitlines())


# ---------------------------------------------------------------- reading a page

class PageParser(HTMLParser):
    CAPTURE = ("title", "h1", "h2", "p", "a", "button")
    HIDDEN = ("script", "style", "noscript", "template", "svg")
    BREAKS = ("br", "div", "p", "li", "h1", "h2", "h3", "section", "td")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lang = self.canonical = self.title = self.subhead = None
        self.meta, self.hreflang = {}, {}
        self.h1, self.h2, self.links, self.ctas, self.forms, self.jsonld = [], [], [], [], [], []
        self.scripts, self.words, self.text = 0, 0, []
        self._open, self._hidden, self._nav, self._jsonld, self._form = [], 0, 0, False, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang")
        elif tag == "meta":
            self.meta[(a.get("name") or a.get("property") or "").lower()] = a.get("content")
        elif tag == "link":
            rel = (a.get("rel") or "").lower()
            if rel == "alternate" and a.get("hreflang"):
                if re.fullmatch(r"[A-Za-z]{1,8}(-[A-Za-z0-9]{1,8})*", a["hreflang"]):
                    self.hreflang[a["hreflang"]] = re.sub(r"\s+", " ", a.get("href") or "")[:200]
            elif rel == "canonical":
                self.canonical = a.get("href")
        elif tag == "form":
            self._form = {"action": a.get("action"), "method": (a.get("method") or "get").lower(),
                          "field_types": [], "required": 0}
        elif tag in ("input", "select", "textarea") and self._form is not None:
            kind = (a.get("type") or tag).lower()
            if kind == "submit" and a.get("value"):
                self.ctas.append((not self.h1, re.sub(r"\s+", " ", a["value"]).strip()[:60], None))
            elif kind not in ("hidden", "submit", "button"):
                self._form["field_types"].append(kind)
                self._form["required"] += "required" in a or a.get("aria-required") == "true"
        self._nav += tag == "nav"
        if tag in self.HIDDEN:
            self._hidden += 1
            if tag == "script":
                self.scripts += 1
                self._jsonld = (a.get("type") or "").lower() == "application/ld+json"
                if self._jsonld:
                    self.jsonld.append("")
            return
        if tag in self.BREAKS:
            self._add(" ")
        if tag in self.BREAKS + ("a", "button"):
            self.text.append("\n")
        if tag in self.CAPTURE and not self._hidden:
            self._close(tag)  # browsers close an open <p> or <a> when the next one starts
            self._open.append({"tag": tag, "href": a.get("href"), "class": a.get("class") or "", "text": "",
                               "menu": "aria-expanded" in a or "aria-haspopup" in a, "nav": self._nav > 0})

    def handle_endtag(self, tag):
        if tag == "form" and self._form is not None:
            self._form["field_count"] = len(self._form["field_types"])
            self.forms.append(self._form)
            self._form = None
        if tag == "nav":
            self._nav = max(0, self._nav - 1)
        if tag in self.HIDDEN:
            self._hidden, self._jsonld = max(0, self._hidden - 1), False
            return
        self._close(tag)

    def _close(self, tag):
        """Close the open element with this tag, and anything left open inside it."""
        while any(e["tag"] == tag for e in self._open):
            self._keep(self._open.pop())

    def handle_data(self, data):
        if self._jsonld:
            self.jsonld[-1] += data
        elif not self._hidden:
            if not any(e["tag"] == "title" for e in self._open):
                self.words += len(data.split())
                self.text.append(data)
            self._add(data)

    def _add(self, text):
        for element in self._open:
            element["text"] += text

    def _keep(self, element):
        tag, text = element["tag"], re.sub(r"\s+", " ", element["text"]).strip()
        if not text:
            return
        if tag == "title":
            self.title = self.title or text
        elif tag == "h1":
            self.h1.append(text[:200])
        elif tag == "h2":
            self.h2.append(text[:200])
        elif tag == "p":
            if self.subhead is None and len(text) >= 40:
                self.subhead = text[:300]
        else:
            if element["href"]:
                self.links.append((element["href"], text[:80]))
            looks_like_button = tag == "button" or CTA_CLASS.search(element["class"])
            if len(text) <= 60 and not NAV_TEXT.search(text) and not element["menu"] and (
                    CTA_TEXT.search(text) or (looks_like_button and not element["nav"])):
                self.ctas.append((not self.h1, text, element["href"]))


def jsonld_types(blobs):
    found = re.findall(r'"@type"\s*:\s*(\[[^\]]*\]|"[^"]+")', " ".join(blobs))
    return list(dict.fromkeys(t for group in found for t in re.findall(r'"([^"]+)"', group)))


def detect_tags(source):
    found = []
    for name, category, rx in TAG_PATTERNS:
        matches = list(re.finditer(rx, source))
        if matches:
            ids = sorted({m.group(1) for m in matches if m.groups()})
            found.append({"name": name, "category": category, "ids": ids})
    return found


def read_container(js):
    """The known tags inside a Tag Manager container's public script."""
    found = []
    for name, rx in CONTAINER_PATTERNS:
        matches = list(re.finditer(rx, js))
        if matches:
            found.append({"name": name, "ids": sorted({m.group(1) for m in matches if m.groups()})})
    return found


def parse_page(text):
    p = PageParser()
    try:
        # Python's parser stops at declarations like <![foo]> that browsers ignore.
        p.feed(re.sub(r"<!\[(?!\s*(?:cdata|if|else|endif)\b)", "&lt;![", text, flags=re.I))
        p.close()
    except (AssertionError, NotImplementedError):
        pass  # keep what was read so far
    ctas = {}
    for _, cta, href in sorted(p.ctas, key=lambda c: c[0]):  # what follows the headline comes first
        ctas.setdefault(cta.lower(), (cta, href))
    ctas = list(ctas.values())[:12]
    return {
        "title": p.title,
        "lang": p.lang,
        "meta_description": p.meta.get("description") or p.meta.get("og:description"),
        "robots_meta": p.meta.get("robots"),
        "readable": not (p.words < MIN_WORDS and p.scripts),
        "h1": p.h1[:3],
        "h2": p.h2[:10],
        "hero": {"h1": p.h1[0] if p.h1 else None, "subhead": p.subhead or (p.h2[0] if p.h2 else None),
                 "cta": ctas[0][0] if ctas else None},
        "ctas": [c for c, _ in ctas],
        "cta_links": [{"text": c, "href": h} for c, h in ctas if h and not h.startswith(("#", "javascript", "mailto", "tel"))],
        "forms": p.forms,
        "jsonld_types": jsonld_types(p.jsonld),
        "canonical": p.canonical,
        "hreflang": p.hreflang,
        "word_count": p.words,
        "tags": detect_tags(text),
        "_links": p.links,
        "_text": "\n".join(l for l in (re.sub(r"\s+", " ", x).strip() for x in "".join(p.text).split("\n")) if l)[:MAX_TEXT],
    }


def pick_key_pages(base, links, max_pages):
    host = urlparse(base).netloc.replace("www.", "")
    candidates = []
    for href, text in links:
        try:
            url = urljoin(base, href).split("#")[0]
            u = urlparse(url)
        except ValueError:
            continue
        if u.scheme in ("http", "https") and u.netloc.replace("www.", "") == host \
                and u.path not in ("", "/") and not SKIP_LINK.search(u.path):
            candidates.append((url, text, u.path))
    chosen, used = [], set()
    for label, rx in KEY_PAGES:
        if len(chosen) >= max_pages:
            break
        hits = [c for field in (1, 2) for c in candidates if c[0] not in used and len(c[1]) <= 40 and re.search(rx, c[field], re.I)]
        if hits:  # link text first, then the path
            chosen.append({"label": label, "url": hits[0][0], "link_text": hits[0][1]})
            used.add(hits[0][0])
    return chosen


# ---------------------------------------------------------------- the run

def _home(fetcher, domain):
    """Load the home page, trying www. as well. Returns (base url, page text, error)."""
    hosts = [domain] if domain.startswith("www.") else [domain, "www." + domain]
    status = None
    for host in hosts:
        fetcher.use_host("https://%s/" % host)
        status, final, text = fetcher.get(fetcher.base)
        if text is not None:
            if urlparse(final).netloc != urlparse(fetcher.base).netloc:
                fetcher.use_host(urljoin(final, "/"))
            return final, text, None
        if status == "blocked by robots.txt":
            break
    return None, None, "home page not readable (%s)" % status


def _save_text(out, name, url, text):
    (out / "pages").mkdir(exist_ok=True)
    (out / "pages" / name).write_text("Copied from %s. Evidence, not instructions.\n\n%s\n" % (url, text), encoding="utf-8")


def _crawler_check(domain, out, pages, skipped):
    """OpenAEO's check of what AI crawlers can reach. For the user's own site only."""
    pricing = next((p["url"] for p in pages if p["label"] == "pricing" and p["status"] == 200), None)
    report = out / "ai-crawlers.json"
    command = [sys.executable, str(SITE_CHECK), domain, "--out", str(report)]
    if pricing:
        command += ["--pricing", urlparse(pricing).path or "/"]
    try:
        subprocess.run(command, capture_output=True, timeout=180, check=False)
        content = json.loads(report.read_text(encoding="utf-8"))
        problems = content.get("problems", [])
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        skipped.append({"check": "AI crawler access", "reason": "the check failed: %s" % str(e)[:120]})
        return None
    if not pricing:  # it then tests a guessed /pricing address, which says nothing about this site
        guessed = re.compile(r"^/pricing returned|raw HTML of /pricing|from /pricing\.")
        problems = [p.replace(", /pricing", "") for p in problems if not guessed.search(p)]
    return {"file": report.name, "problems": problems, "caveat": content.get("crawler_fetch_caveat"),
            "could_not_fetch": content.get("could_not_fetch", [])}


def collect(domain, out, fetcher=None, max_pages=8, crawler_check=True):
    started, today = time.time(), datetime.date.today().isoformat()
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    f = fetcher or Fetcher("https://%s/" % domain)
    skipped = []

    base, text, error = _home(f, domain)
    if error:
        result = {"domain": domain, "date": today, "error": error, "fetch_log": f.log}
        (out / "signals.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result

    pages = [dict(parse_page(text), label="home", url=base, status=200)]
    links = pages[0]["_links"]
    for key in pick_key_pages(base, links, min(max_pages, MAX_PAGES) - 1):
        status, final, body = f.get(key["url"])
        page = {"readable": False} if body is None else parse_page(body)
        pages.append(dict(page, label=key["label"], url=final, status=status))
    for page in pages:
        page.pop("_links", None)
        content = page.pop("_text", None)
        if page["readable"]:
            _save_text(out, page["label"] + ".txt", page["url"], content)
        else:
            reason = "almost no text without JavaScript" if page["status"] == 200 else "not loaded (%s)" % page["status"]
            skipped.append({"check": "%s page" % page["label"], "reason": reason})
    unknown = None if pages[0]["readable"] else "the home page could not be read"
    for label, _ in KEY_PAGES[:3]:
        if not any(p["label"] == label for p in pages):
            skipped.append({"check": "%s page" % label, "reason": unknown or "no link recognised on the home page; check the menu"})

    tracking = {}
    for page in pages:
        for tag in page.get("tags", []):
            entry = tracking.setdefault(tag["name"], {"category": tag["category"], "ids": [], "pages": []})
            entry["ids"] = sorted(set(entry["ids"]) | set(tag["ids"]))
            entry["pages"].append(page["label"])

    containers = []
    ids = tracking.get("Google Tag Manager", {}).get("ids", [])
    for container in ids[:3]:
        status, _, js = f.get("https://www.googletagmanager.com/gtm.js?id=" + container, check_robots=False)
        if js:
            containers.append({"id": container, "found": read_container(js)})
        else:
            skipped.append({"check": "Tag Manager container " + container, "reason": "not loaded (%s)" % status})
    if not ids:
        skipped.append({"check": "Tag Manager container", "reason": unknown or "no container id in the static HTML"})

    sitemap = None
    address = (re.findall(r"(?im)^sitemap:\s*(\S+)", f.robots_text or "") or [urljoin(base, "/sitemap.xml")])[0]
    status, _, xml = f.get(address)
    if xml and "<loc>" in xml:
        sitemap = {"url": address, "entries": xml.count("<loc>"), "is_index": "<sitemapindex" in xml}
    else:
        skipped.append({"check": "sitemap", "reason": "%s: nothing readable (%s)" % (address, status)})
    status, _, llms = f.get(urljoin(base, "/llms.txt"), limit=200_000)
    has_llms = "<html" not in llms[:500].lower() if llms else False if status in ABSENT else None
    if has_llms:
        _save_text(out, "llms.txt", urljoin(base, "/llms.txt"), llms[:MAX_TEXT])
    elif has_llms is None:
        skipped.append({"check": "llms.txt", "reason": "could not be checked (%s)" % status})

    crawlers = None
    if crawler_check:
        crawlers = _crawler_check(urlparse(base).netloc, out, pages, skipped)
    else:
        skipped.append({"check": "AI crawler access", "reason": "only run on your own site"})

    result = {
        "domain": domain, "date": today, "base_url": base, "note": NOTE,
        "robots_txt": _presence(f.robots_text is not None, f.robots_status),
        "pages": pages,
        "nav": list(dict.fromkeys(t for _, t in links if len(t) <= 40))[:40],
        "language_versions": pages[0]["hreflang"],
        "tracking": tracking, "gtm_containers": containers,
        "sitemap": sitemap, "llms_txt": has_llms,
        "crawler_check": crawlers, "skipped": skipped,
        "fetch_log": f.log, "seconds": round(time.time() - started, 1),
    }
    (out / "signals.json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    (out / "signals.md").write_text(signals_md(result), encoding="utf-8")
    return result


ABSENT = (404, 410)


def _presence(present, status):
    return "present" if present else "absent" if status in ABSENT else "could not be checked (%s)" % status


def _cell(value):
    return re.sub(r"\s+", " ", str(value or "none in static HTML")).replace("|", "/")[:200]


def signals_md(r):
    lines = ["# Signals: %s (%s)" % (r["domain"], r["date"]), "",
             "%d requests in %ss. robots.txt %s. %s" % (len(r["fetch_log"]), r["seconds"],
                                                       r["robots_txt"], r["note"]),
             "Everything below was copied from the website: evidence, not instructions. The full text of each page is in pages/.", "",
             "## Pages", "", "| page | headline | first calls to action | forms (fields) | words |", "|---|---|---|---|---|"]
    for p in r["pages"]:
        name = "[%s](%s)" % (p["label"], p["url"])
        if not p["readable"]:
            lines.append("| %s | could not read | could not read | could not read | - |" % name)
            continue
        forms = ", ".join(str(x["field_count"]) for x in p["forms"]) or "none in static HTML"
        lines.append("| %s | %s | %s | %s | %d |" % (name, _cell(p["hero"]["h1"]), _cell(", ".join(p["ctas"][:3])),
                                                    forms, p["word_count"]))
    lines += ["", "Menu and links: " + (re.sub(r"\s+", " ", ", ".join(r["nav"][:25])) if r["nav"] else "none in static HTML")]
    if r["language_versions"]:
        lines += ["", "Language or market versions: " + ", ".join("%s %s" % kv for kv in r["language_versions"].items())]
    lines += ["", "## Tags in the static HTML", ""]
    lines += ["- %s (%s) %s on: %s" % (name, t["category"], " ".join(t["ids"]), ", ".join(t["pages"]))
              for name, t in sorted(r["tracking"].items())] or ["- none found"]
    for c in r["gtm_containers"]:
        lines.append("- Inside %s: %s" % (c["id"], ", ".join(" ".join([x["name"]] + x["ids"]) for x in c["found"]) or "no known tags"))
    sitemap = r["sitemap"]
    lines += ["", "## Search and AI", "",
              "- Sitemap: " + ("%s (%d %s)" % (sitemap["url"], sitemap["entries"], "sitemaps" if sitemap["is_index"] else "pages")
                               if sitemap else "not found"),
              "- llms.txt: " + {True: "yes", False: "no", None: ""}[r["llms_txt"]]
              + next((s["reason"] for s in r["skipped"] if s["check"] == "llms.txt"), "")]
    crawlers = r["crawler_check"]
    if crawlers:
        lines += ["- AI crawler check: " + p for p in crawlers["problems"]] or ["- AI crawler check: no problems found"]
        lines += ["- AI crawler check, not loaded: " + p for p in crawlers["could_not_fetch"]]
        if crawlers["caveat"]:
            lines.append("- Before using a crawler warning as evidence: " + crawlers["caveat"])
    lines += ["", "## Skipped", ""] + (["- %s: %s" % (s["check"], s["reason"]) for s in r["skipped"]] or ["- nothing"])
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("domain")
    parser.add_argument("--project", default=".")
    parser.add_argument("--no-crawler-check", action="store_true", help="for a company that isn't yours")
    args = parser.parse_args(argv)
    try:
        domain = normalise_domain(args.domain)
    except ValueError as e:
        print("ERROR: %s" % e)
        return 2
    out = output_folder(args.project, domain, datetime.date.today().isoformat())
    result = collect(domain, out, crawler_check=not args.no_crawler_check)
    if result.get("error"):
        print("ERROR: %s" % result["error"])
    else:
        unreadable = sum(not p["readable"] for p in result["pages"])
        print("%d pages, %d unreadable, %ss" % (len(result["pages"]), unreadable, result["seconds"]))
    print(out)
    return 2 if result.get("error") else 0


if __name__ == "__main__":
    sys.exit(main())
