from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CriterionScore:
    criterion: str
    compliance: float
    weight: float

    @property
    def contribution(self) -> float:
        return self.compliance * self.weight


def aggregate(compliances: dict[str, float], weights: dict[str, float]) -> tuple[float, list[CriterionScore]]:
    """Weighted sum of compliance values (decision #5, option 1). Contributions sum to the score (US6).

    The aggregation sits behind this one function so TOPSIS or a veto rule can replace it.
    """
    parts = [CriterionScore(c, compliances[c], weights.get(c, 0.0)) for c in compliances]
    total_weight = sum(p.weight for p in parts) or 1.0
    parts = [CriterionScore(p.criterion, p.compliance, p.weight / total_weight) for p in parts]
    return sum(p.contribution for p in parts), parts
