"""Compare the hybrid matcher with keyword baselines on the golden set.

    python -m matcher.ranking.evaluate                # dev split
    python -m matcher.ranking.evaluate --final-test   # test split; every run is logged

Tied scores share their average result, so a ranker gains nothing from the file order.
"""

import argparse
import hashlib
import json
import re
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from itertools import groupby, product
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import ndcg_score

from matcher.ranking.hybrid_matcher import HybridMatcher

ROOT = Path(__file__).parents[3]
GOLDEN_DIR = ROOT / "data" / "golden" / "v0-draft"
CANDIDATES_PATH = ROOT / "data" / "synthetic" / "candidates.jsonl"

RELEVANT_LABEL = 2  # "strong match" or better counts as a hit for Precision@5
# The specification's rule for saying that the hybrid matcher wins.
MIN_NDCG_GAIN = 0.03
MIN_JOBS_WON_SHARE = 7 / 8

# Everything a ranker may see. Labels, slices and trap types stay in this file.
CANDIDATE_FIELDS = ("candidate_id", "years_exp", "raw_skills", "resume_text")
JOB_FIELDS = ("job_id", "title", "required_skills", "preferred_skills")

Ranker = Callable[[dict, list[dict]], list[float]]


def precision_at_k(labels: list[int], scores: list[float], k: int = 5) -> float:
    """Share of the top k that is relevant. A tie across the cut counts in proportion."""
    hits, slots = 0.0, k
    ranked = sorted(zip(scores, labels), key=lambda pair: -pair[0])
    for _, group in groupby(ranked, key=lambda pair: pair[0]):
        tied = [label >= RELEVANT_LABEL for _, label in group]
        taken = min(slots, len(tied))
        hits += taken * sum(tied) / len(tied)
        slots -= taken
        if not slots:
            break
    return hits / k


def ndcg_at_k(labels: list[int], scores: list[float], k: int = 10) -> float:
    return float(ndcg_score([[2**label - 1 for label in labels]], [scores], k=k))


def keyword_overlap(job: dict, candidates: list[dict]) -> list[float]:
    """Share of the job's words (title and skills) that appear in the resume, as written."""
    wanted = _words(_job_text(job))
    return [len(wanted & _words(_resume(c))) / len(wanted) for c in candidates]


def tfidf_search(job: dict, candidates: list[dict]) -> list[float]:
    """TF-IDF cosine on the raw text with scikit-learn defaults."""
    vectors = TfidfVectorizer().fit_transform([_job_text(job), *map(_resume, candidates)])
    return (vectors[1:] @ vectors[0].T).toarray().ravel().tolist()


def hybrid_ranker() -> tuple[Ranker, str]:
    matcher = HybridMatcher(corpus=_read(CANDIDATES_PATH))
    # Rounding stops floating-point noise from breaking real ties.
    return (
        lambda job, candidates: [round(matcher.score(c, job).score, 6) for c in candidates],
        matcher.config.model_version,
    )


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", text.lower()))


def _job_text(job: dict) -> str:
    return " ".join([job["title"], *job["required_skills"], *job["preferred_skills"]])


def _resume(candidate: dict) -> str:
    return " ".join([*candidate["raw_skills"], candidate["resume_text"]])


def _read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def load_split(final_test: bool = False) -> list[tuple[dict, list[dict]]]:
    """Return ``(job, its pairs)``. The test split needs an explicit flag."""
    split = "test" if final_test else "dev"
    pairs = _read(GOLDEN_DIR / f"{split}.jsonl")
    jobs = [job for job in _read(GOLDEN_DIR / "jobs.jsonl") if job["split"] == split]
    return [(job, [p for p in pairs if p["job_id"] == job["job_id"]]) for job in jobs]


def run_ranker(ranker: Ranker, queries: list[tuple[dict, list[dict]]]) -> list[list[float]]:
    return [
        ranker(
            {field: job[field] for field in JOB_FIELDS},
            [{field: pair[field] for field in CANDIDATE_FIELDS} for pair in pairs],
        )
        for job, pairs in queries
    ]


def pairwise_accuracy(queries, all_scores, in_slice, slice_worse: bool = False):
    """How often the better resume of a pair scores higher, and the number of comparisons.

    ``in_slice`` picks the better resume, or the worse one when ``slice_worse`` is set.
    """
    points, total = 0.0, 0
    for (_, pairs), scores in zip(queries, all_scores):
        for (a, score_a), (b, score_b) in product(list(zip(pairs, scores)), repeat=2):
            if a["label"] > b["label"] and in_slice(b if slice_worse else a):
                points += 1.0 if score_a > score_b else 0.5 if score_a == score_b else 0.0
                total += 1
    return (points / total if total else float("nan")), total


def evaluate(final_test: bool = False) -> dict:
    queries = load_split(final_test)
    hybrid, model_version = hybrid_ranker()
    rankers: dict[str, Ranker] = {
        "Random order": lambda job, candidates: [0.0] * len(candidates),
        "Baseline: keyword overlap": keyword_overlap,
        "Baseline: TF-IDF search": tfidf_search,
        "Hybrid matcher": hybrid,
    }
    labels = [[pair["label"] for pair in pairs] for _, pairs in queries]
    report = {"model_version": model_version, "jobs": [job["title"] for job, _ in queries]}
    report["rankers"] = {}
    for name, ranker in rankers.items():
        scores = run_ranker(ranker, queries)
        ndcg = [ndcg_at_k(*pair) for pair in zip(labels, scores)]
        report["rankers"][name] = {
            "precision_at_5": float(np.mean([precision_at_k(*p) for p in zip(labels, scores)])),
            "ndcg_at_10": float(np.mean(ndcg)),
            "ndcg_per_job": ndcg,
            "slices": _slices(queries, scores),
        }
    return report


def _slices(queries, scores) -> dict[str, tuple[float, int]]:
    result = {}
    for field in ("experience_slice", "length_slice", "family"):
        for value in sorted({pair[field] for _, pairs in queries for pair in pairs}):
            result[f"{field.removesuffix('_slice')}: {value}"] = pairwise_accuracy(
                queries, scores, lambda pair: pair[field] == value
            )
    for value in ("same_title", "lookalike", "mentioned"):
        result[f"hard negative: {value}"] = pairwise_accuracy(
            queries, scores, lambda pair: pair["hard_negative_type"] == value, slice_worse=True
        )
    return result


def beats(challenger: dict, baseline: dict) -> bool:
    """Apply the specification's two conditions."""
    gains = np.subtract(challenger["ndcg_per_job"], baseline["ndcg_per_job"])
    return bool(gains.mean() >= MIN_NDCG_GAIN and (gains > 0).mean() >= MIN_JOBS_WON_SHARE)


def format_report(report: dict) -> str:
    rankers = report["rankers"]
    hybrid = rankers["Hybrid matcher"]
    lines = ["| Ranker | Precision@5 | NDCG@10 |", "| --- | --- | --- |"]
    for name, result in rankers.items():
        lines.append(f"| {name} | {result['precision_at_5']:.3f} | {result['ndcg_at_10']:.3f} |")

    lines += ["", "NDCG@10 per job", "", f"| Job | {' | '.join(rankers)} |"]
    lines.append("| --- " * (len(rankers) + 1) + "|")
    for index, title in enumerate(report["jobs"]):
        cells = " | ".join(f"{r['ndcg_per_job'][index]:.3f}" for r in rankers.values())
        lines.append(f"| {title} | {cells} |")

    lines += ["", "Pairwise accuracy per slice", ""]
    lines.append(f"| Slice | Comparisons | {' | '.join(rankers)} |")
    lines.append("| --- " * (len(rankers) + 2) + "|")
    for name, (_, total) in hybrid["slices"].items():
        cells = " | ".join(f"{r['slices'][name][0]:.3f}" for r in rankers.values())
        lines.append(f"| {name} | {total} | {cells} |")

    lines.append("")
    for name, result in rankers.items():
        if name.startswith("Baseline"):
            verdict = "beats" if beats(hybrid, result) else "does not beat"
            lines.append(f"Hybrid matcher {verdict} '{name}' under the specification's rule.")
    return "\n".join(lines)


def _log_test_run(report: dict) -> None:
    entry = {
        "run_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "commit": _commit(),
        "model_version": report["model_version"],
        "test_sha256": hashlib.sha256((GOLDEN_DIR / "test.jsonl").read_bytes()).hexdigest(),
        "scores": {
            name: {key: round(result[key], 4) for key in ("precision_at_5", "ndcg_at_10")}
            for name, result in report["rankers"].items()
        },
    }
    with (GOLDEN_DIR / "test_runs.jsonl").open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps(entry) + "\n")


def _commit() -> str:
    """Current commit, marked "-dirty" when tracked files have uncommitted changes."""
    command = ["git", "describe", "--always", "--dirty", "--abbrev=12", "--exclude=*"]
    return subprocess.run(
        command, cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare rankers on the golden set.")
    parser.add_argument(
        "--final-test", action="store_true", help="score the held-out test split and log the run"
    )
    args = parser.parse_args()
    report = evaluate(args.final_test)
    if args.final_test:
        _log_test_run(report)
    print(format_report(report))


if __name__ == "__main__":
    main()
