"""Score a candidate against a job from 0 to 100, and show where the points come from.

The score adds four components, each between 0 and 1, using the weights in
``config/hybrid_matcher.json``. A candidate who covers too few mandatory skills is capped.

A resume without a single recognized skill scores 0: years of experience, or a job that lists no
preferred skills, are not evidence of a match on their own.

Only skills and years of experience are used. The text similarity compares the skills found
in the texts, never the raw resume, because most resumes name a city.

In ``deterministic_only`` mode the TF-IDF similarity is off and scikit-learn is not even imported.
The other three components keep their proportions and are scaled up to 100 points.
"""

import dataclasses
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from matcher.mode import Mode
from matcher.ranking.mentions import drop_unclaimed
from matcher.taxonomy import extract_skills
from matcher.taxonomy.normalizer import load_taxonomy

CONFIG_PATH = Path(__file__).parents[3] / "config" / "hybrid_matcher.json"
COMPONENTS = ("mandatory_skills", "preferred_skills", "text_similarity", "experience")


@dataclass(frozen=True)
class MatcherConfig:
    model_version: str
    weights: Mapping[str, float]
    cap_min_coverage: float
    cap_max_score: float
    sublinear_tf: bool
    level_min_years: Mapping[str, float]

    def __post_init__(self) -> None:
        if set(self.weights) != set(COMPONENTS):
            raise ValueError(f"weights must be exactly {COMPONENTS}, got {tuple(self.weights)}")
        if any(weight < 0 for weight in self.weights.values()):
            raise ValueError("weights cannot be negative")
        if not math.isclose(sum(self.weights.values()), 1.0):
            raise ValueError(f"weights must add up to 1, got {sum(self.weights.values())}")
        if not 0 <= self.cap_min_coverage <= 1:
            raise ValueError("mandatory_cap.min_coverage must be between 0 and 1")
        if not 0 <= self.cap_max_score <= 100:
            raise ValueError("mandatory_cap.max_score must be between 0 and 100")


def load_config(path: Path = CONFIG_PATH) -> MatcherConfig:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return MatcherConfig(
        model_version=raw["model_version"],
        weights=raw["weights"],
        cap_min_coverage=raw["mandatory_cap"]["min_coverage"],
        cap_max_score=raw["mandatory_cap"]["max_score"],
        sublinear_tf=raw["tfidf"]["sublinear_tf"],
        level_min_years=raw["level_min_years"],
    )


def deterministic_config(config: MatcherConfig) -> MatcherConfig:
    """Drop the text similarity and share its weight between the other components."""
    kept = 1 - config.weights["text_similarity"]
    weights = {name: weight / kept for name, weight in config.weights.items()}
    return dataclasses.replace(
        config,
        model_version=config.model_version.replace("hybrid", "deterministic"),
        weights=weights | {"text_similarity": 0.0},
    )


@dataclass(frozen=True)
class MatchResult:
    """``breakdown`` maps each component to its points; they add up to ``uncapped_score``."""

    score: float
    uncapped_score: float
    cap_applied: bool
    matched_required: list[str]
    missing_required: list[str]
    matched_preferred: list[str]
    missing_preferred: list[str]
    breakdown: dict[str, float]
    model_version: str


class HybridMatcher:
    """Rank candidates for a job.

    ``corpus`` is a set of candidates used only to learn how common each skill is, so that
    sharing a rare skill raises the text similarity more than sharing a common one. It is not
    read in ``deterministic_only`` mode.
    """

    def __init__(
        self,
        corpus: Iterable[Mapping],
        config: MatcherConfig | None = None,
        mode: Mode = "hybrid",
    ) -> None:
        self.config = config or load_config()
        self.mode = mode
        self._vectorizer = None
        if mode == "deterministic_only":
            self.config = deterministic_config(self.config)
            return

        # Imported here so that a broken scikit-learn cannot stop deterministic_only mode.
        from sklearn.feature_extraction.text import TfidfVectorizer

        self._vectorizer = TfidfVectorizer(
            analyzer=sorted,  # documents are already sets of skill IDs
            vocabulary=sorted(set(load_taxonomy().values())),
            sublinear_tf=self.config.sublinear_tf,
        ).fit([_candidate_skills(candidate) for candidate in corpus])

    def score(self, candidate: Mapping, job: Mapping) -> MatchResult:
        skills = _candidate_skills(candidate)
        required = _canonical(job["required_skills"])
        preferred = _canonical(job["preferred_skills"])
        if not required:
            raise ValueError(f"job {job.get('job_id')} has no required skills")

        mandatory_coverage = _coverage(required, skills)
        values = {
            "mandatory_skills": mandatory_coverage,
            "preferred_skills": _coverage(preferred, skills),
            "text_similarity": self._similarity(skills, required | preferred),
            "experience": self._experience(candidate["years_exp"], job["title"]),
        }
        if not skills:
            values = dict.fromkeys(COMPONENTS, 0.0)
        breakdown = {name: 100 * self.config.weights[name] * values[name] for name in COMPONENTS}
        uncapped = min(100.0, sum(breakdown.values()))  # rounding can land just above 100
        capped = mandatory_coverage < self.config.cap_min_coverage
        score = min(uncapped, self.config.cap_max_score) if capped else uncapped
        return MatchResult(
            score=score,
            uncapped_score=uncapped,
            cap_applied=score < uncapped,
            matched_required=sorted(required & skills),
            missing_required=sorted(required - skills),
            matched_preferred=sorted(preferred & skills),
            missing_preferred=sorted(preferred - skills),
            breakdown=breakdown,
            model_version=self.config.model_version,
        )

    def _similarity(self, candidate_skills: set[str], job_skills: set[str]) -> float:
        if self._vectorizer is None:
            return 0.0
        vectors = self._vectorizer.transform([candidate_skills, job_skills])
        cosine = (vectors[0] @ vectors[1].T).sum()  # rows already have length 1
        return min(1.0, float(cosine))

    def _experience(self, years: float, title: str) -> float:
        """Years as a share of the job level's minimum. Extra years earn nothing more."""
        level = title.split()[0].lower() if title.strip() else ""
        minimum = self.config.level_min_years.get(level, 0)
        if minimum <= 0:
            return 1.0
        return min(1.0, max(0.0, years / minimum))


def _canonical(skills: Iterable[str]) -> set[str]:
    """Map a skill list to IDs. An unknown skill is kept as written, so it still counts."""
    ids: set[str] = set()
    for skill in skills:
        if skill.strip():
            ids.update(extract_skills(skill)["canonical_skills"] or [skill.strip().lower()])
    return ids


def _candidate_skills(candidate: Mapping) -> set[str]:
    listed = _canonical(candidate["raw_skills"])
    claimed = drop_unclaimed(candidate["resume_text"])
    return listed | set(extract_skills(claimed)["canonical_skills"])


def _coverage(wanted: set[str], skills: set[str]) -> float:
    """Share of wanted skills present. A job that asks for nothing is fully covered."""
    return len(wanted & skills) / len(wanted) if wanted else 1.0
