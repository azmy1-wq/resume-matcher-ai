import dataclasses
import json

import pytest

from matcher.data_gen import LEVEL_MIN_YEARS, generate
from matcher.ranking import HybridMatcher, load_config
from matcher.ranking.hybrid_matcher import COMPONENTS, CONFIG_PATH

DATA = generate(seed=42)
MATCHER = HybridMatcher(corpus=DATA["candidates"])

JOB = {
    "job_id": "T1",
    "title": "Senior Backend Engineer",
    "required_skills": ["Python", "FastAPI", "SQL"],
    "preferred_skills": ["Docker", "Git"],
}


def candidate(*skills, years=6, text=""):
    return {"raw_skills": list(skills), "years_exp": years, "resume_text": text}


def test_config_holds_the_agreed_weights_and_cap():
    config = load_config()
    assert config.weights == {
        "mandatory_skills": 0.55,
        "preferred_skills": 0.20,
        "text_similarity": 0.15,
        "experience": 0.10,
    }
    assert (config.cap_min_coverage, config.cap_max_score) == (0.50, 55.0)


def test_config_levels_match_the_data_generator():
    assert load_config().level_min_years == {k.lower(): v for k, v in LEVEL_MIN_YEARS.items()}


@pytest.mark.parametrize(
    "weights",
    [
        {"mandatory_skills": 0.9, "preferred_skills": 0.2, "text_similarity": 0.1, "experience": 0.1},
        {"mandatory_skills": 1.2, "preferred_skills": -0.2, "text_similarity": 0, "experience": 0},
        {"mandatory_skills": 1.0},
    ],
)
def test_bad_weights_are_rejected(tmp_path, weights):
    raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    path = tmp_path / "config.json"
    path.write_text(json.dumps({**raw, "weights": weights}), encoding="utf-8")
    with pytest.raises(ValueError, match="weights"):
        load_config(path)


def test_perfect_candidate_scores_100():
    result = MATCHER.score(candidate("Python", "FastAPI", "SQL", "Docker", "Git"), JOB)
    assert result.score == pytest.approx(100.0)
    assert result.score <= 100.0
    assert result.missing_required == []


def test_empty_candidate_scores_0():
    result = MATCHER.score(candidate(years=0), JOB)
    assert result.score == 0.0
    assert result.missing_required == ["fastapi", "python", "sql"]


def test_partial_match_adds_up_by_hand():
    result = MATCHER.score(candidate("python3", "Structured Query Language", "GIT", years=3), JOB)
    assert result.matched_required == ["python", "sql"]
    assert result.missing_required == ["fastapi"]
    assert result.matched_preferred == ["git"]
    assert result.missing_preferred == ["docker"]
    assert result.breakdown["mandatory_skills"] == pytest.approx(55 * 2 / 3)
    assert result.breakdown["preferred_skills"] == pytest.approx(20 / 2)
    assert result.breakdown["experience"] == pytest.approx(10 * 3 / 6)
    assert 0 < result.breakdown["text_similarity"] < 15
    assert result.score == pytest.approx(sum(result.breakdown.values()))


# With the shipped weights, a candidate below half coverage can pass 55 only with nearly
# everything else right, so these jobs are built to reach the cap.
CAP_JOB = {**JOB, "required_skills": ["Python", "SQL", "Go", "Java", "Scala"]}


def test_cap_applies_below_half_of_the_mandatory_skills():
    result = MATCHER.score(candidate("Python", "SQL", "Docker", "Git"), CAP_JOB)  # 2 of 5
    assert result.uncapped_score > 55.0
    assert result.score == 55.0
    assert result.cap_applied
    assert sum(result.breakdown.values()) == pytest.approx(result.uncapped_score)


def test_cap_does_not_apply_at_exactly_half():
    job = {**JOB, "required_skills": ["Python", "SQL", "Go", "Java"]}
    result = MATCHER.score(candidate("Python", "SQL", "Docker", "Git"), job)  # 2 of 4
    assert result.score == result.uncapped_score > 55.0
    assert not result.cap_applied


def test_cap_never_raises_a_low_score():
    result = MATCHER.score(candidate("Python", years=0), CAP_JOB)  # 1 of 5
    assert result.score == result.uncapped_score < 55.0
    assert not result.cap_applied


def test_cap_values_come_from_the_config():
    config = dataclasses.replace(load_config(), cap_max_score=30.0)
    matcher = HybridMatcher(corpus=DATA["candidates"], config=config)
    assert matcher.score(candidate("Python", "SQL", "Docker", "Git"), CAP_JOB).score == 30.0


def test_bounds_hold_for_every_synthetic_pair():
    weights = MATCHER.config.weights
    for person in DATA["candidates"][:100]:
        for job in DATA["jobs"]:
            result = MATCHER.score(person, job)
            assert 0.0 <= result.score <= 100.0
            assert set(result.breakdown) == set(COMPONENTS)
            for name, points in result.breakdown.items():
                assert 0.0 <= points <= 100 * weights[name] + 1e-9
            required = len(result.matched_required) + len(result.missing_required)
            if len(result.matched_required) / required < 0.5:
                assert result.score <= 55.0


def test_same_input_gives_the_same_result():
    again = HybridMatcher(corpus=generate(seed=42)["candidates"])
    for person, job in zip(DATA["candidates"], DATA["jobs"]):
        assert MATCHER.score(person, job) == again.score(person, job)


def test_repeating_buzzwords_does_not_help():
    once = MATCHER.score(candidate("Docker", text="Docker."), JOB)
    many = MATCHER.score(candidate("Docker", text="Docker docker Docker! " * 50), JOB)
    assert once == many


def test_city_does_not_change_the_score():
    person = next(c for c in DATA["candidates"] if c["resume_text"].count(c["city"]))
    moved = {
        **person,
        "city": "Atlantis",
        "resume_text": person["resume_text"].replace(person["city"], "Atlantis"),
    }
    for job in DATA["jobs"]:
        assert MATCHER.score(person, job) == MATCHER.score(moved, job)


def test_years_above_the_minimum_add_nothing():
    assert MATCHER.score(candidate("SQL", years=6), JOB) == MATCHER.score(
        candidate("SQL", years=30), JOB
    )


def test_job_without_a_known_level_gives_full_experience_points():
    result = MATCHER.score(candidate("SQL", years=0), {**JOB, "title": "Backend Engineer"})
    assert result.breakdown["experience"] == pytest.approx(10.0)


def test_unknown_required_skill_is_kept_and_reported():
    job = {**JOB, "required_skills": ["Python", "COBOL"]}
    assert MATCHER.score(candidate("Python"), job).missing_required == ["cobol"]
    assert MATCHER.score(candidate("Python", "cobol "), job).missing_required == []


def test_job_without_required_skills_is_an_error():
    with pytest.raises(ValueError, match="no required skills"):
        MATCHER.score(candidate("Python"), {**JOB, "required_skills": []})
