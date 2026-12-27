# Changelog

## Two version numbers

| Number | Now | Changes when | Where to see it |
| --- | --- | --- | --- |
| **Project release** | `v1.0.0` | We publish the whole project | GitHub Releases, `/docs`, `pyproject.toml` |
| **Model version** | `hybrid-v1.2.0` | The scoring changes, so old and new scores must not be compared | `model_version` in every API answer, `/healthz`, `config/hybrid_matcher.json` |

The model reached 1.2.0 during development, before the first project release. That is why release
`v1.0.0` contains model `hybrid-v1.2.0`.

## v1.0.0 (27 December 2026)

First release. Every resume, job and application in it is invented.

### Added

- **Data:** a generator with a fixed seed that writes 300 candidates, 60 jobs and 1,200 applications, identical on every run.
- **Skill normalizer:** maps the different spellings of a skill to one name, so "NodeJS" equals "Node.js" and "Google" is never "Go".
- **Hybrid matcher:** a score from 0 to 100 with the matched and missing skills.
- **API:** `POST /api/v1/match` and `GET /healthz`, with strict input checks and size limits.
- **Guardrails:** hide CNICs, mobile numbers and emails, remove prompt injections, and check every LLM reply. Career tips work without an LLM. This module is a Python function and is not in the API yet.
- **Review flags:** the API tells a human when a resume looks stuffed, manipulated or unreadable. A flag never changes the score.
- **Emergency switch:** `MATCHER_MODE=deterministic_only`, with a [rollback runbook](RUNBOOK.md).
- **Regression gate:** `pytest` fails when ranking quality, fairness by region or a guardrail gets worse.
- **Documents:** [model card](MODEL_CARD.md), [red-team log](docs/security/red-team-log.md), [latency and cost brief](docs/performance/latency-cost-brief.md), [design proposal](docs/rfc/0001-matching-assistant.md) and [golden set specification](docs/evaluation/golden-set.md).
- **Demo:** `python scripts/demo_guardrails.py` shows the guardrails on an invented resume.

### Known limits

- **Not ready for real applicants.** An AI assistant wrote and labeled the test pairs, and no human has checked them.
- Resumes that name a skill without having used it are often ranked too high.
- The fairness check passes at a shortlist score of 55 (0.829) and fails at 65 (0.776). The limit is 0.80.
- Only resumes in English are understood. PDF files cannot be uploaded.
- Names, addresses and landline numbers are not redacted.

### Model versions before this release

| Model | Change |
| --- | --- |
| `hybrid-v1.2.0` | A resume without a recognized skill scores 0. Names such as "Ruby Khan" no longer count as skills. |
| `hybrid-v1.1.0` | Skills that a resume names but does not claim no longer count. |
| `hybrid-v1.0.0` | First hybrid score: required skills, preferred skills, TF-IDF similarity and experience. |
