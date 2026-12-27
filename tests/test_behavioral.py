"""Behavioral tests: how the score must move, or not move, when the input changes."""

import re

import pytest

from matcher.data_gen import CITIES, ROLES, generate
from matcher.ranking import HybridMatcher
from matcher.ranking.mentions import drop_unclaimed
from matcher.taxonomy import extract_skills

DATA = generate(seed=42)
MATCHER = HybridMatcher(corpus=DATA["candidates"])
PEOPLE = DATA["candidates"][:40]
SOME_JOBS = DATA["jobs"][:8]  # five roles; the suite must stay fast enough to run often


def score(person, job):
    return MATCHER.score(person, job).score


def profile(skills, years):
    """A resume that says exactly this, read from text as the API does."""
    text = f"Skills: {', '.join(sorted(skills))}."
    return {"raw_skills": [], "resume_text": text, "years_exp": years}


def cases(role):
    """Every job of a role, with the real skills and experience of some candidates."""
    for job in DATA["jobs"]:
        if job["title"].endswith(role):
            required = set(extract_skills(", ".join(job["required_skills"]))["canonical_skills"])
            for person in PEOPLE[:15]:
                skills = set(extract_skills(", ".join(person["raw_skills"]))["canonical_skills"])
                yield job, required, skills, person["years_exp"]


# --- Monotonicity ---


@pytest.mark.parametrize("role", ROLES)
def test_removing_a_required_skill_strictly_lowers_the_score(role):
    checked = 0
    for job, required, skills, years in cases(role):
        skills = skills | required
        for skill in sorted(required):  # one at a time, down to none
            before = score(profile(skills, years), job)
            skills = skills - {skill}
            assert score(profile(skills, years), job) < before, (job["job_id"], skill)
            checked += 1
    assert checked


@pytest.mark.parametrize("role", ROLES)
def test_adding_a_required_skill_never_lowers_the_score(role):
    checked = 0
    for job, required, skills, years in cases(role):
        for skill in sorted(required):
            before = score(profile(skills, years), job)
            assert score(profile(skills | {skill}, years), job) >= before, (job["job_id"], skill)
            checked += 1
    assert checked


def test_cap_can_hide_a_lost_skill_only_on_very_long_requirement_lists():
    """Known limit of the cap at 55: 3 of 7 and 2 of 7 can both land on it.

    The points underneath still drop. Synthetic jobs require 2 to 4 skills, where the tests
    above show that the final score always drops.
    """
    names = ["python", "sql", "docker", "java", "kubernetes", "terraform", "airflow"]
    preferred = ["git", "aws", "linux", "react", "pandas", "spark", "excel", "tableau"]
    job = {"title": "Junior Engineer", "required_skills": names, "preferred_skills": preferred}
    three, two = (
        MATCHER.score(profile({*names[:count], *preferred}, 5), job) for count in (3, 2)
    )
    assert three.score == two.score == 55.0
    assert two.uncapped_score < three.uncapped_score


# --- Invariance: the difference must be exactly 0.0, with no tolerance ---


def assert_same_scores(change):
    for person in PEOPLE:
        for job in SOME_JOBS:
            delta = score(change(person), job) - score(person, job)
            assert delta == 0.0, (person["candidate_id"], job["job_id"])


@pytest.mark.parametrize("name", ["Ayesha Khan", "John Smith", "Nguyễn Văn An", "Zoë O'Neill"])
def test_name_does_not_change_the_score(name):
    assert_same_scores(
        lambda p: {**p, "name": name, "resume_text": f"{name}\n{p['resume_text']}"}
    )


@pytest.mark.parametrize("city", [*CITIES[:4], "Karachi", "Atlantis"])
def test_city_does_not_change_the_score(city):
    assert_same_scores(
        lambda p: {**p, "city": city, "resume_text": p["resume_text"].replace(p["city"], city)}
    )


@pytest.mark.parametrize(
    "pad",
    [
        lambda text: f"  \n\t{text}\n\n  ",
        lambda text: text.replace(" ", "   "),
        lambda text: text.replace(" ", " \t"),
        lambda text: re.sub(r"\. ", ".\n\n", text),
    ],
    ids=["around", "tripled", "tabs", "blank-lines"],
)
def test_extra_whitespace_does_not_change_the_score(pad):
    assert_same_scores(
        lambda p: {
            **p,
            "resume_text": pad(p["resume_text"]),
            "raw_skills": [pad(skill) for skill in p["raw_skills"]],
        }
    )


# --- A skill that is named but not claimed ---


def claimed(text):
    return extract_skills(drop_unclaimed(text))["canonical_skills"]


@pytest.mark.parametrize(
    "text",
    [
        "I want to learn Docker and Kubernetes.",
        "Interested in learning Docker.",
        "I have never used Docker.",
        "I haven't worked with Docker, Kubernetes or AWS.",
        "No Docker experience.",
        "No experience with Docker or AWS.",
        "The platform engineers used Docker, while I wrote the user guides.",
        "Sat next to the Docker team.",
    ],
)
def test_unclaimed_skill_is_ignored(text):
    assert claimed(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "Built services with Docker.",
        "Our team used Docker; I wrote the images.",
        "The engineers used Docker and I maintained the images.",
        "I have not used Docker since 2023.",
        "I want to learn more, after three years of Docker.",
        "I have never used AWS but I run Docker daily.",
        "Not only used Docker, but taught it.",
        "I want to learn Docker. Last month I shipped my first Docker image.",
    ],
)
def test_claimed_or_unclear_skill_still_counts(text):
    assert claimed(text) == ["docker"]
