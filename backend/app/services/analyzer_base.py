from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


SEVERITY_WEIGHTS: dict[str, int] = {
    "high": 3,
    "medium": 2,
    "low": 1,
}


@dataclass
class RuleCheckResult:
    rule_id: str
    passed: bool
    severity: str  # "high" | "medium" | "low"
    weight: int
    description: str
    why_it_matters: str
    recommended_fix: str
    page_slug: str = ""
    suggested_correction: str = ""
    applicable: bool = True
    ai_assisted: bool = False


def compute_weighted_score(results: list[RuleCheckResult] | list[dict[str, Any]]) -> float:
    """
    Compute compliance score using the PDR formula:
        Score = 100 * sum(w_i * pass_i) / sum(w_i)
    where w_i is determined by severity (High=3, Medium=2, Low=1)
    and only applicable rules are included in the denominator.
    """
    applicable_weight = 0
    passed_weight = 0

    for item in results:
        if isinstance(item, RuleCheckResult):
            if not item.applicable:
                continue
            w = item.weight or SEVERITY_WEIGHTS.get(item.severity, 1)
            applicable_weight += w
            if item.passed:
                passed_weight += w
        else:
            if not item.get("applicable", True):
                continue
            sev = str(item.get("severity", "low")).lower()
            w = int(item.get("weight") or SEVERITY_WEIGHTS.get(sev, 1))
            applicable_weight += w
            if item.get("passed"):
                passed_weight += w

    if applicable_weight <= 0:
        return 100.0
    return round(100.0 * passed_weight / applicable_weight, 2)


class Analyzer(ABC):
    """Common interface implemented by SEOEngine and GEOEngine."""

    @abstractmethod
    def run(self, page: Any) -> dict[str, Any]:
        """
        Analyze a page (Page model, dict with html_content/slug, or raw HTML string)
        and return structured compliance results including score and issues.
        """
        raise NotImplementedError
