# resume-matcher-ai

Matches resumes to jobs, built on a synthetic dataset that anyone can reproduce exactly.
It runs on a normal laptop CPU and needs no API keys.

## Setup

You need Python 3.12 or newer.

**1. Create and activate a virtual environment**

```bash
python3 -m venv .venv
source .venv/bin/activate      # Windows: py -m venv .venv, then .venv\Scripts\activate
```

**2. Install the pinned packages**

```bash
pip install -r requirements.txt
```

**3. Generate the data and run the tests**

```bash
python -m matcher.data_gen
pytest
```

The generated files are committed, so `git status` should show no changes afterwards.
The tests also check this, and that two separate runs with seed 42 match byte for byte.

## The dataset

Everything is invented. Files are written to `data/synthetic/`, one JSON object per line.

| File | Rows | Fields |
| --- | --- | --- |
| `candidates.jsonl` | 300 | `candidate_id`, `city`, `years_exp`, `raw_skills`, `resume_text` |
| `jobs.jsonl` | 60 | `job_id`, `title`, `required_skills`, `preferred_skills`, `created_at` |
| `outcomes.jsonl` | 1,200 | `candidate_id`, `job_id`, `applied_at`, `shortlisted` |

- Dates run from 1 January to 30 June 2026 (UTC).
- Candidate skills are messy on purpose: mixed case, stray spaces, aliases such as
  `Node.js` and `NodeJS`, and some repeats. Job skills use one standard spelling.
- About one in five candidates is a fresh graduate, and a few list no skills at all.
- `shortlisted` is drawn at random, with better odds for more matching skills and enough
  experience. City is never used.

Use `--seed` and `--out` to write a different dataset somewhere else:

```bash
python -m matcher.data_gen --seed 7 --out /tmp/other-data
```

## Layout

| Path | Purpose |
| --- | --- |
| `src/matcher/data_gen.py` | Synthetic data generator |
| `src/matcher/taxonomy/` | Skill normalizer (Week 2, empty for now) |
| `src/matcher/ranking/` | Hybrid matcher (Week 3, empty for now) |
| `src/matcher/api/` | FastAPI routes (Week 3, empty for now) |
| `src/matcher/safety/` | Fairness checks and prompt guardrails (Week 4, empty for now) |
| `tests/` | Tests |
| `docs/rfc/` | Design documents |
