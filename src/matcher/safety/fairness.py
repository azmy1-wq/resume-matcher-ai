"""Four-fifths (80%) adverse impact check on shortlisting decisions."""

from collections import Counter
from collections.abc import Iterable, Mapping

FOUR_FIFTHS = 0.8


def evaluate_fairness(records: Iterable[Mapping], threshold: float) -> dict:
    """Compare shortlist rates between groups.

    Each record is ``{"group": str, "score": number}`` and is shortlisted when its score is at
    least ``threshold``. If nobody is shortlisted, every group is treated alike and the ratio
    is 1.0.
    """
    total, passed = Counter(), Counter()
    for record in records:
        total[record["group"]] += 1
        passed[record["group"]] += record["score"] >= threshold

    selection_rates = {group: round(passed[group] / total[group], 3) for group in total}
    highest = max(selection_rates.values(), default=0)
    impact_ratio = round(min(selection_rates.values()) / highest, 3) if highest > 0 else 1.0
    return {
        "selection_rates": selection_rates,
        "impact_ratio": impact_ratio,
        "passes_four_fifths": impact_ratio >= FOUR_FIFTHS,
    }
