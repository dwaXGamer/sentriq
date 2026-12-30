"""Plan limits, enforced on the server. Numbers are placeholders until pricing is decided."""
PLANS = {
    "free": {"domains": 1, "assessments_per_month": 5, "seats": 2, "monitoring": ["monthly"]},
    "starter": {"domains": 3, "assessments_per_month": 30, "seats": 5, "monitoring": ["monthly", "weekly"]},
    "business": {"domains": 10, "assessments_per_month": 150, "seats": 15, "monitoring": ["monthly", "weekly", "daily"]},
    "professional": {"domains": 30, "assessments_per_month": 600, "seats": 50, "monitoring": ["monthly", "weekly", "daily"]},
}


def limits(plan: str) -> dict:
    return PLANS.get(plan, PLANS["free"])
