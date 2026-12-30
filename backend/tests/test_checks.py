import logging

import httpx
import pytest

from app.models import Confidence as C, ControlStatus as K, Severity as S
from app.scanner import net
from app.scanner.checks import exposure, mail, web
from app.scanner.dns import DnsUnknown
from app.scanner.net import Page
from app.scanner.types import CheckResult, Outcome as O
from app.services.scoring import score, score_category, score_privacy


class FakeDns:
    def __init__(self, txt=None, broken=()):
        self.t, self.broken = txt or {}, broken

    def txt(self, name):
        if name in self.broken:
            raise DnsUnknown("timeout")
        return self.t.get(name, [])


def by_id(rs):
    return {r.check_id: r for r in rs}


@pytest.mark.parametrize("records,check,outcome", [
    ([], "spf.present", O.FAIL),
    (["v=spf1 -all", "v=spf1 ~all"], "spf.present", O.FAIL),
    (["v=spf10 -all"], "spf.present", O.FAIL),
    (["v=spf1 +all"], "spf.policy", O.FAIL),
    (["v=spf1 all"], "spf.policy", O.FAIL),
    (["v=spf1 a ?all"], "spf.policy", O.FAIL),
    (["v=spf1 mx -all"], "spf.policy", O.PASS),
    (["v=spf1 redirect=x.com"], "spf.policy", O.PASS),
    (["v=spf1 ip4:10.0.0.0/8 -all"], "spf.broad", O.FAIL),
    (["v=spf1 " + "a:x.com " * 11 + "-all"], "spf.lookups", O.FAIL)])
def test_spf(records, check, outcome):
    assert by_id(mail.check_spf(FakeDns({"d.co": records}), "d.co"))[check].outcome == outcome


def test_spf_counts_nested_lookups_and_survives_loops():
    dns = FakeDns({"a.co": ["v=spf1 include:b.co -all"], "b.co": ["v=spf1 include:a.co include:c.co mx -all"]})
    assert mail.count_spf_lookups(dns, dns.txt("a.co")[0], {"a.co"}) == 4


def test_dns_failure_is_unknown_not_a_weakness():
    dns = FakeDns(broken={"d.co", "_dmarc.d.co"})
    results = mail.check_spf(dns, "d.co") + mail.check_dmarc(dns, "d.co")
    assert {r.outcome for r in results} == {O.UNKNOWN}


@pytest.mark.parametrize("domain,txt,outcome", [
    ("d.co", {"_dmarc.d.co": ["v=DMARC1; p=reject; rua=mailto:a@d.co"]}, O.PASS),
    ("d.co", {"_dmarc.d.co": ["v=DMARC1; p=none"]}, O.FAIL),
    ("d.co", {"_dmarc.d.co": ["v=DMARC1; rua=mailto:a@d.co"]}, O.FAIL),
    ("s.d.co", {"_dmarc.d.co": ["v=DMARC1; p=reject"]}, O.PASS),
    ("s.d.co", {"_dmarc.d.co": ["v=DMARC1; p=reject; sp=none"]}, O.FAIL)])
def test_dmarc_policy(domain, txt, outcome):
    assert by_id(mail.check_dmarc(FakeDns(txt), domain))["dmarc.policy"].outcome == outcome


def test_missing_dkim_is_unknown():
    assert mail.check_dkim(FakeDns(), "d.co", [])[0].outcome == O.UNKNOWN


def page(body=b"", status=200, **headers):
    return Page("https://d.co/", status, httpx.Headers({k.replace("_", "-"): v for k, v in headers.items()}), body)


class FakeClient:
    def __init__(self, pages, default):
        self.pages, self.default = pages, default

    def get(self, url, max_bytes=None):
        return self.pages.get(url.removeprefix("https://d.co"), self.default)


def test_catch_all_site_gives_no_false_exposures():
    home = page(b"<!doctype html><html>APP_KEY=1\nDB_PASS=2 phpinfo</html>", content_type="text/html")
    assert not [r for r in exposure.run(FakeClient({}, home), "d.co", home) if r.outcome == O.FAIL]


def test_exposed_env_is_found_and_secret_is_not_kept():
    pages = {"/.env": page(b"APP_KEY=abc\nDB_PASSWORD=hunter2\n"), "/.git/HEAD": page(b"ref: refs/heads/main\n")}
    rs = by_id(exposure.run(FakeClient(pages, page(status=404)), "d.co", page()))
    assert rs["exposure.env"].outcome == O.FAIL and rs["exposure.env"].severity == S.CRITICAL
    assert rs["exposure.git"].outcome == O.FAIL and "hunter2" not in str(rs)


def test_rate_limited_site_is_unknown_not_clean():
    rs = by_id(exposure.run(FakeClient({}, page(status=429)), "d.co", page()))
    assert rs["exposure.env"].outcome == O.UNKNOWN


def test_headers_and_technology():
    p = page(b'<html><meta name="generator" content="WordPress 6.1"></html>', content_type="text/html",
             strict_transport_security="max-age=60", content_security_policy="frame-ancestors 'self'")
    rs = by_id(web.check_headers("d.co", p))
    assert rs["header.hsts"].outcome == O.FAIL and rs["header.frame"].outcome == O.PASS
    assert web.identify("d.co", p).evidence["technologies"]["WordPress"]["version"] == "6.1"


def res(outcome=O.FAIL, sev=S.HIGH, conf=C.CONFIRMED, cat="email", cid="x", group=None):
    return CheckResult(cid, cat, outcome, "d", "t", "e", "", sev, conf, group=group)


def test_group_counts_once_and_confidence_matters():
    assert score_category([res(cid="a", group="g"), res(cid="b", group="g", sev=S.LOW)])["score"] == 65
    assert score_category([res(conf=C.LOW)])["score"] == 89.5


def test_unknown_lowers_coverage_not_score():
    s = score_category([res(O.PASS), res(O.UNKNOWN)])
    assert (s["score"], s["coverage"]) == (100, 50)
    assert score_category([res(O.UNKNOWN)])["score"] is None


def test_unmeasured_areas_do_not_change_the_overall_score():
    s = score([res(O.PASS), res(O.PASS, cat="dns")])
    assert s["overall"] == 100 and s["categories"]["website"]["score"] is None
    assert sum(c["weight"] for c in s["categories"].values()) == pytest.approx(100, abs=.2)


def test_critical_caps_overall_and_answers_alone_give_none():
    assert score([res(O.PASS), res(sev=S.CRITICAL, cat="exposure")])["overall"] <= 49
    assert score([], score_privacy([K.IMPLEMENTED], 2))["overall"] is None


def test_privacy_score():
    s = score_privacy([K.IMPLEMENTED, K.PARTIALLY_IMPLEMENTED, K.NOT_APPLICABLE, K.REQUIRES_REVIEW], 5)
    assert s["score"] == 75 and s["coverage"] == 50


def test_report_uses_our_fonts_and_nothing_else():
    from weasyprint import HTML

    from app.services.report import TEMPLATES, OnlyOurFonts, plain
    font = (TEMPLATES / "assets/Sora.ttf").as_uri()
    assert OnlyOurFonts().fetch(font).read(4)
    for url in ("file:///etc/passwd", "http://169.254.169.254/", font + "/../../report.html", "data:text/plain,x"):
        with pytest.raises(ValueError):
            OnlyOurFonts().fetch(url)
    warnings = []
    handler = logging.Handler()
    handler.emit = warnings.append
    logging.getLogger("weasyprint").addHandler(handler)
    page = f"<style>@font-face{{font-family:U;src:url({font})}}p{{font-family:U}}</style><p>Hi</p>"
    HTML(string=page, url_fetcher=OnlyOurFonts()).write_pdf()
    logging.getLogger("weasyprint").removeHandler(handler)
    assert not warnings
    assert plain({"resend": 1024, "a": ["x", "y"]}) == "resend: 1024, a: x, y"


def test_firewall_challenge_stops_the_scan_and_proves_nothing():
    wall, asked = page(status=403, x_vercel_mitigated="challenge"), []

    class Client(FakeClient):
        def get(self, url, max_bytes=None):
            asked.append(url)
            return page(status=404) if len(asked) < 3 else wall
    rs = by_id(exposure.run(Client({}, wall), "d.co", page()))
    assert len(asked) == 3 and rs["exposure.env"].outcome == O.PASS
    assert {r.outcome for k, r in rs.items() if k != "exposure.env"} == {O.UNKNOWN}


def test_site_that_refuses_everything_is_unknown():
    assert {r.outcome for r in exposure.run(FakeClient({}, page(status=403)), "d.co", page())} == {O.UNKNOWN}


def test_incomplete_assessment_has_no_overall_score():
    blocked = CheckResult("website.reachable", "website", O.UNKNOWN, "d", "t", "e")
    s = score([res(O.PASS), res(O.PASS, cat="website"), blocked])
    assert s["overall"] is None and s["categories"]["email"]["score"] == 100


def test_email_only_domain_is_not_punished(monkeypatch):
    def nothing(host):
        raise net.NoAddress(host)
    monkeypatch.setattr(net, "resolve_public", nothing)
    found, home = web.run(net.SafeClient(frozenset({"d.co", "www.d.co"})), "d.co")
    found += exposure.run(None, "d.co", home, has_site=False)
    assert {r.outcome for r in found} == {O.NOT_APPLICABLE}
    assert score([res(O.PASS), *found])["overall"] == 100


def test_mostly_blocked_area_gets_no_score_unless_it_found_a_problem():
    few = [res(O.PASS)] + [res(O.UNKNOWN)] * 3
    assert score_category(few) == {"score": None, "coverage": 25, "deductions": []}
    assert score_category([res(sev=S.CRITICAL), *few])["score"] == 30  # a real problem always counts


def test_every_check_has_a_plain_explanation():
    import re
    from pathlib import Path

    from app.services.glossary import for_check, terms
    code = "".join(f.read_text() for f in Path("app/scanner/checks").glob("*.py"))
    ids = set(re.findall(r'"((?:spf|dkim|dmarc|mx|ns|caa|dnssec|tls|cert|https|tech|header|exposure)\.[a-z_]+)"', code))
    assert len(ids) > 20 and [i for i in ids if not for_check(i)] == []
    assert for_check("header.csp")["id"] == "csp"
    assert len({t["id"] for t in terms()}) == len(terms())


def test_engine_reports_each_step_and_result(monkeypatch):
    from app.scanner import engine
    from app.scanner.types import CheckResult
    row = CheckResult("x.y", "email", O.FAIL, "d.co", "Found it", "why")

    def email(dns, domain, selectors):
        dns.note("step", "asked")
        return [row]
    monkeypatch.setattr(engine.mail, "run", email)
    monkeypatch.setattr(engine.dnsrec, "run", lambda dns, domain: [])
    monkeypatch.setattr(engine.web, "run", lambda client, domain: (client.note("step", "opened"), ([], None))[1])
    monkeypatch.setattr(engine.exposure, "run", lambda *a: [])
    seen = []
    engine.run_all("d.co", [], lambda *a: None, lambda *a: seen.append(a))
    assert seen == [("email", "step", "asked"), ("email", "fail", "Found it"), ("website", "step", "opened")]
