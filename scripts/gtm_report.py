#!/usr/bin/env python3
"""Turn teardown.md into a shareable page, and check it for personal data and unsafe HTML.

Usage: gtm_report.py check <teardown folder>
       gtm_report.py render <teardown folder> [--no-credit]

It finds phone numbers in international format only (+ or 00), and names only with a title such as Mr or Dr.
"""

import argparse
import html
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

PROJECT = Path(__file__).resolve().parent / "project.json"

CSS = """
:root{--bg:#F2EDE8;--card:#FAF7F4;--accent:#B84A0E;--ink:#3B3536;--line:#D4C8BC;--muted:#6B625D}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:820px;margin:0 auto;padding:40px 16px 80px;overflow-wrap:break-word}
.eyebrow{font:500 12px/1 ui-monospace,Menlo,monospace;letter-spacing:.15em;text-transform:uppercase;color:var(--accent);margin-bottom:12px}
h1,h2,h3,h4{line-height:1.25}h1{font-size:clamp(28px,5vw,40px);margin:.2em 0 .6em}
h2{font-size:24px;margin:2em 0 .6em;padding-top:1em;border-top:1px solid var(--line)}h3{font-size:18px;margin:1.5em 0 .4em}
a{color:var(--accent)}code{font:14px ui-monospace,Menlo,monospace;background:var(--card);border:1px solid var(--line);border-radius:4px;padding:0 4px}
pre{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto}pre code{border:0;padding:0}
blockquote{margin:1em 0;padding:12px 16px;background:var(--card);border-left:3px solid var(--accent)}
.tbl{overflow-x:auto;margin:1em 0;border:1px solid var(--line);border-radius:12px;background:var(--card)}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
tr:last-child td{border-bottom:0}hr{border:0;border-top:1px solid var(--line);margin:2em 0}
.bar{display:flex;gap:8px;justify-content:flex-end;margin-bottom:8px}
button{font:500 14px system-ui,sans-serif;background:var(--accent);color:#fff;border:1px solid var(--accent);border-radius:99px;padding:8px 16px;cursor:pointer}
button.alt{background:transparent;color:var(--ink);border-color:var(--line)}
.foot{margin-top:3em;font-size:13px;color:var(--muted)}
@media print{.bar{display:none}body{background:#fff}}
"""

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%(title)s</title>
<style>%(css)s</style></head>
<body><main>
<div class="bar"><button class="alt" id="copy">Copy markdown</button><button id="save">Export .md</button></div>
<div class="eyebrow">Growth teardown</div>
%(body)s
<p class="foot">%(foot)s</p>
</main>
<textarea id="md" hidden readonly>%(raw)s</textarea>
<script>
var md=document.getElementById('md').value,copy=document.getElementById('copy');
copy.onclick=function(){navigator.clipboard.writeText(md).then(function(){copy.textContent='Copied'},function(){copy.textContent='Copy failed'})};
document.getElementById('save').onclick=function(){var a=document.createElement('a');a.href=URL.createObjectURL(new Blob([md],{type:'text/markdown'}));a.download='%(stem)s.md';a.click()};
</script></body></html>
"""


def project():
    return json.loads(PROJECT.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- markdown to HTML

SAFE_HREF = re.compile(r"^(https?://|mailto:|#|[A-Za-z0-9_./-]+$)", re.I)


def _inline(text):
    kept = []

    def keep(markup):
        """Set finished HTML aside, so later rules can't touch it."""
        kept.append(markup)
        return "\0%d\0" % (len(kept) - 1)

    def anchor(address, label):
        address = html.unescape(address)
        if not SAFE_HREF.match(address):
            return label
        return keep('<a href="%s" rel="noopener noreferrer">' % html.escape(address, quote=True)) + label + keep("</a>")

    def bare(m):
        address = m.group(0).rstrip(".,;:!?)'")
        return keep('<a href="%s" rel="noopener noreferrer">%s</a>' % (address, address)) + m.group(0)[len(address):]

    text = html.escape(text.replace("\0", ""), quote=False)
    text = re.sub(r"`([^`]+)`", lambda m: keep("<code>%s</code>" % m.group(1)), text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: anchor(m.group(2), m.group(1)), text)
    text = re.sub(r"https?://[^\s<>\"\0]+", bare, text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", text)
    return re.sub(r"\0(\d+)\0", lambda m: kept[int(m.group(1))], text)


def _table(rows):
    cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in rows]
    cells = [r for r in cells if not all(re.match(r"^:?-+:?$", c) for c in r)]
    if not cells:
        return ""
    head, body = cells[0], cells[1:]
    line = lambda row, tag: "<tr>%s</tr>" % "".join("<%s>%s</%s>" % (tag, _inline(c), tag) for c in row)
    return '<div class="tbl"><table><thead>%s</thead><tbody>%s</tbody></table></div>' % (
        line(head, "th"), "".join(line(r, "td") for r in body))


LIST_RX = re.compile(r"^\s*([-*]|\d+\.)\s+(.*)")


def md_to_html(md):
    out, para, lines, i = [], [], md.splitlines(), 0

    def flush():
        if para:
            out.append("<p>%s</p>" % _inline(" ".join(para)))
            para.clear()

    def take(test):
        nonlocal i
        taken = []
        while i < len(lines) and test(lines[i]):
            taken.append(lines[i])
            i += 1
        return taken

    while i < len(lines):
        line = lines[i]
        heading, item = re.match(r"^(#{1,4})\s+(.*)", line), LIST_RX.match(line)
        if line.startswith("```"):
            flush()
            i += 1
            code = take(lambda l: not l.startswith("```"))
            i += 1
            out.append("<pre><code>%s</code></pre>" % html.escape("\n".join(code)))
        elif heading:
            flush()
            n = len(heading.group(1))
            out.append("<h%d>%s</h%d>" % (n, _inline(heading.group(2)), n))
            i += 1
        elif re.match(r"^\s*(---|\*\*\*)\s*$", line):
            flush()
            out.append("<hr>")
            i += 1
        elif line.strip().startswith("|"):
            flush()
            out.append(_table(take(lambda l: l.strip().startswith("|"))))
        elif line.startswith(">"):
            flush()
            out.append("<blockquote>%s</blockquote>" % _inline(" ".join(l.lstrip("> ") for l in take(lambda l: l.startswith(">")))))
        elif item:
            flush()
            items = []
            for l in take(lambda l: LIST_RX.match(l) or (l.startswith("  ") and l.strip())):
                m = LIST_RX.match(l)
                if m:
                    items.append(m.group(2))
                else:
                    items[-1] += " " + l.strip()
            number = item.group(1)[:-1]
            tag = "ol" if number.isdigit() else "ul"
            start = ' start="%s"' % number if number.isdigit() and number != "1" else ""
            out.append("<%s%s>%s</%s>" % (tag, start, "".join("<li>%s</li>" % _inline(x) for x in items), tag))
        else:
            if line.strip():
                para.append(line.strip())
            else:
                flush()
            i += 1
    flush()
    return "\n".join(out)


def render(folder, credit=True):
    folder = Path(folder)
    md = (folder / "teardown.md").read_text(encoding="utf-8")
    foot = "Nothing was sent, posted or submitted to make this."
    if credit:
        label, url = html.escape(project()["label"]), project()["url"]
        if url.startswith("https://"):
            label = '<a href="%s" rel="noopener noreferrer">%s</a>' % (html.escape(url, quote=True), label)
        foot += " Made with %s." % label
    title = next((l[2:].strip() for l in md.splitlines() if l.startswith("# ")), "Teardown")
    page = folder / "teardown.html"
    page.write_text(PAGE % {"title": html.escape(title), "css": CSS, "body": md_to_html(md), "foot": foot,
                            "raw": html.escape(md), "stem": re.sub(r"[^A-Za-z0-9._-]", "", folder.resolve().name)},
                    encoding="utf-8")
    return page


# ---------------------------------------------------------------- checks before sharing

SHARED_MAILBOX = re.compile(r"^(info|contact|hallo|hello|hi|team|office|admin|support|help|service|sales|marketing|press|media|"
                            r"jobs|careers|billing|finance|accounts|legal|privacy|security|partners|noreply|no-reply)$", re.I)
EMAIL_RX = re.compile(r"\b([A-Za-z0-9._%+-]+)@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
NOT_A_PERSON = re.compile(r"^(you|name|your[._-]?name|email|user)@|@example\.|\.(png|jpe?g|gif|svg|webp|avif)$", re.I)
PHONE_RX = re.compile(r"(?<![\w+])(?:\+|00)\d{1,3}(?:[\s().-]{0,2}\d){7,12}(?!\d)")
NAME_RX = re.compile(r"\b(?:Dr|Mr|Mrs|Ms|Prof)\.?\s+[A-Z][a-zà-ÿ]+")
TEXT_FILES = (".html", ".htm", ".md", ".txt", ".csv", ".json", ".svg", ".css")
URL_ATTRIBUTES = ("href", "src", "action", "formaction", "xlink:href", "data", "poster")


CSS_OUTSIDE = re.compile(r"(?:@import\s*|url\(\s*|image-set\(\s*)[\"']?\s*(?:https?:)?//", re.I)

# A second, cruder look at the raw text, for markup a browser reads differently from the parser below.
RAW_UNSAFE = [
    ("script tag", re.compile(r"<\s*script", re.I)),
    ("inline event handler", re.compile(r"<[^>]*[\s/\"']on[a-z]+\s*=", re.I)),
    ("unsafe link", re.compile(r"=\s*[\"']?\s*(?:javascript|vbscript):", re.I)),
    ("outside file", CSS_OUTSIDE),
]


class UnsafeHTML(HTMLParser):
    """Collects (kind, tag) for anything in a page that can run code, redirect or send data."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.found = []

    def set_cdata_mode(self, *args, **kwargs):
        """Also read inside <style> and <script>: browsers don't treat these as plain text everywhere."""

    def handle_starttag(self, tag, attrs):
        note = lambda kind: self.found.append((kind, self.get_starttag_text()[:80]))
        if tag == "script":
            note("script tag")
        if tag in ("iframe", "object", "embed", "frame"):
            note("embedded page")
        if tag == "base" or (tag == "meta" and any(k == "http-equiv" and (v or "").lower() == "refresh" for k, v in attrs)):
            note("page redirect")
        for name, value in attrs:
            value = re.sub(r"[\x00-\x20]", "", value or "").lower().replace("\\", "/")  # browsers ignore these inside an address
            if name.startswith("on"):
                note("inline event handler")
            elif name in ("srcset", "imagesrcset", "background") and re.search(r"(^|,)(https?:|//)", value) \
                    or name == "style" and CSS_OUTSIDE.search(value):
                note("outside file")
            elif name in URL_ATTRIBUTES:
                scheme = re.match(r"^([a-z][a-z0-9+.-]*):", value)
                if scheme and scheme.group(1) not in ("http", "https", "mailto", "tel"):
                    note("unsafe link")
                if tag not in ("a", "area", "form", "button", "input") and re.match(r"^(https?:|//)", value):
                    note("outside file")
                if name in ("action", "formaction") and re.match(r"^(https?:|//)", value):
                    note("form that sends data")


def check(folder):
    """Errors must be fixed before sharing; warnings need a look."""
    folder = Path(folder)
    found = {"errors": [], "warnings": []}

    def note(level, path, kind, match):
        entry = {"file": path.relative_to(folder).as_posix(), "kind": kind, "match": match}
        if entry not in found[level]:
            found[level].append(entry)

    report = folder / "teardown.md"
    if not report.exists():
        note("errors", report, "missing file", "teardown.md")
        return found
    for path in [report] + sorted(p for p in (folder / "fix").rglob("*") if p.is_file()):
        raw = path.read_bytes()
        text = raw.decode("utf-8", "replace")
        if "\ufffd" in text:
            if path.suffix.lower() not in TEXT_FILES:
                note("warnings", path, "not checked, not a text file", path.name)
                continue
            note("errors", path, "not valid text", path.name)
        for m in EMAIL_RX.finditer(text):
            if not SHARED_MAILBOX.match(m.group(1)) and not NOT_A_PERSON.search(m.group(0)):
                note("errors", path, "personal email address", m.group(0))
        for m in PHONE_RX.finditer(text):
            note("warnings", path, "phone number", m.group(0))
        for m in NAME_RX.finditer(text):
            note("warnings", path, "person's name", m.group(0))
        if path.suffix.lower() in (".html", ".htm", ".svg"):
            unsafe = []
            for version in (text, re.sub(r"<!--|--!?>", " ", text)):  # browsers end comments differently
                page = UnsafeHTML()
                try:
                    page.feed(version)
                    page.close()
                except (AssertionError, NotImplementedError):
                    note("errors", path, "could not be checked, unusual markup", path.name)
                unsafe += page.found
            unsafe += [(kind, m.group(0)[:80]) for kind, rx in RAW_UNSAFE for m in rx.finditer(text)
                       if kind not in {k for k, _ in unsafe}]
            for kind, match in unsafe:
                note("errors", path, kind, match)
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "render"))
    parser.add_argument("folder")
    parser.add_argument("--no-credit", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "check":
        result = check(args.folder)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 1 if result["errors"] else 0
    try:
        print(render(args.folder, credit=not args.no_credit))
    except OSError as e:
        print("ERROR: %s" % e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
