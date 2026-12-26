"""Ranking quality gate: a change that makes the matcher rank worse fails here.

It runs on the dev split of the golden set. The test split stays held out: running it on every
``pytest`` would use it up, so it is scored once per model version with ``--final-test``.
"""

import dataclasses
import math
import re

import pytest

from matcher.ranking import HybridMatcher, evaluate, hybrid_matcher, load_config
from matcher.taxonomy import normalizer

MIN_NDCG_AT_10 = 0.80
MIN_PRECISION_AT_5 = 0.75


def hybrid_metrics():
    return evaluate.evaluate()["rankers"]["Hybrid matcher"]


@pytest.fixture(scope="module")
def metrics():
    return hybrid_metrics()


def test_ndcg_at_10_gate(metrics):
    assert metrics["ndcg_at_10"] >= MIN_NDCG_AT_10


def test_precision_at_5_gate(metrics):
    assert metrics["precision_at_5"] >= MIN_PRECISION_AT_5


def test_no_single_job_hides_behind_the_average(metrics):
    assert min(metrics["ndcg_per_job"]) >= MIN_NDCG_AT_10


def test_ndcg_uses_the_agreed_formula():
    """DCG@K = sum((2**rel - 1) / log2(rank + 1)) and NDCG@K = DCG@K / IDCG@K."""

    def dcg(labels, k):
        return sum((2**rel - 1) / math.log2(rank + 1) for rank, rel in enumerate(labels[:k], 1))

    ranked = [2, 3, 0, 1, 3, 0, 2, 0, 1, 1, 2, 0]  # already in score order, no ties
    scores = list(range(len(ranked), 0, -1))
    expected = dcg(ranked, 10) / dcg(sorted(ranked, reverse=True), 10)
    assert evaluate.ndcg_at_k(ranked, scores, k=10) == pytest.approx(expected)


# A gate that cannot fail protects nothing, so these break the matcher on purpose.


def test_gate_catches_unused_skills_being_counted(monkeypatch):
    monkeypatch.setattr(hybrid_matcher, "drop_unclaimed", lambda text: text)
    assert hybrid_metrics()["precision_at_5"] < MIN_PRECISION_AT_5


def test_gate_catches_a_careless_regex_change(monkeypatch):
    lookup, pattern = normalizer._matcher()
    case_sensitive = re.compile(pattern.pattern)
    monkeypatch.setattr(normalizer, "_matcher", lambda: (lookup, case_sensitive))
    assert hybrid_metrics()["precision_at_5"] < MIN_PRECISION_AT_5


def test_gate_catches_experience_outweighing_skills(monkeypatch):
    weights = {
        "mandatory_skills": 0.0,
        "preferred_skills": 0.1,
        "text_similarity": 0.0,
        "experience": 0.9,
    }
    config = dataclasses.replace(load_config(), weights=weights, cap_min_coverage=0.0)
    monkeypatch.setattr(
        evaluate, "HybridMatcher", lambda corpus: HybridMatcher(corpus, config=config)
    )
    broken = hybrid_metrics()
    assert broken["ndcg_at_10"] < MIN_NDCG_AT_10
    assert broken["precision_at_5"] < MIN_PRECISION_AT_5
