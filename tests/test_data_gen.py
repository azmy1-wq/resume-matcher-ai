import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from matcher.data_gen import SKILL_ALIASES, WINDOW_END, WINDOW_START, generate, write_dataset

COMMITTED = Path(__file__).parents[1] / "data" / "synthetic"
FILES = ["candidates.jsonl", "jobs.jsonl", "outcomes.jsonl"]


@pytest.fixture(scope="module")
def data():
    return generate(seed=42)


def read_all(folder):
    return {name: (folder / name).read_bytes() for name in FILES}


def test_two_separate_runs_are_byte_identical(tmp_path):
    # Different hash seeds catch any accidental dependence on set ordering.
    for run in ("1", "2"):
        subprocess.run(
            [sys.executable, "-m", "matcher.data_gen", "--seed", "42", "--out", tmp_path / run],
            check=True,
            env={**os.environ, "PYTHONHASHSEED": run},
        )
    assert read_all(tmp_path / "1") == read_all(tmp_path / "2")


def test_committed_files_match_the_generator(tmp_path):
    write_dataset(tmp_path, seed=42)
    assert read_all(tmp_path) == read_all(COMMITTED)


def test_a_different_seed_changes_the_data(data):
    assert generate(seed=43) != data


def test_row_counts(data):
    assert {name: len(rows) for name, rows in data.items()} == {
        "candidates": 300,
        "jobs": 60,
        "outcomes": 1200,
    }


@pytest.mark.parametrize(
    ("table", "fields"),
    [
        ("candidates", {"candidate_id", "city", "years_exp", "raw_skills", "resume_text"}),
        ("jobs", {"job_id", "title", "required_skills", "preferred_skills", "created_at"}),
        ("outcomes", {"candidate_id", "job_id", "applied_at", "shortlisted"}),
    ],
)
def test_every_row_has_exactly_the_expected_fields(data, table, fields):
    assert all(set(row) == fields for row in data[table])


def test_outcomes_reference_real_unique_pairs(data):
    candidate_ids = {c["candidate_id"] for c in data["candidates"]}
    job_ids = {j["job_id"] for j in data["jobs"]}
    pairs = [(o["candidate_id"], o["job_id"]) for o in data["outcomes"]]
    assert len(candidate_ids) == 300
    assert len(job_ids) == 60
    assert len(set(pairs)) == len(pairs)
    assert all(c in candidate_ids and j in job_ids for c, j in pairs)


def test_timestamps_span_six_months_and_follow_the_posting(data):
    created = {j["job_id"]: datetime.fromisoformat(j["created_at"]) for j in data["jobs"]}
    applied = [datetime.fromisoformat(o["applied_at"]) for o in data["outcomes"]]
    assert all(WINDOW_START <= t < WINDOW_END for t in [*created.values(), *applied])
    assert {t.month for t in applied} == {1, 2, 3, 4, 5, 6}
    assert max(applied) - min(applied) > timedelta(days=165)
    for outcome, when in zip(data["outcomes"], applied):
        assert when >= created[outcome["job_id"]]


def test_both_outcome_labels_are_well_represented(data):
    labels = [o["shortlisted"] for o in data["outcomes"]]
    assert set(labels) == {0, 1}
    assert 0.2 < sum(labels) / len(labels) < 0.8


def test_skills_are_messy(data):
    raw = {s for c in data["candidates"] for s in c["raw_skills"]}
    assert {"Python", "python", "Node.js", "NodeJS"} <= raw
    assert any(s != s.strip() for s in raw)


def test_some_candidates_are_sparse_fresh_graduates(data):
    graduates = [c for c in data["candidates"] if c["years_exp"] == 0]
    assert len(graduates) >= 30
    assert all(len(c["raw_skills"]) <= 4 for c in graduates)
    assert any(not c["raw_skills"] for c in graduates)


def test_each_spelling_means_only_one_skill():
    spellings = [
        s.lower() for name, aliases in SKILL_ALIASES.items() for s in [name, *aliases]
    ]
    assert len(set(spellings)) == len(spellings)


def test_files_are_valid_jsonl(data):
    for name in FILES:
        lines = (COMMITTED / name).read_text(encoding="utf-8").splitlines()
        assert [json.loads(line) for line in lines] == data[name.removesuffix(".jsonl")]
