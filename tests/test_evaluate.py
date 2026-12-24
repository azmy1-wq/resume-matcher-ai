import math

import pytest

from matcher.ranking import evaluate


def test_precision_at_5_counts_strong_matches():
    assert evaluate.precision_at_k([3, 2, 1, 0, 2, 3], [6, 5, 4, 3, 2, 1]) == pytest.approx(3 / 5)


def test_precision_at_5_shares_ties():
    # Nothing is ranked, so the result is the share of relevant resumes: 2 of 8.
    assert evaluate.precision_at_k([3, 2, 0, 0, 0, 0, 0, 0], [1.0] * 8) == pytest.approx(2 / 8)


def test_ndcg_matches_a_hand_calculation():
    best = 7 + 3 / math.log2(3)
    swapped = 3 + 7 / math.log2(3)
    assert evaluate.ndcg_at_k([3, 2, 0], [3, 2, 1]) == pytest.approx(1.0)
    assert evaluate.ndcg_at_k([3, 2, 0], [2, 3, 1]) == pytest.approx(swapped / best)


def test_pairwise_accuracy_counts_a_tie_as_half():
    queries = [({}, [{"label": 2}, {"label": 1}, {"label": 0}])]
    accuracy, total = evaluate.pairwise_accuracy(queries, [[5, 5, 1]], lambda pair: True)
    assert (accuracy, total) == (pytest.approx(2.5 / 3), 3)


def test_default_split_is_dev():
    assert {job["split"] for job, _ in evaluate.load_split()} == {"dev"}


@pytest.mark.parametrize("final_test, jobs", [(False, 4), (True, 8)])
def test_golden_set_shape(final_test, jobs):
    queries = evaluate.load_split(final_test)
    assert len(queries) == jobs
    for _, pairs in queries:
        assert sorted(pair["label"] for pair in pairs) == [0] * 4 + [1] * 3 + [2] * 3 + [3] * 2


def test_rankers_never_receive_labels():
    seen = []

    def spy(job, candidates):
        seen.extend([job, *candidates])
        return [0.0] * len(candidates)

    evaluate.run_ranker(spy, evaluate.load_split())
    allowed = set(evaluate.CANDIDATE_FIELDS) | set(evaluate.JOB_FIELDS)
    assert seen and all(set(item) <= allowed for item in seen)
