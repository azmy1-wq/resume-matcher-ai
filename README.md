# resume-matcher-ai

> Read the [model card](MODEL_CARD.md) before using the scores, and the [rollback runbook](RUNBOOK.md)
> before running the service. Never reject an applicant without a human review.

Matches resumes to jobs, built on a synthetic dataset that anyone can reproduce exactly.
It runs on a normal laptop CPU and needs no API keys.

**Release `v1.0.0`** ships model `hybrid-v1.2.0`. The first number is the project, the second is the
scoring model. The [changelog](CHANGELOG.md) explains both.

**[Watch the demo video](https://github.com/azmy1-wq/resume-matcher-ai/releases/download/v1.0.0/demo-v1.0.0.mp4)**
(3 min 35 s, captions, no voice). It is an automated recording of real runs: the tests, a strong and
a low match in `/docs`, then a prompt injection and a fake CNIC.

## Benchmark

| Ranker | NDCG@10 | Precision@5 |
| --- | --- | --- |
| Random order | 0.601 | 0.417 |
| TF-IDF search | 0.806 | 0.600 |
| Keyword overlap | 0.833 | 0.585 |
| Embedding search (`all-MiniLM-L6-v2`) | 0.930 | 0.725 |
| **Hybrid matcher (this project)** | **0.941** | **0.750** |

Measured once on the held-out split: 96 invented resume-job pairs for 8 jobs. **An AI assistant
wrote and labeled these pairs and no human has checked them, so the scores are preliminary.**
The lead over embedding search (0.010 NDCG@10) is too small to count as a win under our 0.03 rule.

| Check | Result | Limit |
| --- | --- | --- |
| Fairness by region, shortlist at 55 | 0.829, passes | 0.80 (four-fifths rule) |
| Fairness by region, shortlist at 65 | 0.776, **fails** | 0.80 |
| p95 time for one match, local HTTP | 2.9 ms | 200 ms |

The [model card](MODEL_CARD.md) explains these figures and the known weak spots.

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

## Skill normalizer

`extract_skills` finds skills in any text and maps each spelling to one ID, so resumes and
job posts can be compared:

```python
from matcher.taxonomy import extract_skills

extract_skills("NodeJS, Vue 3, C++, sklearn")
# {'canonical_skills': ['cpp', 'nodejs', 'scikit-learn', 'vue'],
#  'matched_aliases': ['C++', 'NodeJS', 'sklearn', 'Vue 3']}
```

- To add a skill or spelling, edit `data/taxonomy.json`. An alias can belong to only one skill.
- Everyday words such as `go`, `r` and `excel` count when capitalised. In lower case they
  count only as a list item or after a word like "with", so "willing to go" is ignored.

## Hybrid matcher

`HybridMatcher` scores a candidate against a job from 0 to 100 and explains the score:

```python
from matcher.data_gen import generate
from matcher.ranking import HybridMatcher

data = generate()
matcher = HybridMatcher(corpus=data["candidates"])
result = matcher.score(data["candidates"][2], data["jobs"][1])
result.score, result.matched_required, result.missing_required, result.breakdown
```

- The score is 55% required skills, 20% preferred skills, 15% TF-IDF similarity and 10%
  experience. Below half of the required skills, it is capped at 55.
- Weights, cap and experience levels are in `config/hybrid_matcher.json`.
- A skill that is named but not claimed does not count, as in "I want to learn Docker" or
  "the analysts used SQL; I typed forms". The rules are in `src/matcher/ranking/mentions.py`
  and only cover clear English wording.
- A resume without a single recognized skill scores 0, whatever the years of experience.
- A name that is also a skill, such as "Ruby Khan", does not count when it opens the resume or
  follows "Name:".
- City is never used: the similarity compares recognized skills, not the raw resume.

Compare it with two keyword baselines on the [draft golden set](data/golden/v0-draft/README.md),
whose labels are provisional:

```bash
python -m matcher.ranking.evaluate                # dev split
python -m matcher.ranking.evaluate --final-test   # held-out test split, logged
```

## API

Start the server, then open the interactive Swagger docs at <http://127.0.0.1:8000/docs>:

```bash
uvicorn matcher.api.app:app
```

| Route | Purpose |
| --- | --- |
| `GET /healthz` | Returns `{"status": "ok", "mode": "hybrid", "model_version": "hybrid-v1.2.0"}` |
| `POST /api/v1/match` | Scores one resume against one job |

```bash
curl -X POST http://127.0.0.1:8000/api/v1/match \
  -H "Content-Type: application/json" \
  -d '{
    "candidate_resume": "BSCS grad skilled in Python, SQL, FastAPI, Git...",
    "candidate_years_exp": 1.5,
    "job_title": "Junior AI Engineer",
    "required_skills": ["python", "fastapi", "sql", "docker"],
    "preferred_skills": ["pytest", "redis"]
  }'
```

- The matcher is built once at startup and shared by all requests.
- A request gets a `422` if the resume is over 50 KB (50,000 bytes) or has no letter or digit, the two skill lists
  hold more than 100 skills together, no required skill is given, a type is wrong, or a
  field is unknown. The error names the field but never repeats what was sent.
- Skills are matched through `data/taxonomy.json`. A skill that is not in it is always
  reported as missing, even if the resume mentions it.
- A request body over 512,000 bytes gets a `422` before it is parsed or kept in memory.
- `review_flags` lists reasons for a human to read the resume, such as `keyword_stuffing`,
  `instruction_override` or `no_recognized_skills`. A flag never changes the score and is not
  proof of cheating, so do not reject anyone because of one.

To turn the TF-IDF and LLM layers off in an emergency, restart the server with
`MATCHER_MODE=deterministic_only`. The [runbook](RUNBOOK.md) has the exact commands.

Time the match endpoint on your machine (p50, p95 and p99 of 100 requests):

```bash
python scripts/benchmark_latency.py
```

The [latency and cost brief](docs/performance/latency-cost-brief.md) has our results and the
monthly cost of adding LLM tips.

## Career feedback guardrails

See them at work on an invented resume with a fake CNIC and a prompt injection:

```bash
python scripts/demo_guardrails.py
```

`generate_feedback` turns a match into upskilling tips. It works offline, and can use an LLM
if you give it a key:

```python
from matcher.data_gen import generate
from matcher.ranking import HybridMatcher
from matcher.safety import generate_feedback

data = generate()
candidate, job = data["candidates"][2], data["jobs"][2]
match = HybridMatcher(corpus=data["candidates"]).score(candidate, job)
result = generate_feedback(candidate["resume_text"], job["title"], match)
result.score, result.source, result.feedback, result.safety_flags, result.redactions
```

| Layer | What it does |
| --- | --- |
| PII redactor | Replaces CNICs, Pakistani mobile numbers and emails with `[REDACTED_...]` |
| Injection detector | Removes hidden characters and sentences that give the LLM orders, and flags them |
| Output contract | Rejects a reply with an extra field, an invented skill, a rating, a link or PII |
| Offline fallback | Writes the tips from `missing_required` when there is no key or the LLM fails |

- The score and the missing skills always come from the matcher. The LLM never sees the score.
- Logs hold flag names and counts, never text from the resume.
- A flag is a hint for a human, not proof of cheating: a resume that says "designed system
  prompts" is flagged too, and hidden characters can come from a PDF export. It never changes
  the score.
- **Limits.** The detector knows common English phrases, so an attack in another language or a
  new wording can reach the LLM. The output contract is what protects the result then. An
  invented skill named only in the text is caught if it is in `data/taxonomy.json`. Names,
  addresses and landline numbers are not redacted.

To use an LLM, set `LLM_API_KEY` to a free [Groq](https://console.groq.com) key. `.env.example`
shows the settings for Gemini.

## Regression gate

`pytest` fails if a change makes the matcher worse:

| Tests | What must hold |
| --- | --- |
| `tests/test_eval_gate.py` | NDCG@10 is at least 0.80 and Precision@5 at least 0.75 on the golden dev split |
| `tests/test_behavioral.py` | Losing a required skill lowers the score; name, city and extra spaces change nothing |
| `tests/test_fairness_gate.py` | The shortlist passes the four-fifths rule by region; prompt injections never move a score |
| `tests/test_red_team.py` | The eight attacks of the [red-team log](docs/security/red-team-log.md) stay blocked or flagged |
| `tests/test_mode.py` | The emergency switch works without scikit-learn and never calls an LLM |
| `tests/test_api.py` | `/healthz`, valid matches and `422` errors keep their contract |

The gate uses the dev split because running the held-out test split on every `pytest` would
use it up. The golden labels are still provisional.

## Layout

| Path | Purpose |
| --- | --- |
| `src/matcher/data_gen.py` | Synthetic data generator |
| `src/matcher/taxonomy/` | Skill normalizer |
| `data/taxonomy.json` | Canonical skills and their aliases |
| `src/matcher/ranking/` | Hybrid matcher and its evaluation |
| `config/hybrid_matcher.json` | Matcher weights and cap |
| `data/golden/v0-draft/` | Draft golden set (provisional labels) |
| `src/matcher/api/` | FastAPI service |
| `src/matcher/safety/` | Career feedback guardrails and the four-fifths fairness check |
| `src/matcher/mode.py` | The `MATCHER_MODE` emergency switch |
| `scripts/model_card_metrics.py` | Fairness, failure-slice and drift figures of the model card |
| `scripts/benchmark_latency.py` | Latency benchmark of the match endpoint |
| `scripts/demo_guardrails.py` | Shows PII redaction and injection removal |
| `docs/rfc/` | Design proposal, with what was built differently |
| `docs/evaluation/` | Golden set specification |
| `docs/performance/` | Latency and cost brief |
| `docs/security/` | Red-team log |
| `docs/report/` | Final engineering report |
| `scripts/embedding_baseline.py` | Embedding search baseline for the golden set |
| `tests/` | Tests |
