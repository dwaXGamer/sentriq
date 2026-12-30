from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup
from weasyprint import HTML
from weasyprint.urls import URLFetcher, URLFetcherResponse

from app.scanner.types import Outcome
from app.services.glossary import for_check

TEMPLATES = Path(__file__).parent.parent / "templates"
env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(default=True))
NAMES = {"email": "Email", "website": "Website", "dns": "DNS and domain", "exposure": "Exposure",
         "privacy": "Data protection"}
RANK = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFORMATIONAL"]


COLOURS = {"midnight": "#101D2B", "teal": "#173D48", "blue": "#173F70", "violet": "#3F2C78", "copper": "#6B3210",
           "rose": "#701F40"}


class OnlyOurFonts(URLFetcher):
    """Report text comes partly from scanned sites, so the PDF engine may load our fonts and nothing else."""

    def fetch(self, url, headers=None):
        for font in (TEMPLATES / "assets").glob("*.ttf"):
            if url == font.as_uri():
                return URLFetcherResponse(url, font.read_bytes(), {"Content-Type": "font/ttf"})
        raise ValueError("Blocked")


def plain(value) -> str:
    """Evidence as readable text instead of raw data."""
    if isinstance(value, dict):
        return ", ".join(f"{k}: {plain(v)}" for k, v in value.items())
    if isinstance(value, list):
        return ", ".join(plain(v) for v in value)
    return str(value)


env.filters["plain"] = plain


def assessment_pdf(org, a, score, rows: list[dict]) -> bytes:
    fails = sorted((r for r in rows if r["outcome"] == Outcome.FAIL), key=lambda r: RANK.index(r["severity"]))
    cfg = {"explain": True, "evidence": True, "passed": True} | (org.report_settings or {})
    html = env.get_template("report.html").render(
        org=org, cfg=cfg, colour=COLOURS.get(cfg.get("colour"), COLOURS["midnight"]), meaning=for_check, a=a, score=score, logo=Markup((TEMPLATES / "logo.svg").read_text()), names=NAMES, fails=fails, assets=(TEMPLATES / "assets").as_uri(),
        counts=[(s, sum(r["severity"] == s for r in fails)) for s in RANK],
        passed=[r for r in rows if r["outcome"] == Outcome.PASS],
        unknown=[r for r in rows if r["outcome"] == Outcome.UNKNOWN])
    return HTML(string=html, url_fetcher=OnlyOurFonts()).write_pdf()
