"""The emergency switch must work when the ML and LLM layers do not."""

import json
import logging
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from matcher.api import app as api
from matcher.data_gen import generate
from matcher.mode import current_mode
from matcher.ranking import HybridMatcher, load_config
from matcher.safety import generate_feedback

DATA = generate(seed=42)
SAFE = HybridMatcher(corpus=(), mode="deterministic_only")
BODY = {
    "candidate_resume": "BSCS grad skilled in Python, SQL, FastAPI, Git...",
    "candidate_years_exp": 1.5,
    "job_title": "Junior AI Engineer",
    "required_skills": ["python", "fastapi", "sql", "docker"],
    "preferred_skills": ["pytest", "redis"],
}


@pytest.mark.parametrize(
    ("value", "mode"),
    [
        (None, "hybrid"),
        ("", "hybrid"),
        (" Hybrid ", "hybrid"),
        ("deterministic_only", "deterministic_only"),
        ("DETERMINISTIC_ONLY\n", "deterministic_only"),
        ("determinstic-only", "deterministic_only"),  # a typo still gets the safe mode
    ],
)
def test_mode_is_read_from_the_environment(monkeypatch, value, mode):
    if value is None:
        monkeypatch.delenv("MATCHER_MODE", raising=False)
    else:
        monkeypatch.setenv("MATCHER_MODE", value)
    assert current_mode() == mode


def test_api_reports_and_uses_the_safe_mode(monkeypatch):
    monkeypatch.setenv("MATCHER_MODE", "deterministic_only")
    monkeypatch.setattr(api, "CORPUS_PATH", "missing file")  # must not be read
    version = load_config().model_version.replace("hybrid", "deterministic")
    with TestClient(api.app) as client:
        health = client.get("/healthz").json()
        body = client.post("/api/v1/match", json=BODY).json()
    assert health == {"status": "ok", "mode": "deterministic_only", "model_version": version}
    assert body["model_version"] == version
    assert body["matched_required"] == ["fastapi", "python", "sql"]
    assert body["missing_required"] == ["docker"]
    # 3 of 4 required skills, no preferred one and full experience: (55 * 3/4 + 10) / 0.85
    assert body["score"] == 60.3


def test_safe_mode_starts_without_scikit_learn():
    script = f"""
import sys
sys.modules["sklearn"] = None  # any import of it now fails
from fastapi.testclient import TestClient
from matcher.api.app import app
with TestClient(app) as client:
    print(client.post("/api/v1/match", json={BODY!r}).text)
"""

    def start(mode):
        return subprocess.run(
            [sys.executable, "-c", script], env={"MATCHER_MODE": mode}, capture_output=True, text=True
        )

    safe = start("deterministic_only")
    assert safe.returncode == 0, safe.stderr
    assert json.loads(safe.stdout)["score"] == 60.3
    assert start("hybrid").returncode != 0  # so the check above proves something


def test_safe_mode_explains_skills_the_same_way():
    hybrid = HybridMatcher(corpus=DATA["candidates"])
    for person in DATA["candidates"][:100]:
        for job in DATA["jobs"][:10]:
            a, b = hybrid.score(person, job), SAFE.score(person, job)
            assert (a.matched_required, a.missing_required) == (b.matched_required, b.missing_required)
            assert b.breakdown["text_similarity"] == 0
            assert 0 <= b.score <= 100


def test_safe_mode_keeps_the_full_range():
    job = {"title": "Senior Dev", "required_skills": ["Python"], "preferred_skills": ["Git"]}
    best = {"raw_skills": ["Python", "Git"], "years_exp": 6, "resume_text": ""}
    assert SAFE.score(best, job).score == pytest.approx(100)
    assert SAFE.score(best | {"raw_skills": []}, job).score == 0


def test_safe_mode_never_calls_an_llm(monkeypatch):
    monkeypatch.setenv("MATCHER_MODE", "deterministic_only")
    monkeypatch.setenv("LLM_API_KEY", "test-key")

    def llm(system, user):
        pytest.fail("the LLM was called")

    match = SAFE.score(DATA["candidates"][0], DATA["jobs"][0])
    result = generate_feedback("Python developer", "Junior Dev", match, llm=llm)
    assert (result.source, result.fallback_reason) == ("offline", "deterministic_mode")


def test_log_line_counts_unknown_job_skills(caplog):
    body = BODY | {"required_skills": ["python", "Zig", "LangGraph"], "preferred_skills": ["redis"]}
    with TestClient(api.app) as client, caplog.at_level(logging.INFO, logger="uvicorn.error"):
        client.post("/api/v1/match", json=body)
    assert "unknown_job_skills=2/4" in caplog.text
    assert "LangGraph" not in caplog.text
