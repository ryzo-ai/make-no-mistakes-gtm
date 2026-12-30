"""Tests for scripts/gtm_report.py."""

import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import gtm_report as gr  # noqa: E402

PAYLOADS = [
    "</SCRIPT><img src=x onerror=alert(1)>",
    "</script><script>alert(1)</script>",
    "<!--<script>",
    "</textarea><img src=x onerror=alert(2)>",
    '"><svg onload=alert(3)>',
]


class ReportTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name) / "acme.com-2026-12-22"
        (self.folder / "fix").mkdir(parents=True)

    def render(self, md, **kwargs):
        (self.folder / "teardown.md").write_text(md, encoding="utf-8")
        return gr.render(self.folder, **kwargs).read_text(encoding="utf-8")

    def test_scraped_payloads_render_inert(self):
        md = "# Teardown: x\n\n" + "\n\n".join(
            ["Their headline: %s" % p for p in PAYLOADS]
            + ["| a | b |\n|---|---|\n| %s | `%s` |" % (PAYLOADS[0], PAYLOADS[2])]
            + ["- %s" % p for p in PAYLOADS]) + "\n"
        out = self.render(md)
        self.assertEqual(len(re.findall(r"<script", out, re.I)), 1)
        self.assertNotRegex(out, r"<img[^>]*onerror")
        self.assertNotRegex(out, r"<svg[^>]*onload")
        self.assertNotIn("<!--<script>", out)
        self.assertEqual(out.count("</textarea>"), 1)
        self.assertIn("&lt;/SCRIPT&gt;&lt;img src=x onerror=alert(1)&gt;", out)

    def test_unsafe_link_schemes_dropped(self):
        out = self.render("# T\n\n[click](javascript:alert(1)) [d](data:text/html,x) [ok](https://example.com) [rel](fix/hero.html)\n")
        self.assertNotIn('href="javascript', out)
        self.assertNotIn('href="data:', out)
        self.assertIn('href="https://example.com"', out)
        self.assertIn('href="fix/hero.html"', out)

    def test_link_quote_breakout(self):
        out = self.render('# T\n\n[x](https://a.com/"onmouseover="alert(1))\n')
        self.assertNotRegex(out, r'href="[^"]*"onmouseover')

    def test_markdown_shapes(self):
        out = self.render("# T\n\n## Part\n\n- one **bold**\n- two `**raw**`\n\n1. first\n\n> quote\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n```\n<x>\n```\n")
        for piece in ("<h2>Part</h2>", "<li>one <strong>bold</strong></li>", "<code>**raw**</code>", "<ol><li>first</li></ol>",
                      "<blockquote>quote</blockquote>", "<td>2</td>", "<pre><code>&lt;x&gt;</code></pre>"):
            self.assertIn(piece, out)

    def test_sources_and_steps_read_well(self):
        out = self.render("# T\n\n1. one\n\n2. two\n\n**Use `fix/hero.md` now**\n\n- https://acme.com/a_b.\n\n[x](https://acme.com/c)\n")
        self.assertIn('<ol start="2"><li>two</li></ol>', out)
        self.assertIn("<strong>Use <code>fix/hero.md</code> now</strong>", out)
        self.assertIn('<a href="https://acme.com/a_b" rel="noopener noreferrer">https://acme.com/a_b</a>.', out)
        self.assertEqual(out.count('href="https://acme.com/c"'), 1)

    def test_no_external_requests(self):
        out = self.render("# T\n\n![logo](https://tracker.example/x.png)\n")
        self.assertNotIn("fonts.googleapis.com", out)
        self.assertNotRegex(out, r"\ssrc\s*=|<link|@import|url\(")

    def test_credit(self):
        with mock.patch.object(gr, "project", return_value={"label": "Demo Kit", "url": "https://example.com/kit"}):
            self.assertIn('<a href="https://example.com/kit" rel="noopener noreferrer">Demo Kit</a>', self.render("# T\n"))
            self.assertNotIn("Demo Kit", self.render("# T\n", credit=False))
        with mock.patch.object(gr, "project", return_value={"label": "Demo Kit", "url": ""}):
            out = self.render("# T\n")
        self.assertIn("Made with Demo Kit", out)
        self.assertNotIn(">Demo Kit</a>", out)

    def test_personal_data_and_unsafe_fix(self):
        (self.folder / "teardown.md").write_text("Mail info@acme.com or jane.doe@acme.com, call +44 7700 900123. Ask Mrs. Example.\n")
        (self.folder / "fix" / "lp.html").write_text(
            '<a href="javascript:alert(1)">x</a><img src=x onerror=alert(1)><script>1</script><a href="https://ok.example">ok</a>')
        result = gr.check(self.folder)
        kinds = {e["kind"] for e in result["errors"]}
        self.assertEqual(kinds, {"personal email address", "script tag", "inline event handler", "unsafe link"})
        self.assertEqual([e["match"] for e in result["errors"] if e["kind"] == "personal email address"], ["jane.doe@acme.com"])
        self.assertEqual({w["kind"] for w in result["warnings"]}, {"phone number", "person's name"})

    def test_clean_folder_passes(self):
        (self.folder / "teardown.md").write_text("Checked 2026-12-22: 1,572 words. Mail info@acme.com\n")
        (self.folder / "fix" / "lp.html").write_text('<!doctype html><a href="https://acme.com/demo">Demo</a><a href="#faq">FAQ</a>')
        self.assertEqual(gr.check(self.folder), {"errors": [], "warnings": []})

    def kinds(self, name, content):
        (self.folder / "teardown.md").write_text("ok\n")
        path = self.folder / "fix" / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        kinds = [e["kind"] for e in gr.check(self.folder)["errors"]]
        path.unlink()
        return kinds

    def test_disguised_unsafe_html(self):
        cases = {
            "<img/onerror=alert(1) src=x>": "inline event handler",
            '<a title="a>b" onclick="x()">x</a>': "inline event handler",
            '<a href="&#106;avascript:alert(1)">x</a>': "unsafe link",
            '<a href="java\tscript:alert(1)">x</a>': "unsafe link",
            '<button formaction="javascript:x">x</button>': "unsafe link",
            '<svg><a xlink:href="javascript:x">x</a></svg>': "unsafe link",
            '<iframe srcdoc="x"></iframe>': "embedded page",
            '<meta http-equiv="refresh" content="0;url=https://x.example">': "page redirect",
            '<form action="https://x.example"><input></form>': "form that sends data",
            '<form action="/\\\\x.example"><input></form>': "form that sends data",
            '<form action="https:x.example"><input></form>': "form that sends data",
            "<svg><style><a onclick=x()></style></svg>": "inline event handler",
            "<!--><img src=x onerror=x()>-->": "inline event handler",
            "<!--><script>1</script>-->": "script tag",
            "<style><!--</style><iframe src=x></iframe>-->": "embedded page",
            '<style><!--</style><a href="&#106;avascript:x">x</a>-->': "unsafe link",
            '<img src="https://cdn.example/x.png">': "outside file",
            '<link rel="stylesheet" href="//cdn.example/x.css">': "outside file",
            '<img src="a.png" srcset="b.png 1x, https://cdn.example/x.png 2x">': "outside file",
            '<table background="//cdn.example/x.png"></table>': "outside file",
            '<svg><use href="https://cdn.example/x.svg#a"/></svg>': "outside file",
            '<div style="background:u&#114;l(https://cdn.example/x.png)">x</div>': "outside file",
            "<style>@import 'https://cdn.example/x.css';</style>": "outside file",
            "<div style='background:url(https://cdn.example/x.png)'>x</div>": "outside file",
        }
        for content, kind in cases.items():
            with self.subTest(content=content):
                self.assertIn(kind, self.kinds("a.html", content))

    def test_ordinary_links_are_fine(self):
        self.assertEqual(self.kinds("a.html", '<a href="mailto:info@acme.com">m</a><a href="tel:123">t</a><a href="b.html?x=1">b</a>'
                                    '<a href="#">c</a><form action="#"><input></form>'), [])

    def test_placeholders_and_image_names_are_not_personal(self):
        self.assertEqual(self.kinds("a.md", "logo@2x.png, you@company.com, name@example.com"), [])

    def test_unreadable_text_is_not_skipped(self):
        self.assertIn("script tag", self.kinds("a.html", b"\xff<script>1</script>"))
        self.assertIn("not valid text", self.kinds("a.html", b"\xff"))
        self.assertIn("personal email address", self.kinds("a.txt", b"\xff jane.doe@acme.com"))

    def test_check_needs_a_teardown(self):
        self.assertEqual(gr.check(self.folder)["errors"][0]["kind"], "missing file")


if __name__ == "__main__":
    unittest.main()
