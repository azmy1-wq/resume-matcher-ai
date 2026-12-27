# Golden evaluation set: specification

Status: proposed · 24 December 2026 · Author: [azmy1-wq](https://github.com/azmy1-wq) · Rubric version: 1.0

The golden set is 144 synthetic resume-job pairs, each graded 0 to 3 by two people. It answers one Week 3 question: does the hybrid ranker order resumes better than a keyword search? Both are scored on the same frozen file.

This document is the plan for `v1`. Release v1.0.0 contains only a [draft](../../data/golden/v0-draft/README.md): 144 pairs written and labeled by an AI assistant. No two people have labeled it, so the 85% agreement is still a target.

## 1. Labeling rubric

| Label | Meaning | Example: Junior Python/FastAPI job |
| --- | --- | --- |
| 3 | Ideal shortlist | Python, FastAPI, SQL and Pytest, with a deployed REST API project |
| 2 | Strong match | Python, SQL and Flask; no FastAPI, but an easy ramp-up |
| 1 | Adjacent or stretch | Python data analysis with pandas and NumPy; no backend work |
| 0 | Mismatch | "Backend Engineer" using Java, Spring Boot and Oracle; no Python |

### Decision steps

Each job lists its core skill, main tool, accepted substitutes and four required skills (section 2). Reviewers answer in order and stop at the first label.

1. **Is the core skill shown?** If not, label **0**.
2. **Are all three true?** If any is false, label **1**.
   - The main tool or an accepted substitute is shown.
   - At least 2 of the 4 required skills are shown. A substitute does not count here.
   - Experience is at least half the job's minimum.
3. **Are all three true?** If yes, label **3**. If not, label **2**.
   - All 4 required skills are shown.
   - At least one project, job or course says what was built with the main tool.
   - Experience meets the minimum: 0 years for a junior job, 3 for mid-level.

### What counts as "shown"

- **Counts:** the person used the skill in a job, project or course, or lists it as a skill.
- **Does not count:** "want to learn FastAPI", "worked next to the Python team", "no Docker experience".
- **Implied skills.** Only these count without being written:
  - Python, from FastAPI, Flask, Django, pandas, scikit-learn, PyTorch or TensorFlow
  - JavaScript, from TypeScript, React, Vue, Angular, Node.js, Express or NestJS
  - Node.js, from Express or NestJS
  - Java, from Spring
  - SQL, from PostgreSQL or MySQL
- **Ignored:** job titles, preferred skills, writing style, resume length and years above the minimum.

### Close calls, same FastAPI job

| Resume shows | Label | Deciding rule |
| --- | --- | --- |
| All 4 required skills in a list, no project | 2 | No proof of use (step 3) |
| Python and FastAPI project; no SQL or Pytest | 2 | 2 of 4 required skills, main tool present |
| Django and PostgreSQL project | 2 | Python and SQL are implied; Django is a substitute |
| Flask project only | 1 | Only 1 of 4 required skills (Python, implied) |
| Java and Spring jobs, plus Python in the skill list | 1 | Core skill shown, main tool missing |
| Java and Spring jobs, "want to learn Python" | 0 | Core skill not shown |

### Reaching 85% agreement

1. **Practice.** Both reviewers label 20 extra pairs that never enter the set, compare answers and clarify the rubric.
2. **Label alone.** Each labels all 144 pairs in a different shuffled order. They do not see the planned label, the trap type, any model score or each other's answers.
3. **Measure before discussing.** Agreement is the share of identical labels. The target is at least **123 of 144** (85.4%). Quadratic weighted kappa, which corrects for chance, is reported beside it.
4. **If it is below target,** fix the unclear rule, raise the rubric version, and have both relabel every pair in a new order. Report every round.
5. **Settle the rest.** Reviewers resolve differences by citing a rule; a third person decides if they cannot. Both original labels stay in the file.

Reviewers must be people. A language model may help write resumes but never supplies a label.

## 2. Dataset composition

**12 jobs × 12 resumes = 144 pairs.** The job is the query, and its 12 resumes are ranked. Each resume is used once.

| Split | Family | Job | Core skill | Main tool (substitutes) | Other required skills |
| --- | --- | --- | --- | --- | --- |
| Dev | Backend | Junior Python | Python | FastAPI (Flask, Django) | SQL, Pytest |
| Dev | Frontend | Mid-level React | JavaScript | React (Vue, Angular) | TypeScript, Redux |
| Dev | Data | Junior Data Analyst | SQL | Power BI (Tableau) | Excel, statistics |
| Dev | AI/ML | Mid-level ML Engineer | Python | PyTorch (TensorFlow) | Docker, MLflow |
| Test | Backend | Junior Node.js | JavaScript | Express (NestJS) | Node.js, MongoDB |
| Test | Backend | Mid-level Java | Java | Spring (none) | SQL, Docker |
| Test | Frontend | Junior React | JavaScript | React (Vue, Angular) | CSS, Git |
| Test | Frontend | Junior Vue | JavaScript | Vue (React, Angular) | HTML, CSS |
| Test | Data | Junior Data Engineer | Python | Airflow (dbt) | SQL, Docker |
| Test | Data | Mid-level Data Engineer | Python | Spark (Hadoop) | SQL, AWS |
| Test | AI/ML | Junior ML Engineer | Python | scikit-learn (PyTorch, TensorFlow) | pandas, SQL |
| Test | AI/ML | Junior NLP Engineer | Python | PyTorch (TensorFlow) | NLP, Hugging Face |

The core skill and main tool are two of the four required skills.

**Planned mix**

| | Per job | Dev (4 jobs) | Test (8 jobs) | Total |
| --- | --- | --- | --- | --- |
| Label 3 | 2 | 8 | 16 | 24 |
| Label 2 | 3 | 12 | 24 | 36 |
| Label 1 | 3 | 12 | 24 | 36 |
| Label 0 | 4 | 16 | 32 | 48 |
| **All pairs** | **12** | **48** | **96** | **144** |
| Hard negatives, within label 0 | 3 | 12 | 24 | 36 (25%) |
| Fresh graduates | 4 | 16 | 32 | 48 (33%) |
| Sparse fresh graduates, within the row above | 2 | 8 | 16 | 24 (17%) |

The mix guides how resumes are written. Reviewers decide the real labels and are never asked to hit a quota. If the final labels leave a job with no 3, or hard negatives below 20% of either split, replace pairs and label the new ones before freezing.

**Hard negatives** have a title close to the job's but the wrong core stack, and must end up with label 0. Each of these three types appears at least 8 times:

| Type | Example | What it catches |
| --- | --- | --- |
| Same title, other stack | "Backend Engineer" with Java and Oracle, for the Python job | Matching on titles |
| Lookalike word | Java developer, for a JavaScript job | Matching on parts of words |
| Mentioned, not used | "Our data team used Python; I worked in PHP" | Counting words without context |

**Sparse fresh graduates** have 0 years of experience, at most 3 recognized skills and at most 80 words. In junior jobs, the four fresh graduates are planned as one of each label, so "fresh graduate" never means "weak". In mid-level jobs the rubric caps them at 1.

**Writing rules**
- All resumes are new and invented. None is copied from the 300 Week 1 candidates, whose texts have at most 36 words and lack FastAPI, Flask, Django and Spring.
- Resumes contain no name, photo, gender, age, city or university.
- Skills use varied spellings such as `NodeJS` and `sklearn`.
- IDs are assigned after shuffling, so their order reveals nothing.

## 3. Evaluation slices and metrics

| Slice | Values | Pairs per value (dev / test) |
| --- | --- | --- |
| Experience | Fresh graduate (0 years) · experienced (1+) | 16 / 32 · 32 / 64 |
| Resume length | Short (up to 80 words) · long (200+ words) | 24 / 48 · 24 / 48 |
| Role family | Backend · Frontend · Data · AI/ML | 12 / 24 each |
| Hard negatives | Each of the three types | At least 8 in total |

Each job has 6 short and 6 long resumes, spread across the labels. No resume falls between 81 and 199 words.

**Main metric: mean NDCG@10 over the 8 test jobs,** the metric the project already plans to use. Gain is 2^label − 1, and tied scores share the average gain. With this label mix, random ordering already scores about **0.60**, so always show that floor beside the results.

**Slice metric: pairwise accuracy.** Take every two resumes for the same job with different labels, where the better one is in the slice. Report how often the ranker puts the better one first; a tie counts as half. For hard negatives, use the pairs where the *worse* resume is the hard negative. Always show the number of comparisons.

**Baseline.** TF-IDF cosine similarity between the job's title and skills and the raw resume text, using scikit-learn defaults. It is fixed before anyone opens the test split.

**The hybrid ranker beats keyword search only if both hold on the test split:**
1. Mean NDCG@10 is at least 0.03 higher.
2. NDCG@10 is higher on at least 7 of the 8 jobs. If the two rankers were equally good, that would happen by luck about 3.5% of the time.

Any slice where the hybrid ranker falls more than 0.05 below the baseline is reported next to the headline result, even if both conditions hold.

## 4. Freezing and versioning

```
data/golden/v1/
├── jobs.jsonl       # 12 jobs
├── dev.jsonl        # 48 labeled pairs, open for error analysis and tuning
├── test.jsonl       # 96 labeled pairs, final report only
├── SHA256SUMS       # one checksum per JSONL file
└── test_runs.jsonl  # log of every test run; not checksummed because it grows
```

One pair, wrapped here for reading (illustrative):

```json
{
  "pair_id": "G017", "job_id": "GJ01", "candidate_id": "GC017",
  "years_exp": 0, "raw_skills": ["python3", "Flask", "SQL"],
  "resume_text": "Built a course booking API with Flask and SQL ...",
  "label": 2, "label_a": 2, "label_b": 1,
  "hard_negative_type": null, "family": "backend",
  "experience_slice": "fresh", "length_slice": "short", "rubric_version": "1.0"
}
```

**Freeze steps**
1. Settle all labels and check the counts in section 2.
2. Write the files as UTF-8 with LF line endings, sorted by `pair_id`, with a fixed key order. The same content then always gives the same checksum.
3. Run `sha256sum jobs.jsonl dev.jsonl test.jsonl > SHA256SUMS` in the folder.
4. Commit, then tag the commit `golden-v1`.
5. Add a test that recomputes the checksums. `pytest` fails if one byte changes.

**Keeping the test split honest**
- **Separate jobs.** Dev and test share no job and no resume.
- **Tuning uses dev only.** Weights and settings come from the May validation applications and golden dev. The loader returns dev by default and needs an explicit `--final-test` flag for test.
- **Every test run is logged** with its date, commit, model version, checksum and scores. Each model version gets one run. Changing the model because of a test score uses up the holdout, so a new claim needs a new test split.
- **The ranker never receives the answers.** Labels, slices, trap types, core skill, main tool and substitutes go only to the scoring code and reviewers.

**Corrections.** A frozen version is never edited. A fix creates `v2` with a changelog and new checksums, and both rankers are run again. Scores from different versions are never compared.

## 5. Limits

- **A checksum proves the file did not change, not that nobody looked.** The repository is public, so the test split also depends on the run log and on discipline.
- **The set is small.** Eight test jobs can show a clear gain, not a subtle one. Slice results are warnings, not proof.
- **It measures fit to this rubric, not hiring success.** The resumes are synthetic, and the rubric and the ranker both look at required skills.
- **It ranks resumes for a job.** The planned API ranks jobs for a candidate, so this set tests the pair score, not the retrieval of the top 100 jobs.

## 6. Before building

- ~~Add `pytest` to `data/taxonomy.json`.~~ Done in release v1.0.0.
- Expect the "mentioned, not used" trap to hurt our own ranker. It handles "I want to learn FastAPI", but it remains the weakest slice in the [model card](../../MODEL_CARD.md#known-failure-slices).
- Find the second reviewer.
