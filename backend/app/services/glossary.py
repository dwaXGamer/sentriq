"""Plain-English meanings of technical words. One source for the app and the PDF report."""
import json
from functools import cache
from pathlib import Path


@cache
def terms() -> list[dict]:
    return json.loads((Path(__file__).parent.parent / "content" / "glossary.json").read_text())


def for_check(check_id: str) -> dict | None:
    """The longest matching prefix wins, so header.csp is found before a general header entry."""
    hits = [(len(p), t) for t in terms() for p in t["checks"] if check_id == p or check_id.startswith(p + ".")]
    return max(hits, key=lambda h: h[0])[1] if hits else None
