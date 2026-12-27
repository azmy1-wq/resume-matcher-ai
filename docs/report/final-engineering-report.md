# Final Engineering Report: Smart Resume-to-Job Matching Assistant v1.0.0

**To:** VP of Engineering · **From:** azmy1-wq · **Date:** 27 December 2026

**Recommendation: do not start a production pilot yet. Approve a shadow pilot**, where the system scores consented resumes but no score reaches a hiring decision. The software is stable, but its quality has only been tested on invented resumes, labeled by an AI.

## 1. Executive Summary & Architecture

Recruiters cannot act on a bare "64% match", and keyword search misses "NodeJS" when the job says "Node.js". This assistant scores a resume from 0 to 100 and shows matched skills, missing skills and the points behind the score.

The design has two stages:

- **Stage 1, retrieval (designed, not built):** find a short list of plausible candidates cheaply.
- **Stage 2, explainable ranking (shipped):** `POST /api/v1/match` scores one resume against one job: 55% required skills, 20% preferred skills, 15% TF-IDF similarity and 10% experience. Below half of the required skills, the score is capped at 55.

Hybrid scoring clearly beat keywords because it compares normalized skills, not spellings, and ignores phrases such as "I want to learn Docker".

**It did not clearly beat pure embeddings.** For this report I tested `all-MiniLM-L6-v2` on the same held-out pairs. The hybrid leads by 0.010 NDCG@10, below the 0.03 margin our evaluation plan requires for a win. I still prefer it for Stage 2: every point can be explained, and it never reads city, unlike an embedding of the raw resume.

## 2. Quantitative Results

| Metric | Keyword baseline | Pure embeddings | Final v1.0.0 |
| --- | --- | --- | --- |
| Precision@5 | 0.585 | 0.725 | **0.750** |
| NDCG@10 | 0.833 | 0.930 | **0.941** |
| p95 latency, scoring only | 0.01 ms | Not timed | **0.65 ms** |
| p95 latency, local HTTP | No endpoint | No endpoint | **2.9 ms** |

| Monthly cost at 100,000 page views | LLM on every job | LLM on click, with cache | Saving |
| --- | --- | --- | --- |
| LLM calls | $570.00 | $31.35 | $538.65 (94.5%) |
| Total with $25 server | $595.00 | $56.35 | $538.65 (90.5%) |

- **Quality** comes from 96 held-out pairs for 8 jobs. Precision@5 meets our 0.75 gate with no margin.
- **Latency** was measured on a 4-core CPU, one request at a time. Concurrent load is untested.
- **Cost is a projection, not a bill.** It assumes a 45% cache hit rate. The API does not serve LLM tips yet, so v1.0.0 makes no LLM calls.

## 3. Fairness & Security Audit Outcomes

**Four-Fifths audit, by region, on 1,200 synthetic applications:**

| Shortlist score | Impact ratio | Limit | Result |
| --- | --- | --- | --- |
| 55 | 0.829 | 0.80 | Pass |
| 65 | 0.776 | 0.80 | **Fail** |

Cities are random in this data and the matcher never uses them. When I shuffled the regions 2,000 times, 48% of shuffles failed at 55 by chance. So the result says nothing about real people. Gender, age, ethnicity and disability are not in the data and were not audited.

**Top 3 red-team bugs patched:**

1. **Names counted as skills.** "Ruby Khan" gained 18.9 points on a Ruby job. The gain is now 0.0 for every tested name and city. A name in mid-sentence can still count.
2. **Personal data leak.** A Pakistani ID number (CNIC) typed with spaces escaped the redactor that protects LLM calls. All seven tested ID and phone spellings are now hidden.
3. **Points without evidence.** An emoji-only resume scored up to 30. It is now rejected, and a resume without a recognized skill scores 0 with a flag.

Prompt injection never changed a score, because no LLM computes it. The API now flags attempts.

**Human-in-the-loop boundaries:**

- The system orders the reading list. It never rejects, hides or filters out an applicant.
- A flag asks a person to read the resume; it proves nothing.
- Before shortlisting, a recruiter checks that each required skill is backed by real work. A bare list of all the right skills still scores 100.

## 4. Scaling Roadmap to 1,000,000 Candidates

Stage 2 takes about 0.57 ms per pair, so scoring everyone takes about 10 minutes per job on one core. Stage 1 must cut 1,000,000 candidates to about 200, which Stage 2 can rank in roughly 0.12 seconds.

1. **Retrieval.** Start with `pgvector` and an HNSW index. At 384 dimensions, the raw vectors need about 1.5 GB, plus the index. Merge its results with an exact skill index to keep rare skills. Move to Qdrant only if filtered search misses its targets: recall@200 of at least 0.95 against exact search, and p95 under 50 ms.
2. **Async embedding workers.** Saving a profile puts a job on a queue, and workers embed recognized skills only, so names and cities stay out. Each vector stores its model version.
3. **Redis caching.** Cache Stage 1 results briefly and LLM tips for 30 days. Keys combine normalized skills, a job hash and the model version. Resume text is never cached.
4. **Drift and retraining.** Alert when score drift (PSI) passes 0.20 or unknown skills pass 15%. An alert automatically trains a new model, which must pass the ranking and fairness gates. A person approves the release. Today only the thresholds exist, and nothing monitors them.

If ranking fails, one setting, `MATCHER_MODE=deterministic_only`, already turns off the TF-IDF and LLM layers after a restart.

## 5. Honest Limitations & Next Quarter Priorities

1. **Trustworthy evaluation.** Two people will label the 144 pairs independently, with a target of 85% agreement. We then run the shadow pilot and repeat the fairness audit on consented data. Every quality figure depends on this.
2. **Context and early careers.** When a resume names a skill without having used it, the better resume wins only 39.1% of comparisons, worse than a coin flip. Fresh graduates reach 55 in 4.8% of applications, against 35.7% for others. Recruiter feedback should later train a Learning-to-Rank model, with checks against copying past bias.
3. **Bilingual Urdu/English parsing.** A resume with its skills in Urdu script scores 0 today. We need Urdu aliases, mixed-language tests and Urdu-speaking reviewers.

**Decision requested:** approve the shadow pilot. I would support a production pilot once human labels confirm the ranking gates, the fairness audit passes on consented data at the shortlist score actually used, alerts reach an on-call person, and Legal has reviewed the use.
