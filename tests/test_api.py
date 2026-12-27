import json
import re

import pytest
from fastapi.testclient import TestClient

from matcher.api.app import app
from matcher.api.schemas import MAX_RESUME_BYTES, MAX_SKILLS
from matcher.ranking import HybridMatcher, load_config

URL = "/api/v1/match"
VALID = {
    "candidate_resume": "BSCS grad skilled in Python, SQL, FastAPI, Git...",
    "candidate_years_exp": 1.5,
    "job_title": "Junior AI Engineer",
    "required_skills": ["python", "fastapi", "sql", "docker"],
    "preferred_skills": ["pytest", "redis"],
}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as client:  # "with" runs the lifespan
        yield client


def post_invalid(client, body, field):
    """Check for a 422 that blames ``field``, and return the raw text."""
    response = client.post(URL, json=body)
    assert response.status_code == 422, response.text
    assert field in [part for error in response.json()["detail"] for part in error["loc"]]
    return response.text


def test_healthz(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "mode": "hybrid",
        "model_version": load_config().model_version,
    }


def test_match_follows_the_contract(client):
    response = client.post(URL, json=VALID)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "score",
        "matched_required",
        "missing_required",
        "review_flags",
        "model_version",
        "latency_ms",
        "request_id",
    }
    assert body["matched_required"] == ["fastapi", "python", "sql"]
    assert body["missing_required"] == ["docker"]
    assert body["model_version"] == load_config().model_version
    assert body["latency_ms"] >= 0
    assert re.fullmatch(r"req_[0-9a-f]{6}", body["request_id"])
    # 3 of 4 required skills, no preferred one and full experience, plus some similarity.
    assert 55 * 3 / 4 + 10 < body["score"] < 55 * 3 / 4 + 10 + 15


def test_a_better_resume_scores_higher(client):
    better = VALID | {"candidate_resume": "Python, SQL, FastAPI, Git, Docker, pytest and Redis"}
    scores = [client.post(URL, json=body).json()["score"] for body in (VALID, better)]
    assert scores[0] < scores[1]


def test_aliases_are_normalized(client):
    body = VALID | {"candidate_resume": "NodeJS and K8s", "required_skills": ["Node.js", "kube"]}
    assert client.post(URL, json=body).json()["matched_required"] == ["kubernetes", "nodejs"]


def test_preferred_skills_are_optional(client):
    body = {key: value for key, value in VALID.items() if key != "preferred_skills"}
    assert client.post(URL, json=body).status_code == 200


def test_request_ids_differ(client):
    ids = {client.post(URL, json=VALID).json()["request_id"] for _ in range(5)}
    assert len(ids) == 5


def test_matcher_is_built_once_at_startup(monkeypatch):
    builds = []
    original = HybridMatcher.__init__

    def counting_init(self, *args, **kwargs):
        builds.append(self)
        original(self, *args, **kwargs)

    monkeypatch.setattr(HybridMatcher, "__init__", counting_init)
    with TestClient(app) as client:
        assert len(builds) == 1
        for _ in range(3):
            assert client.post(URL, json=VALID).status_code == 200
        client.get("/healthz")
    assert len(builds) == 1


@pytest.mark.parametrize(
    "field", ["candidate_resume", "candidate_years_exp", "job_title", "required_skills"]
)
def test_missing_field_is_rejected(client, field):
    post_invalid(client, {k: v for k, v in VALID.items() if k != field}, field)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("candidate_resume", ""),
        ("candidate_resume", "   "),
        ("candidate_resume", None),
        ("candidate_years_exp", -1),
        ("candidate_years_exp", 61),
        ("candidate_years_exp", "1.5"),  # strict: no conversion from text
        ("candidate_years_exp", True),
        ("job_title", " "),
        ("job_title", "x" * 201),
        ("required_skills", []),
        ("required_skills", "python"),
        ("required_skills", ["python", " "]),
        ("required_skills", ["python", 3]),
        ("preferred_skills", ["x" * 101]),
        ("unknown_field", 1),
    ],
)
def test_invalid_value_is_rejected(client, field, value):
    post_invalid(client, VALID | {field: value}, field)


@pytest.mark.parametrize("number", ["NaN", "Infinity", "1e999"])
def test_non_finite_years_are_rejected(client, number):
    content = json.dumps(VALID).replace("1.5", number)
    response = client.post(URL, content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 422


@pytest.mark.parametrize("content", ["", "{not json", "[]", '{"candidate_resume": "\\ud800"}'])
def test_malformed_body_is_rejected(client, content):
    response = client.post(URL, content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 422


def test_resume_size_limit(client):
    resume = "python ".ljust(MAX_RESUME_BYTES, "x")
    assert client.post(URL, json=VALID | {"candidate_resume": resume}).status_code == 200
    error = post_invalid(client, VALID | {"candidate_resume": resume + "x"}, "candidate_resume")
    assert len(error) < 1_000  # the resume is not echoed back


def test_resume_limit_counts_bytes_not_characters(client):
    resume = "é" * (MAX_RESUME_BYTES // 2 + 1)
    post_invalid(client, VALID | {"candidate_resume": resume}, "candidate_resume")


def test_padding_counts_towards_the_resume_limit(client):
    resume = "python" + " " * MAX_RESUME_BYTES
    post_invalid(client, VALID | {"candidate_resume": resume}, "candidate_resume")


@pytest.mark.parametrize("field", ["required_skills", "preferred_skills"])
def test_too_many_skills_in_one_list(client, field):
    post_invalid(client, VALID | {field: ["python"] * (MAX_SKILLS + 1)}, field)


def test_skill_limit_counts_both_lists(client):
    body = VALID | {"required_skills": ["python"] * 60, "preferred_skills": ["sql"] * 40}
    assert client.post(URL, json=body).status_code == 200
    body["preferred_skills"] = ["sql"] * 41
    response = client.post(URL, json=body)
    assert response.status_code == 422
    assert "100 skills in total" in response.json()["detail"][0]["msg"]


def test_openapi_documents_both_routes(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/healthz", URL} <= set(paths)
    assert {"200", "422"} <= set(paths[URL]["post"]["responses"])
    assert client.get("/docs").status_code == 200
