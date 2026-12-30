"""Explainable scoring. Each category starts at 100 and loses points for each weakness.

- Points lost = severity points x confidence factor.
- Related weaknesses share a group, and only the largest loss in a group counts.
- Unknown and not-applicable checks never lose points. They lower coverage instead.
- If the website could not be read, or a module failed, there is no overall score at all.
- A category where under half the checks finished counts as not measured.
- A category nobody measured has no score and its weight is shared by the others.
"""
from collections.abc import Iterable

from app.models import Confidence as C, ControlStatus, Severity as S
from app.scanner.types import CheckResult, Outcome

VERSION = "1.1"
WEIGHTS = {"email": 25, "website": 25, "dns": 15, "exposure": 15, "privacy": 20}
POINTS = {S.CRITICAL: 70, S.HIGH: 35, S.MEDIUM: 15, S.LOW: 5, S.INFORMATIONAL: 0}
FACTOR = {C.CONFIRMED: 1.0, C.HIGH: 0.9, C.MEDIUM: 0.6, C.LOW: 0.3}
CRITICAL_CAP = 49
MIN_COVERAGE = 50  # percent of checks that must finish before an area gets a score


def score_category(results: list[CheckResult]) -> dict:
    measured = [r for r in results if r.outcome in (Outcome.PASS, Outcome.FAIL)]
    unknown = [r for r in results if r.outcome == Outcome.UNKNOWN]
    if not measured:
        return {"score": None, "coverage": 0 if unknown else None, "deductions": []}
    worst: dict[str, dict] = {}
    for r in measured:
        if r.outcome != Outcome.FAIL:
            continue
        lost = round(POINTS[S(r.severity)] * FACTOR[C(r.confidence)], 1)
        key = r.group or r.check_id
        if lost and lost > worst.get(key, {"points": 0})["points"]:
            worst[key] = {"check_id": r.check_id, "title": r.title, "points": lost}
    deductions = sorted(worst.values(), key=lambda d: -d["points"])
    coverage = round(100 * len(measured) / (len(measured) + len(unknown)))
    if coverage < MIN_COVERAGE and not deductions:
        return {"score": None, "coverage": coverage, "deductions": []}
    return {"score": round(max(0.0, 100 - sum(d["points"] for d in deductions)), 1),
            "coverage": coverage,
            "deductions": deductions}


def score_privacy(statuses: Iterable[ControlStatus], total: int) -> dict:
    value = {ControlStatus.IMPLEMENTED: 1.0, ControlStatus.PARTIALLY_IMPLEMENTED: 0.5,
             ControlStatus.NOT_IMPLEMENTED: 0.0}
    statuses = list(statuses)
    scored = [value[s] for s in statuses if s in value]
    applicable = total - sum(s == ControlStatus.NOT_APPLICABLE for s in statuses)
    if not scored:
        return {"score": None, "coverage": 0, "deductions": []}
    return {"score": round(100 * sum(scored) / len(scored), 1),
            "coverage": round(100 * len(scored) / applicable) if applicable else 100,
            "deductions": [], "self_reported": True}


def is_incomplete(results: list[CheckResult]) -> bool:
    return any(r.outcome == Outcome.UNKNOWN and (r.check_id == "website.reachable" or r.check_id.endswith(".module"))
               for r in results)


def score(results: list[CheckResult], privacy: dict | None = None) -> dict:
    categories = {c: score_category([r for r in results if r.category == c]) for c in WEIGHTS if c != "privacy"}
    categories["privacy"] = privacy or {"score": None, "coverage": 0, "deductions": []}
    used = {c: WEIGHTS[c] for c, v in categories.items() if v["score"] is not None}
    for c, v in categories.items():
        v["weight"] = round(100 * used[c] / sum(used.values()), 1) if c in used else 0
    overall = None
    # Self-reported answers alone never produce an overall security score.
    if any(c != "privacy" for c in used) and not is_incomplete(results):
        overall = sum(categories[c]["score"] * w for c, w in used.items()) / sum(used.values())
        if any(r.outcome == Outcome.FAIL and r.severity == S.CRITICAL for r in results):
            overall = min(overall, CRITICAL_CAP)
        overall = round(overall, 1)
    return {"overall": overall, "categories": categories, "version": VERSION}
