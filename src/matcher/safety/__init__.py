"""Prompt guardrails (Week 4) and the four-fifths fairness check."""

from matcher.safety.fairness import evaluate_fairness
from matcher.safety.guardrails import CareerFeedback, FeedbackResult, generate_feedback, sanitize
from matcher.safety.review import review_flags

__all__ = [
    "CareerFeedback",
    "FeedbackResult",
    "evaluate_fairness",
    "generate_feedback",
    "review_flags",
    "sanitize",
]
