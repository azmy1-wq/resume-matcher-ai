"""Recompute the figures in MODEL_CARD.md that do not come from the evaluation or the benchmark.

    python scripts/model_card_metrics.py
    python scripts/model_card_metrics.py --psi-from matcher.log   # drift of the live scores

It compares both modes on the golden dev split and on the 1,200 synthetic applications, then
measures what is normal for the drift alerts. It never reads the held-out test split.
"""

import argparse
import re
from collections import Counter
from pathlib import Path

import numpy as np

from matcher.data_gen import generate
from matcher.ranking import HybridMatcher, evaluate
from matcher.safety import evaluate_fairness
from matcher.taxonomy import extract_skills

SEED = 42
SHUFFLES = 2_000
PSI_WINDOW = 500  # smaller windows look like drift by chance
REGIONS = {
    "Africa": ["Cairo", "Lagos", "Nairobi"],
    "Americas": ["New York", "São Paulo", "Toronto"],
    "Asia": ["Bengaluru", "Jakarta", "Kuala Lumpur", "Manila", "Singapore"],
    "Europe": ["Berlin", "London", "Warsaw"],
}
REGION_OF = {city: region for region, cities in REGIONS.items() for city in cities}


def psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index of ``actual`` scores, using deciles of ``expected``.

    Empty bins count as 0.0001 so that the logarithm exists.
    """
    edges = np.unique(np.quantile(expected, np.linspace(0, 1, bins + 1)))[1:-1]

    def shares(scores: np.ndarray) -> np.ndarray:
        counts = np.bincount(np.searchsorted(edges, scores, side="right"), minlength=len(edges) + 1)
        return np.maximum(counts / len(scores), 1e-4)

    a, e = shares(actual), shares(expected)
    return float(((a - e) * np.log(a / e)).sum())


def print_ranking(matchers: dict[str, HybridMatcher]) -> None:
    queries = evaluate.load_split()
    labels = [[pair["label"] for pair in pairs] for _, pairs in queries]
    print("\n## Golden dev split\n\n| Mode | NDCG@10 | Precision@5 |\n| --- | --- | --- |")
    for mode, matcher in matchers.items():
        scores = evaluate.run_ranker(
            lambda job, people: [round(matcher.score(p, job).score, 6) for p in people], queries
        )
        ndcg = np.mean([evaluate.ndcg_at_k(*pair) for pair in zip(labels, scores)])
        precision = np.mean([evaluate.precision_at_k(*pair) for pair in zip(labels, scores)])
        print(f"| {mode} | {ndcg:.3f} | {precision:.3f} |")


def print_fairness(scores: dict[str, np.ndarray], applicants: list[dict]) -> None:
    regions = [REGION_OF[person["city"]] for person in applicants]
    print(f"\n## Four-fifths by region\n\nApplications: {dict(Counter(regions))}\n")
    print("| Mode | Shortlist at | Rates | impact_ratio | Passes |\n| --- | --- | --- | --- | --- |")
    for mode, values in scores.items():
        for threshold in (55, 60, 65):
            rows = [{"group": g, "score": s} for g, s in zip(regions, values)]
            report = evaluate_fairness(rows, threshold)
            rates = ", ".join(f"{g} {rate:.1%}" for g, rate in report["selection_rates"].items())
            verdict = "yes" if report["passes_four_fifths"] else "no"
            print(f"| {mode} | {threshold} | {rates} | {report['impact_ratio']:.3f} | {verdict} |")

    # City is random and unused, so any gap should be luck. Moving whole people between regions
    # shows how often luck alone gives a ratio this low.
    rng = np.random.default_rng(SEED)
    ids = np.array([int(person["candidate_id"][1:]) - 1 for person in applicants])
    names = list(REGIONS)
    people = np.array([names.index(REGION_OF[p["city"]]) for p in generate(SEED)["candidates"]])
    for threshold in (55, 65):
        passed = scores["hybrid"] >= threshold

        def ratio(groups: np.ndarray) -> float:
            # Rounded like evaluate_fairness, so that both give the same ratio.
            rates = [round(passed[groups[ids] == group].mean(), 3) for group in range(len(names))]
            return round(min(rates) / max(rates), 3)

        real = ratio(people)
        luck = np.array([ratio(rng.permutation(people)) for _ in range(SHUFFLES)])
        print(
            f"\nAt {threshold}: ratio {real:.3f}. Shuffled regions: {(luck <= real).mean():.0%} are "
            f"this low or lower, {(luck < 0.8).mean():.0%} fail the 0.80 line."
        )


def print_slices(scores: dict[str, np.ndarray], applicants: list[dict], jobs: list[dict]) -> None:
    fresh = np.array([person["years_exp"] == 0 for person in applicants])
    junior = np.array([job["title"].startswith("Junior") for job in jobs])
    values = scores["hybrid"]
    print("\n## Share of applications scoring at least 55 (hybrid)\n")
    for name, mask in {
        "fresh graduates": fresh,
        "experienced": ~fresh,
        "fresh graduates, junior jobs": fresh & junior,
        "experienced, junior jobs": ~fresh & junior,
    }.items():
        print(f"- {name}: {(values[mask] >= 55).mean():.1%} of {mask.sum()}")

    data = generate(SEED)
    matcher = HybridMatcher(corpus=data["candidates"])
    job = {"title": "Junior AI Engineer", "preferred_skills": []}
    person = {"raw_skills": [], "years_exp": 1, "resume_text": "Python, SQL and LangGraph projects."}
    for required in (["Python", "SQL"], ["Python", "SQL", "LangGraph"]):
        result = matcher.score(person, job | {"required_skills": required})
        print(f"- requires {required}: {result.score:.1f}, missing {result.missing_required}")


def print_drift(scores: dict[str, np.ndarray], applicants: list[dict], jobs: list[dict]) -> None:
    rng = np.random.default_rng(SEED)
    base = scores["hybrid"]
    print("\n## Drift baselines\n")
    for size in (100, 200, 500, 1_000):
        noise = [psi(base, rng.choice(base, size)) for _ in range(SHUFFLES)]
        print(
            f"- PSI without any drift, {size} scores: 95% below {np.quantile(noise, 0.95):.3f}, "
            f"above 0.20 in {np.mean(np.array(noise) > 0.20):.1%} of windows"
        )
    fresh = np.array([person["years_exp"] == 0 for person in applicants])
    mixed = np.concatenate([base[~fresh], rng.choice(base[fresh], (~fresh).sum())])
    print(f"- PSI if half of the applicants were fresh graduates: {psi(base, mixed):.3f}")
    print(f"- PSI of deterministic_only against hybrid: {psi(base, scores['deterministic_only']):.3f}")

    listings = {
        "synthetic jobs": generate(SEED)["jobs"],
        "golden jobs": evaluate._read(evaluate.GOLDEN_DIR / "jobs.jsonl"),
    }
    for name, rows in listings.items():
        skills = [s for job in rows for s in job["required_skills"] + job["preferred_skills"]]
        unknown = sum(not extract_skills(skill)["canonical_skills"] for skill in skills)
        print(f"- unknown_skill_rate, {name}: {unknown}/{len(skills)} = {unknown / len(skills):.1%}")


def print_mode_gap(scores: dict[str, np.ndarray]) -> None:
    hybrid, safe = scores["hybrid"], scores["deterministic_only"]
    gap = safe - hybrid
    print("\n## What changes in deterministic_only\n")
    print(f"- score change: mean {gap.mean():+.1f}, from {gap.min():+.1f} to {gap.max():+.1f}")
    print(f"- shortlisted at 55: {(hybrid >= 55).sum()} becomes {(safe >= 55).sum()}")
    print(f"- applications that change side at 55: {((hybrid >= 55) != (safe >= 55)).sum()}")


def live_scores(log: Path) -> np.ndarray:
    """The last ``PSI_WINDOW`` scores in the server log."""
    found = re.findall(r"\breq_[0-9a-f]{6} score=([\d.]+)", log.read_text(encoding="utf-8"))
    if len(found) < PSI_WINDOW:
        raise SystemExit(f"{len(found)} scores in {log}, need {PSI_WINDOW} for a reliable PSI")
    return np.array(found[-PSI_WINDOW:], dtype=float)


def main() -> None:
    parser = argparse.ArgumentParser(description="Recompute the figures in MODEL_CARD.md.")
    parser.add_argument("--psi-from", type=Path, metavar="LOG", help="only print the PSI of a log")
    log = parser.parse_args().psi_from

    data = generate(SEED)
    matchers = {
        "hybrid": HybridMatcher(corpus=data["candidates"]),
        "deterministic_only": HybridMatcher(corpus=(), mode="deterministic_only"),
    }
    people = {person["candidate_id"]: person for person in data["candidates"]}
    postings = {job["job_id"]: job for job in data["jobs"]}
    applicants = [people[row["candidate_id"]] for row in data["outcomes"]]
    jobs = [postings[row["job_id"]] for row in data["outcomes"]]
    scores = {
        mode: np.array([matcher.score(p, j).score for p, j in zip(applicants, jobs)])
        for mode, matcher in matchers.items()
    }
    if log:
        print(f"PSI of the last {PSI_WINDOW} scores: {psi(scores['hybrid'], live_scores(log)):.3f}")
        return
    print(f"Model: {matchers['hybrid'].config.model_version}")
    print_ranking(matchers)
    print_fairness(scores, applicants)
    print_slices(scores, applicants, jobs)
    print_drift(scores, applicants, jobs)
    print_mode_gap(scores)


if __name__ == "__main__":
    main()
