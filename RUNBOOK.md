# Rollback runbook: resume matcher

Use this when the ranking looks wrong or the server fails after a release. The switch `MATCHER_MODE=deterministic_only` turns off the ML layer (TF-IDF) and any LLM call. Skill matching, missing skills and the API stay online.

**If you are not sure, roll back first and investigate after.** Nothing is lost, and undoing it takes the same steps.

## Roll back in 30 seconds

You need a terminal on the server (Linux or macOS), in the repository folder, with the virtual environment active.

**1. Stop the server**

```bash
pkill -f "uvicorn matcher.api.app:app"
while pgrep -f "uvicorn matcher.api.app:app" > /dev/null; do sleep 0.2; done
```

**2. Start it with the ML and LLM layers off**

```bash
MATCHER_MODE=deterministic_only nohup uvicorn matcher.api.app:app --port 8000 --timeout-graceful-shutdown 5 >> matcher.log 2>&1 &
```

**3. Check the mode**

```bash
curl -s --retry 20 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/healthz
```

You must see `deterministic_only`:

```json
{"status":"ok","mode":"deterministic_only","model_version":"deterministic-v1.2.0"}
```

The API is down between steps 1 and 3, for 1 to 3 seconds in our rehearsals.

## Verify that matching works

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/match \
  -H "Content-Type: application/json" \
  -d '{"candidate_resume": "BSCS grad skilled in Python, SQL, FastAPI, Git...", "candidate_years_exp": 1.5, "job_title": "Junior AI Engineer", "required_skills": ["python", "fastapi", "sql", "docker"], "preferred_skills": ["pytest", "redis"]}'
```

| Check | Expected |
| --- | --- |
| `score` | `60.3` (it is `59.8` in hybrid mode) |
| `matched_required` | `["fastapi","python","sql"]` |
| `missing_required` | `["docker"]` |
| `model_version` | `deterministic-v1.2.0` |
| Errors in the log: `grep -c ERROR matcher.log` | The number does not grow |

Then tell the recruiters: **scores from the two modes must not be compared.** Score every candidate for a job again before ranking them together.

## If it does not work

| What you see | What to do |
| --- | --- |
| Step 1 does not finish in 10 seconds | Press Ctrl+C, run `pkill -9 -f "uvicorn matcher.api.app:app"`, then step 2 |
| `/healthz` still says `hybrid` | The old server is still running, or something else restarted it. Repeat steps 1 to 3. |
| No answer from `/healthz` | Read `tail -20 matcher.log`. "Address already in use" means that step 1 did not stop the server. |
| Safe mode runs, but the results are still wrong | The fault is in code that both modes share. Go back to an older version, below. |

A mistyped mode also starts in `deterministic_only`, and the log says so.

### Go back to an older version

Replace `<good-commit>` with the last commit that worked (`git log --oneline`). Do step 1 first.

```bash
git switch --detach <good-commit>
pip install -r requirements.txt
```

Then do steps 2 and 3. Versions older than the switch ignore `MATCHER_MODE`, and their `/healthz` shows no `mode`.

## Return to normal

Do this once the cause is fixed and `pytest` passes. Do step 1, then:

```bash
MATCHER_MODE=hybrid nohup uvicorn matcher.api.app:app --port 8000 --timeout-graceful-shutdown 5 >> matcher.log 2>&1 &
```

`/healthz` must say `hybrid`, and the test request must score `59.8`. Score the open jobs again, and write down what happened, when, and why.

## Check the alerts

The thresholds are explained in the [model card](MODEL_CARD.md#3-production-drift-alerts). Nothing runs these checks automatically yet. Each one reads the last 500 matches in `matcher.log`.

**1. `unknown_skill_rate`, limit 15%**

```bash
grep -o 'unknown_job_skills=[0-9]*/[0-9]*' matcher.log | tail -500 | awk -F'[=/]' '{u+=$2; n+=$3} END {printf "%.1f%%\n", 100*u/n}'
```

**2. `score_distribution` PSI, limit 0.20**

```bash
python scripts/model_card_metrics.py --psi-from matcher.log
```

**3. `p95_latency`, limit 200 ms** (time in the matcher, without the network)

```bash
grep -o 'latency_ms=[0-9.]*' matcher.log | tail -500 | cut -d= -f2 | sort -n | awk '{a[NR]=$1} END {print a[int(NR*0.95+0.999)] " ms"}'
```

| Alert | Roll back? |
| --- | --- |
| Unknown skills | **No.** Both modes use the same taxonomy, so add the skills to `data/taxonomy.json` and restart. |
| PSI | **Yes, if it started with a release.** If the applicants changed, the model is not broken: investigate first. |
| Latency | **Yes, if server load does not explain it.** Safe mode only removes the TF-IDF step, so a slow machine stays slow. |

## What the switch changes

| | `hybrid` | `deterministic_only` |
| --- | --- | --- |
| Required / preferred skills / experience | 55 / 20 / 10 points | 64.7 / 23.5 / 11.8 points |
| TF-IDF similarity | 15 points | Off. scikit-learn is not loaded. |
| LLM career tips | Optional | Off. The offline tips are used. |
| Matched and missing skills, review flags | Yes | Yes, the same |
| NDCG@10 / Precision@5, dev split | 0.969 / 0.850 | 0.964 / 0.800 |

On 1,200 synthetic applications, scores move by 2.1 points on average (from -6.1 to +9.4), and 37 change side at a shortlist score of 55.

**Rehearsed** on 27 December 2026 on a local Linux server. The project has no production server yet, so repeat the rehearsal there, and adapt steps 1 and 2 if systemd or Docker manages the process.
