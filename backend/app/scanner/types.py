import enum
from dataclasses import asdict, dataclass, field

from app.models import Confidence, Severity


class Outcome(enum.StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    UNKNOWN = "UNKNOWN"  # could not be measured, never treated as a weakness


@dataclass
class CheckResult:
    check_id: str
    category: str  # email | website | dns | exposure
    outcome: Outcome
    asset: str
    title: str
    explanation: str
    remediation: str = ""
    severity: Severity = Severity.INFORMATIONAL
    confidence: Confidence = Confidence.CONFIRMED
    evidence: dict = field(default_factory=dict)
    references: list[str] = field(default_factory=list)
    group: str | None = None  # related checks share a group so they are scored once

    def as_dict(self) -> dict:
        return asdict(self)
