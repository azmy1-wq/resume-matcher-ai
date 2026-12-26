"""Prompt guardrails (Week 4) and the four-fifths fairness check."""

from matcher.safety.fairness import evaluate_fairness
from matcher.safety.guardrails import CareerFeedback, FeedbackResult, generate_feedback, sanitize

__all__ = [
    "CareerFeedback",
    "FeedbackResult",
    "evaluate_fairness",
    "generate_feedback",
    "sanitize",
]
