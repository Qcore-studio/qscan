"""Deterministic quality scoring."""

import math
from typing import Iterable

from .models import Issue


WEIGHTS = {"critical": 15.0, "high": 4.0, "medium": 1.5, "low": 0.35, "info": 0.05}


def issue_cost(issue: Issue) -> float:
    # Repeated log messages matter, but should not reduce a project to zero by themselves.
    frequency = 1.0 + min(3.0, math.log(max(1, issue.occurrences), 10))
    return WEIGHTS.get(issue.severity, 1.0) * frequency


def calculate_score(issues: Iterable[Issue]) -> float:
    items = list(issues)
    value = 100.0 - sum(issue_cost(issue) for issue in items)
    # A score should never visually hide a release-blocking finding.
    severities = {item.severity for item in items}
    if "critical" in severities:
        value = min(value, 59.0)
    elif "high" in severities:
        value = min(value, 79.0)
    elif "medium" in severities:
        value = min(value, 89.0)
    return round(max(0.0, value), 1)


def grade(score: float) -> str:
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    if score >= 60:
        return "D"
    return "E"
