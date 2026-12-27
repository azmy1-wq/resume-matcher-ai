# RFC: Smart Resume-to-Job Matching Assistant

Status: partly built in release v1.0.0 · 24 December 2026, updated 27 December 2026 · Author: [azmy1-wq](https://github.com/azmy1-wq)

A bare "64% Match" gives employers and fresh graduates no reason to trust it. This RFC proposes a matcher that shows its working: every score is a sum of visible points, with the matched skills, the missing skills and one next step. It is sized for 50,000 candidates and 5,000 active jobs, on CPU, with no paid API.

Latency figures are p95 targets to be measured in Week 3. Weights are starting values, not results.

> **What release v1.0.0 does differently.** The sections below are the original proposal. Where they differ from this table, the table is right.
>
> | Topic | This RFC | Release v1.0.0 |
> | --- | --- | --- |
> | Stage 1 recall, embeddings | Skill index and vector search over 5,000 jobs | Not built. The API scores one resume against one job. |
> | Score weights | 60 / 10 / 15 / 15 | 55 required / 20 preferred / 15 TF-IDF / 10 experience |
> | Few required skills | Points lost, no cap | Score capped at 55 below half of the required skills |
> | `Go`, `JS`, `Node` in free text | Not counted | Counted. `Go` and `Node` need a context that shows a skill. |
> | Endpoint | `GET /v1/candidates/{id}/matches` | `POST /api/v1/match` and `GET /healthz` |
> | No recognized skill | Empty list, never 0 | Score 0 with the flag `no_recognized_skills` |
> | Fallback | TF-IDF, then skills only, automatic | Skills only, switched on by hand with `MATCHER_MODE=deterministic_only` |
> | Fitting weights by date | January to April, then May | Not done. The weights are set by hand. |

## 1. Two-stage architecture

Stage 1 cheaply finds 100 plausible jobs, and Stage 2 spends the time budget explaining those.

```mermaid
flowchart LR
    P["Candidate profile"] --> N["Skill normalizer"]
    N --> I["Skill inverted index"]
    N --> V["Vector search"]
    I --> F["Merge by rank: top 100 of 5,000 jobs"]
    V --> F
    F --> R["Explainable re-ranker: score 0-100"]
    R --> O["JSON: score, missing skills, tip"]
    subgraph S1["Stage 1: recall, under 25 ms"]
        I
        V
        F
    end
    subgraph S2["Stage 2: re-rank, under 125 ms"]
        R
    end
```

- **Stage 1, recall (under 25 ms).** An inverted index maps each skill to the jobs that ask for it, counting required skills more than preferred ones. A vector search finds related jobs that share no exact skill. Reciprocal rank fusion merges the two lists by rank, because their raw scores are not comparable.
- **Stage 2, re-rank (under 125 ms).** Four features are computed for each of the 100 jobs, then turned into points, missing skills and a tip. The explanation is the calculation itself.
- **Why it fits.** The proposed model, `all-MiniLM-L6-v2`, runs on CPU and gives 384 numbers per text. 5,000 job vectors take about 8 MB, so no vector database is needed. Candidate vectors (about 77 MB) are computed when a profile is saved, not during a request.

| Score component | Max points | How it is earned |
| --- | --- | --- |
| Required skills | 60 | Share of required skills matched |
| Preferred skills | 10 | Share of preferred skills matched |
| Semantic similarity | 15 | Cosine similarity of the skill text, clipped to 0–1 |
| Experience | 15 | Years ÷ minimum for the job level, capped at 1; full points if no minimum |

## 2. Canonical skill taxonomy

Every spelling maps to one lowercase ID, and only IDs are compared. The same function runs on resumes and job posts.

| Written as | Canonical ID |
| --- | --- |
| `Vue3`, `Vue.js` | `vue` |
| `sklearn`, `scikit learn` | `scikit-learn` |
| `Postgres`, `PostgreSQL`, `psql` | `postgresql` |
| `NodeJS`, `Node.js`, `Node` | `nodejs` |
| `K8s`, `kube` | `kubernetes` |
| `JS`, `Java Script` | `javascript` |
| `Golang`, `Go` | `go` |
| `C++`, `CPP` | `cpp` |
| `C#` | `csharp` |

**Normalization.** Apply Unicode NFKC, lowercase, collapse spaces, then look up the exact alias. Punctuation is never stripped blindly, since that would turn both `C++` and `C#` into `C`. Vue, C++ and C# are not in the Week 1 generator, so the Week 2 taxonomy must add them.

**Ambiguity.** Short names such as `Go`, `JS` and `Node` count only in a skills field, not in free text ("go to market"). Unknown skills are logged for review, never guessed.

**Mandatory vs. nice-to-have**
- Our job data already has separate `required_skills` and `preferred_skills`. For free-text posts, "must have" and "required" mark mandatory skills, while "nice to have" and "a plus" mark preferred ones.
- If the wording is unclear, the skill is treated as preferred and flagged to the employer.
- A missing mandatory skill lowers the score and is always shown, but does not hide the job. With up to five required skills, missing one costs at least 12 points, more than all preferred skills together (10).

## 3. Explainable API contract

`GET /v1/candidates/{candidate_id}/matches?limit=1` returns:

```json
{
  "candidate_id": "C0218", "model_version": "hybrid-v1.0.0",
  "match_mode": "hybrid",
  "matches": [
    {
      "job_id": "J008", "title": "Junior Data Engineer",
      "score": 75.3,
      "matched_required": ["airflow", "spark", "sql"], "missing_required": ["python"],
      "matched_preferred": ["aws"], "missing_preferred": ["docker", "postgresql"],
      "score_breakdown": {
        "required_skills": {"points": 45.0, "max": 60}, "preferred_skills": {"points": 3.3, "max": 10},
        "semantic_similarity": {"points": 12.0, "max": 15}, "experience": {"points": 15.0, "max": 15}
      },
      "upskilling_tip": "Learn python: it is required for this job and would add 15 points."
    }
  ]
}
```

The candidate, job and skills are real rows from our synthetic data; the similarity of 0.80 is illustrative. Three rules make the response checkable:
- `score` always equals the sum of the breakdown points (45.0 + 3.3 + 12.0 + 15.0 = 75.3). It measures fit and is not a hiring probability.
- `upskilling_tip` comes from a template, not an LLM. It names the first missing required skill and its points (60 ÷ 4 = 15), or is `null` if none is missing.
- A profile with no recognized skills gets an empty `matches` list and `"match_mode": "insufficient_profile"`, never a 0% score.

## 4. Anti-leakage split, fairness and fallback

**Chronological split.** In production the model scores future applications using only the past, so the test must do the same. A random split would let June hiring patterns, and other applications to the same June jobs, inform the predictions we test on June.

| Split (by `applied_at`) | Applications | Shortlisted | Used for |
| --- | --- | --- | --- |
| Train, Jan–Apr 2026 | 755 | 30.1% | Fit weights and text statistics |
| Validation, May 2026 | 189 | 30.2% | Choose weights and settings |
| Test, June 2026 | 256 | 35.2% | One final report |

Fitted weights replace the starting ones only if they improve NDCG@10 in May. Time alone does not remove every overlap. 238 of the 256 June applications come from people who also applied in January–April. The other 18 are reported separately, as a very small sample.

**Excluded from scoring:** city, gender, age, university name, and what reveals them (name, photo, birth date, graduation year). They can stand in for class, ethnicity or sex, and do not show ability to do the job.
- **Embeddings use canonical skills only, never the raw resume.** In our data, 295 of 300 resume texts name the city, so embedding them would bring it back in.
- **Experience is capped at the job's minimum**, because extra years mostly track age.
- **Check:** changing any excluded field must leave the score identical. This becomes an automated test in Week 4.

**Fallback.** The embedding model is loaded and tested at startup. If it fails, the API keeps answering:
1. **Model fails to load:** use TF-IDF similarity from scikit-learn. The response says `"match_mode": "tfidf_fallback"` and carries its own `model_version`, since these scores are validated separately.
2. **TF-IDF fails too:** use the skill index alone. The similarity component is removed, the other three are rescaled to 100, and the mode is `"skills_only"`.

Each fallback logs an alert and shows in `/health`, so a weaker mode is never silent.
