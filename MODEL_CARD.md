# Model card: resume matcher

27 December 2026 · Owner: [azmy1-wq](https://github.com/azmy1-wq) · In an incident, go to the [rollback runbook](RUNBOOK.md)

**In short.** This model ranks resumes for a job and shows which required skills are missing. It supports a recruiter's decision and must never make it. It beats keyword search in our tests, but those tests use invented resumes labeled by an AI, so **it is not ready to be used on real applicants.**

## 1. Model details and intended use

| | |
| --- | --- |
| Model version | `hybrid-v1.2.0`, the latest of the `hybrid-v1` line that began with `hybrid-v1.0.0` |
| Shipped in | Project release `v1.0.0`. The two numbers are separate: the [changelog](CHANGELOG.md) explains why. |
| Type | Weighted formula with hand-set weights. No weight is learned from data. |
| Input | Resume text, years of experience, job title, required and preferred skills |
| Output | Score from 0 to 100, matched and missing skills, flags for a human reviewer |
| Runs on | CPU only, no paid service |
| Fallback | `MATCHER_MODE=deterministic_only`, reported as `deterministic-v1.2.0` |

### How the score is built

| Part | Weight | What it measures |
| --- | --- | --- |
| Required skills | 55% | Share of the required skills found in the resume |
| Preferred skills | 20% | Share of the preferred skills found |
| Text similarity (TF-IDF) | 15% | Overlap of recognized skills, where rare skills count more |
| Experience | 10% | Years compared with the job level's minimum |

- A candidate with fewer than half of the required skills cannot score above 55. A resume with no recognized skill scores 0.
- Name and city are not inputs to the score. A name that is also a skill, such as "Ruby Khan", is ignored in the usual places.
- An optional LLM can word career tips. It never sees or changes the score, and the API does not serve tips yet.

### Training data

**All data is synthetic. No real person's resume was used.**

| Data | Size | Used for |
| --- | --- | --- |
| Synthetic candidates, seed 42 | 300 | Learning how rare each skill is. This is the only fitted part. |
| Synthetic applications, seed 42 | 1,200 | Fairness audit and drift baseline |
| Draft golden set | 144 resume-job pairs, 12 jobs | Measuring ranking quality |

The golden resumes and their labels were written by an AI assistant, and no human has checked them. The same author wrote the matcher, so the results may be too favorable.

### Intended use

- **Ranking for decision support:** help a recruiter choose which resumes to read first. The recruiter still reads them.
- **Skill-gap guidance:** show a candidate which required skills their resume does not show.

### Out of scope

- **Never reject, filter out or hide an applicant automatically, whatever the score or flag. A human must review the resume first.**
- Never read the score as a probability of being hired or of doing the job well.
- Do not use it for promotion, pay, dismissal or monitoring of employees.
- Do not use it for resumes that are not in English, or for jobs outside software and data.
- Do not use it on real applicants before the steps in section 4 are done.

**Legal context (not legal advice).** Recruitment is a [high-risk area of the EU AI Act](https://ai-act-service-desk.ec.europa.eu/en/employment-0) (Annex III, point 4). These obligations now [apply from 2 December 2027](https://www.regulation-ai.eu/en/omnibus/), postponed from August 2026. In the US, federal agencies use the [four-fifths rule](https://www.law.cornell.edu/cfr/text/29/1607.4) as a first sign of adverse impact. This card does not show compliance with either.

## 2. Offline performance and fairness

| Metric | Result | Gate | Measured on |
| --- | --- | --- | --- |
| **NDCG@10** | **0.941** | 0.80 | Held-out test split, 8 jobs, 96 pairs |
| **Precision@5** | **0.750** | 0.75 | Same. It meets the gate with no margin. |
| NDCG@10 | 0.969 | 0.80 | Dev split, 4 jobs, 48 pairs |
| Precision@5 | 0.850 | 0.75 | Dev split. The model was adjusted on it, so this is optimistic. |
| **Four-fifths `impact_ratio`**, shortlist at 55 | **0.829, passes** | 0.80 | 1,200 synthetic applications, by region |
| **Four-fifths `impact_ratio`**, shortlist at 65 | **0.776, fails** | 0.80 | Same |
| p95 latency, one match | 2.9 ms | 200 ms | 100 local requests, 4 cores at 2.3 GHz |

On the held-out split, plain TF-IDF search reaches NDCG@10 0.806 and Precision@5 0.600, and keyword overlap reaches 0.833 and 0.585. The held-out split was scored once for this version. `pytest` enforces the gates on the dev split and at a shortlist score of 55.

### What the fairness figures mean

| Shortlist at | Africa | Americas | Asia | Europe | `impact_ratio` |
| --- | --- | --- | --- | --- | --- |
| 55 | 29.4% | 31.5% | 31.4% | 26.1% | 0.829 |
| 65 | 25.0% | 27.2% | 25.6% | 21.1% | 0.776 |

- City is assigned at random in this data and the matcher never uses it, so the gaps are most likely chance. When regions were shuffled 2,000 times, 48% of the shuffles fell below 0.80 at 55, and 61% did at 65.
- **So neither the pass nor the fail says how the model would treat real people.** It shows that the check works, and that the result depends on the shortlist score.
- Gender, age, ethnicity and disability were not audited, because the data does not contain them.

### Known failure slices

| Slice | What happens | Evidence |
| --- | --- | --- |
| **Skills named but not used** ("the analysts used SQL") | The worst slice: such a resume often outranks a better one. | The better resume wins 39.1% of comparisons on the held-out split, where a coin flip gives 50%. Dev shows 96.9%, so the current rules only cover wordings like those in dev. |
| **Sparse fresh-graduate resumes** | Few listed skills means a low score, whatever the potential. | 4.8% of graduates' applications reach 55, against 35.7% for others. For junior jobs only: 5.3% against 38.6%. |
| **Niche or new skills not in the taxonomy** | The skill counts as missing even when the resume names it. | Adding LangGraph to a job drops a candidate who has it from 100 to 81.7. |
| **Resumes not in English** | Skills written in another script are not seen. | An Urdu resume scores 0, with the flag `no_recognized_skills`. |
| **Keyword lists without proof** | The model checks claims, not truth. | Listing all six skills of a job once each scores 100 with no flag. |

The last two come from the [red-team log](docs/security/red-team-log.md).

## 3. Production drift alerts

| Alert | Fires when | Normal value | First response |
| --- | --- | --- | --- |
| **1. New skills** | `unknown_skill_rate` > 15% over the last 500 matches | 0% on our synthetic and golden jobs | Add the missing skills to `data/taxonomy.json`. Rolling back does not help, because both modes use the same taxonomy. |
| **2. Score drift** | `score_distribution` PSI > 0.20 over the last 500 scores | Below 0.034 in 95% of windows without drift | Find out whether a release or the applicants changed. Roll back if it was a release. |
| **3. Slow responses** | `p95_latency` > 200 ms over the last 500 matches | About 1.2 ms in the server log, 2.9 ms with local HTTP | Check the server load, then roll back. |

- **`unknown_skill_rate`** is the share of skills typed in job posts that the taxonomy does not know. It cannot be measured on resumes, because an unknown word in free text looks like any other word.
- **PSI** compares recent scores with the 1,200 synthetic applications, in ten equal groups. Replace this baseline with the first 1,000 real scores. With only 100 scores, PSI passes 0.20 by chance in about 3% of windows, so 500 is the minimum.
- **The PSI alert misses moderate drift.** If fresh graduates went from 19% to 50% of applicants, PSI would only reach about 0.17. Look into anything above 0.10.
- **200 ms means something is broken.** Normal values are far lower, so treat 25 ms as an early warning. A 4,000-character resume takes 8.6 ms.

**Status: thresholds only.** The server log holds the data for all three, and the [runbook](RUNBOOK.md#check-the-alerts) has a command for each. Nothing watches the log or pages anyone yet.

## 4. Before any real use

1. Two people label the golden set independently, and the scores are measured again.
2. The "named but not used" slice is fixed and tested on new examples.
3. Fairness is audited on real, consented data for the groups the law protects, at the shortlist score actually used.
4. The three alerts are connected to a monitoring tool that pages someone.
5. A lawyer reviews the use in each country.

## Reproduce the figures

```bash
python -m matcher.ranking.evaluate       # dev split
python scripts/model_card_metrics.py     # fairness, failure slices, drift baselines
python scripts/benchmark_latency.py      # latency
```

Held-out results are logged in `data/golden/v0-draft/test_runs.jsonl`. Do not run that split again for this version.
