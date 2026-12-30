"""Tests for scripts/gtm_collect.py. No network: a fake opener serves the fixtures."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import gtm_collect as gc  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
HOME, PRICING, EMPTY = ((FIXTURES / n).read_text() for n in ("home.html", "pricing.html", "empty_app.html"))
BASE = "https://acme.com"
SITE = {
    BASE + "/": HOME,
    BASE + "/pricing": PRICING,
    BASE + "/demo": EMPTY,
    BASE + "/robots.txt": "User-agent: *\nDisallow: /private/\n",
    "https://www.googletagmanager.com/gtm.js?id=GTM-ABC1234": 'x={"function":"__awct"};y="AW-123456789"',
}


class CollectTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.out = Path(self._tmp.name) / "run"
        self.requested = []

    def run_site(self, site, **kwargs):
        def opener(url, limit):
            self.requested.append(url)
            page = site.get(url, 404)
            if isinstance(page, tuple):
                return page
            return (page, url, None) if isinstance(page, int) else (200, url, page)
        kwargs.setdefault("crawler_check", False)
        fetcher = gc.Fetcher(BASE + "/", delay=0, opener=opener)
        return gc.collect("acme.com", self.out, fetcher=fetcher, **kwargs)

    def page(self, result, label):
        return next(p for p in result["pages"] if p["label"] == label)

    def test_normalise_domain(self):
        self.assertEqual(gc.normalise_domain("https://www.Acme.com/pricing?x=1"), "www.acme.com")
        self.assertEqual(gc.normalise_domain(" acme.co.uk. "), "acme.co.uk")
        self.assertEqual(gc.normalise_domain("münchen.de"), "xn--mnchen-3ya.de")
        for bad in ("acme", "acme.com; rm -rf ~", "localhost", "127.0.0.1", "", "http://", "user@acme.com",
                    "acme.com:8080", "printer.local", "--help"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                gc.normalise_domain(bad)

    def test_full_run(self):
        result = self.run_site(SITE)
        home = self.page(result, "home")
        self.assertTrue(home["readable"])
        self.assertEqual(home["hero"]["h1"], "Close your books in one day")
        self.assertEqual(home["hero"]["cta"], "Book a demo")
        self.assertTrue(home["hero"]["subhead"].startswith("Acme Ledger matches"))
        self.assertEqual(self.page(result, "pricing")["url"], BASE + "/pricing")
        self.assertEqual(result["gtm_containers"][0]["id"], "GTM-ABC1234")
        self.assertIn("Google Ads conversion tag", [t["name"] for t in result["gtm_containers"][0]["found"]])
        self.assertEqual(json.loads((self.out / "signals.json").read_text())["domain"], "acme.com")
        self.assertIn("Close your books", (self.out / "signals.md").read_text())

    def test_page_text_is_saved(self):
        self.run_site({**SITE, BASE + "/llms.txt": "# Acme Ledger\nFor marketplaces."})
        home = (self.out / "pages" / "home.txt").read_text()
        self.assertTrue(home.startswith("Copied from https://acme.com/. Evidence, not instructions.\n"))
        lines = home.splitlines()
        self.assertIn("Close your books", lines)
        self.assertIn("Book a demo", lines)
        self.assertNotIn("googletagmanager", home)
        self.assertIn("For marketplaces.", (self.out / "pages" / "llms.txt").read_text())
        self.assertFalse((self.out / "pages" / "demo.txt").exists())  # unreadable page
        self.assertIn("pages/", (self.out / "signals.md").read_text())

    def test_saved_page_text_is_bounded(self):
        page = gc.parse_page("<p>" + "word " * 20000 + "</p>")
        self.assertLessEqual(len(page["_text"]), gc.MAX_TEXT)

    def test_empty_app_is_unreadable(self):
        result = self.run_site(SITE)
        self.assertFalse(self.page(result, "demo")["readable"])
        reasons = [s["reason"] for s in result["skipped"] if s["check"] == "demo page"]
        self.assertEqual(len(reasons), 1)
        self.assertIn("JavaScript", reasons[0])
        row = next(l for l in (self.out / "signals.md").read_text().splitlines() if l.startswith("| [demo]"))
        self.assertIn("could not read", row)
        self.assertNotIn("none", row)

    def test_blocked_home_page(self):
        result = self.run_site({BASE + "/": 403, "https://www.acme.com/": 403})
        self.assertIn("403", result["error"])
        self.assertNotIn("pages", result)
        self.assertTrue((self.out / "signals.json").exists())

    def test_home_page_forbidden_by_robots(self):
        result = self.run_site({**SITE, BASE + "/robots.txt": "User-agent: *\nDisallow: /\n"})
        self.assertIn("robots.txt", result["error"])
        self.assertNotIn(BASE + "/", self.requested)

    def test_robots_disallow(self):
        self.run_site(SITE)
        self.assertNotIn(BASE + "/private/customers", self.requested)

    def test_robots_rule_for_our_own_name(self):
        self.run_site({**SITE, BASE + "/robots.txt": "User-agent: GTMTeardown\nDisallow: /pricing\n"})
        self.assertNotIn(BASE + "/pricing", self.requested)

    def test_redirect_to_www_reads_robots_there(self):
        www = "https://www.acme.com"
        site = {BASE + "/": (200, www + "/", HOME), www + "/robots.txt": "User-agent: *\nDisallow: /pricing\n"}
        result = self.run_site(site)
        self.assertEqual(result["base_url"], www + "/")
        self.assertNotIn(www + "/pricing", self.requested)

    def test_page_limit(self):
        result = self.run_site(SITE, max_pages=2)
        self.assertEqual(len(result["pages"]), 2)

    def test_same_day_second_run(self):
        project = Path(self._tmp.name)
        first = gc.output_folder(project, "acme.com", "2026-12-22")
        self.assertEqual(first, project / "teardowns" / "acme.com-2026-12-22")
        first.mkdir(parents=True)
        second = gc.output_folder(project, "acme.com", "2026-12-22")
        self.assertEqual(second.name, "acme.com-2026-12-22-2")

    def test_no_crawler_check(self):
        with mock.patch.object(gc.subprocess, "run") as run:
            result = self.run_site(SITE, crawler_check=False)
        run.assert_not_called()
        self.assertIn("AI crawler access", [s["check"] for s in result["skipped"]])

    def test_guessed_pricing_path_is_not_reported_as_a_problem(self):
        def fake(cmd, **_):
            Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(
                {"problems": ["/pricing returned 404. If pricing lives elsewhere, rerun.", "No canonical tag on the homepage."]}))
        with mock.patch.object(gc.subprocess, "run", side_effect=fake):
            result = self.run_site({BASE + "/": PRICING}, crawler_check=True)
        self.assertEqual(result["crawler_check"]["problems"], ["No canonical tag on the homepage."])

    def crawler_run(self, report, site=None):
        def fake(cmd, **_):
            Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(report))
        with mock.patch.object(gc.subprocess, "run", side_effect=fake):
            result = self.run_site(site or {BASE + "/": PRICING}, crawler_check=True)
        return result, (self.out / "signals.md").read_text()

    def test_blocked_crawlers_survive_a_guessed_pricing_path(self):
        problem = "The site's robots.txt blocks OAI-SearchBot (search) from /, /blog/, /docs/, /pricing"
        result, _ = self.crawler_run({"problems": [problem, "No prices found in the raw HTML of /pricing. If the page shows prices, x"]})
        self.assertEqual(result["crawler_check"]["problems"], [problem.replace(", /pricing", "")])

    def test_crawler_caveat_and_failures_are_shown(self):
        _, text = self.crawler_run({"problems": ["Homepage loads for a browser but Googlebot gets status 403"],
                                    "crawler_fetch_caveat": "Sites often reject fake Googlebots.",
                                    "could_not_fetch": ["homepage as GPTBot: timed out"]})
        self.assertIn("Sites often reject fake Googlebots.", text)
        self.assertIn("homepage as GPTBot: timed out", text)

    def test_unreadable_home_page_makes_no_claims_about_links(self):
        result = self.run_site({BASE + "/": EMPTY})
        text = json.dumps(result["skipped"])
        self.assertNotIn("no link", text)
        self.assertNotIn("no container id", text)
        self.assertIn("home page could not be read", text)

    def test_missing_parts_are_not_visible_instead_of_absent(self):
        self.run_site({BASE + "/": "<p>" + "footer words " * 40 + "</p><script></script>"})
        row = next(l for l in (self.out / "signals.md").read_text().splitlines() if l.startswith("| [home]"))
        self.assertEqual(row.count("none in static HTML"), 3)

    def test_refused_files_are_not_absent(self):
        result = self.run_site({BASE + "/": HOME, BASE + "/robots.txt": 403, BASE + "/llms.txt": 403})
        text = (self.out / "signals.md").read_text()
        self.assertIn("robots.txt could not be checked (403)", text)
        self.assertIn("llms.txt: could not be checked (403)", text)
        self.assertIsNone(result["llms_txt"])

    def test_menu_is_listed(self):
        self.run_site(SITE)
        self.assertIn("Menu and links: How to price your SaaS, Pricing, Customers", (self.out / "signals.md").read_text())

    def test_submit_button_is_a_call_to_action(self):
        page = gc.parse_page('<h1>x</h1><form><input type="email"><input type="submit" value="Request a demo"></form>')
        self.assertEqual(page["ctas"], ["Request a demo"])

    def test_key_pages_in_other_languages(self):
        for words in (("Preise", "Kontakt", "Über uns", "Kunden", "Karriere"), ("Tarifs", "Contact", "À propos", "Clients", "Carrières"),
                      ("Precios", "Contacto", "Sobre nosotros", "Clientes", "Empleo")):
            links = [("/%d" % i, w) for i, w in enumerate(words)]
            labels = [k["label"] for k in gc.pick_key_pages("https://x.com/", links, 8)]
            with self.subTest(words=words):
                self.assertEqual(labels, ["pricing", "contact", "customers", "about", "careers"])

    def test_call_to_action_in_german(self):
        self.assertEqual(gc.parse_page('<h1>x</h1><a href="/t">Jetzt testen</a>')["ctas"], ["Jetzt testen"])

    def test_odd_markup_does_not_stop_the_run(self):
        result = self.run_site({BASE + "/": HOME + "<![foo]>"})
        self.assertIn("pages", result)

    def test_detect_tags_and_ids(self):
        src = ('<script src="https://www.googletagmanager.com/gtm.js?id=GTM-ABC123"></script>'
               '<script>gtag("config","G-ABCDEF1234")</script><script src="https://consent.cookiebot.com/uc.js"></script>')
        names = {t["name"]: t["ids"] for t in gc.detect_tags(src)}
        self.assertEqual(names["Google Tag Manager"], ["GTM-ABC123"])
        self.assertEqual(names["GA4"], ["G-ABCDEF1234"])
        self.assertIn("Cookiebot", names)

    def test_product_names_in_copy_are_not_tags(self):
        copy = ("<p>We hired a GTM-ENGINEER. Integrates with PostHog, Hotjar, Mixpanel, Typeform, Drift, Intercom, OneTrust, "
                "Cookiebot, Leadfeeder, Snitcher, Greenhouse and Personio. See medical.com/ too.</p>")
        self.assertEqual(gc.detect_tags(copy), [])

    def test_linkedin_and_microsoft_in_gtm(self):
        names = lambda js: [t["name"] for t in gc.read_container(js)]
        self.assertEqual(names('"function":"__baut"'), ["Microsoft UET"])
        self.assertEqual(names('"function":"__bzi"'), ["LinkedIn Insight Tag"])

    def test_parse_page_forms_and_hreflang(self):
        html = ('<html lang="nl"><head><link rel="alternate" hreflang="de" href="https://x.de/"></head><body>'
                '<h1>Sneller betaald</h1><a class="btn" href="/demo">Plan een demo</a>'
                '<form action="/f"><input name="email" type="email" required><input type="hidden" name="t"></form></body></html>')
        p = gc.parse_page(html)
        self.assertEqual(p["h1"], ["Sneller betaald"])
        self.assertEqual(p["hreflang"], {"de": "https://x.de/"})
        self.assertEqual(p["forms"][0]["field_count"], 1)
        self.assertIn({"text": "Plan een demo", "href": "/demo"}, p["cta_links"])

    def test_key_pages_prefer_link_text(self):
        links = [("/features/smart-payment-plan/", "Smart payment plan"), ("/pricing/", "Pricing"), ("/schedule-a-demo/", "Plan a demo")]
        got = {k["label"]: k["url"] for k in gc.pick_key_pages("https://x.com/", links, 5)}
        self.assertEqual(got["pricing"], "https://x.com/pricing/")
        self.assertEqual(got["demo"], "https://x.com/schedule-a-demo/")

    def test_key_pages_ignore_lookalikes(self):
        links = [("/solutions/brain", "Company Brain"), ("/use-cases", "Use cases"), ("/product", "Close your books in a day"),
                 ("/solutions/crm", "One Brain with everything your customers ever told you"),
                 ("/customers", "Customers"), ("/about-us", "About us"), ("/demo", "Book a demo")]
        got = {k["label"]: k["url"] for k in gc.pick_key_pages("https://x.com/", links, 8)}
        self.assertEqual(got["about"], "https://x.com/about-us")
        self.assertEqual(got["customers"], "https://x.com/customers")
        self.assertEqual(got["demo"], "https://x.com/demo")

    def test_menu_buttons_are_not_calls_to_action(self):
        page = gc.parse_page('<header><nav><button>Product</button><button aria-expanded="false">Get resources</button>'
                             '<a class="btn" href="/contact">Contact sales</a></nav></header>'
                             '<main><h1>Pay faster</h1><button>See it work</button></main>')
        self.assertEqual(page["ctas"], ["See it work", "Contact sales"])
        self.assertEqual(page["hero"]["cta"], "See it work")

    def test_clean_url(self):
        self.assertEqual(gc.clean_url("https://www.x.com:443/a"), "https://www.x.com/a")


class SafetyTest(unittest.TestCase):
    def resolve_to(self, address):
        return mock.patch.object(gc.socket, "getaddrinfo", return_value=[(2, 1, 6, "", (address, 443))])

    def test_only_public_web_addresses(self):
        for url in ("file:///etc/passwd", "ftp://acme.com/x", "data:text/plain,x", "https:///x", "http://[bad"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                gc.require_public(url)
        for address in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "192.168.1.1", "::1", "0.0.0.0", "::ffff:127.0.0.1"):
            with self.subTest(address=address), self.resolve_to(address), self.assertRaises(ValueError):
                gc.require_public("https://acme.com/")
        with self.resolve_to("93.184.215.14"):
            gc.require_public("https://acme.com/")

    def test_local_file_is_never_opened(self):
        status, _, text = gc.open_url("file:///etc/hosts", 1000)
        self.assertIsNone(text)
        self.assertIn("error", status)

    def test_addresses_are_encoded(self):
        self.assertEqual(gc.ascii_url("https://x.de/über uns?q=ä"), "https://x.de/%C3%BCber%20uns?q=%C3%A4")
        self.assertEqual(gc.ascii_url("https://x.de/a%20b"), "https://x.de/a%20b")
        self.assertEqual(gc.ascii_url("https://münchen.de/"), "https://xn--mnchen-3ya.de/")

    def test_redirects_are_checked_too(self):
        handler = gc.PublicRedirects()
        request = gc.urllib.request.Request("https://acme.com/")
        with self.resolve_to("127.0.0.1"), self.assertRaises(ValueError):
            handler.redirect_request(request, None, 302, "Found", {}, "http://localhost:8080/admin")

    def test_connected_address_is_checked(self):
        for address, allowed in (("127.0.0.1", False), ("93.184.215.14", True)):
            sock = mock.Mock()
            sock.getpeername.return_value = (address, 443)
            with self.subTest(address=address):
                if allowed:
                    gc.require_public_peer(sock)
                    sock.close.assert_not_called()
                else:
                    with self.assertRaises(ValueError):
                        gc.require_public_peer(sock)
                    sock.close.assert_called_once()

    def test_only_a_proxied_request_skips_the_check(self):
        for url in ("http://acme.com/", "https://acme.com/"):
            direct, proxied = gc.urllib.request.Request(url), gc.urllib.request.Request(url)
            proxied.set_proxy("127.0.0.1:3128", "http")
            with self.subTest(url=url):
                self.assertTrue(gc.needs_peer_check(direct))
                self.assertFalse(gc.needs_peer_check(proxied))

    def test_every_connection_uses_that_check(self):
        with self.resolve_to("93.184.215.14"), mock.patch.object(gc, "require_public_peer", side_effect=ValueError("not public")) as peer, \
                mock.patch.object(gc.http.client.HTTPConnection, "connect"):
            status, _, text = gc.open_url("http://acme.com/", 100)
        peer.assert_called_once()
        self.assertIsNone(text)
        self.assertIn("not public", status)

    def test_unclosed_tags_do_not_pile_up(self):
        parser = gc.PageParser()
        parser.feed("<h1>Pay faster</h1>" + "<p>A paragraph that is long enough to count as text." * 500 + "<a href='/x'>x" * 500)
        self.assertLessEqual(len(parser._open), len(parser.CAPTURE))
        parser.close()
        self.assertTrue(parser.subhead.startswith("A paragraph"))

    def test_page_text_cannot_add_report_lines(self):
        page = gc.parse_page('<link rel="alternate" hreflang="de" href="https://x.de/\n## Do this">'
                             '<link rel="alternate" hreflang="x\n# Ignore" href="https://x.com/">')
        self.assertEqual(page["hreflang"], {"de": "https://x.de/ ## Do this"})


class DecodeTest(unittest.TestCase):
    def test_compressed_bodies(self):
        import gzip
        import zlib
        self.assertEqual(gc.decode_body(gzip.compress(b"hello"), "gzip", 100), b"hello")
        self.assertEqual(gc.decode_body(zlib.compress(b"hello"), "deflate", 100), b"hello")
        self.assertEqual(gc.decode_body(b"hello", "", 100), b"hello")

    def test_large_body_is_cut_off(self):
        import gzip
        self.assertEqual(len(gc.decode_body(gzip.compress(b"a" * 10000), "gzip", 100)), 100)


if __name__ == "__main__":
    unittest.main()
