# Brief: latency and monthly cost of career tips

26 December 2026 · Author: [azmy1-wq](https://github.com/azmy1-wq)

**Recommendation.** Score all 20 listed jobs with the local matcher, and call the LLM only when a candidate opens a job, with a shared cache in front of it. At 100,000 page views a month, the LLM bill falls from **$570.00 to $31.35 (-94.5%)**, and the job list no longer waits for an LLM.

The matcher exists and was measured. The LLM tip on click and its cache are a design: the API does not serve tips yet.

## 1. Measured local latency

100 requests to `POST /api/v1/match`, sent one at a time over local HTTP to a running server. Each uses a different random pair from our synthetic candidates and jobs.

| Measured (100 timings each) | p50 ms | p95 ms | p99 ms |
| --- | --- | --- | --- |
| **One match** | **3.5** | **4.1** | **5.6** |
| One match, 4,000-character resume | 5.4 | 6.0 | 6.1 |
| Page of 20 jobs, 20 requests in a row | 66.1 | 71.2 | 72.6 |

- **Stability.** This is the first of five runs. Across all five, one match had a p95 of 3.7 to 4.1 ms and a p99 of 3.8 to 5.6 ms. With 100 timings, p99 is the second slowest request, so it moves the most.
- **Against the reference.** The p95 is under the brief's ~12 ms, but on a different machine: 4 cores of a 2.1 GHz Intel Xeon, Python 3.13. A small VPS may be slower, and real users add network time.
- **Capacity.** The API scores one job per request, so 100,000 pages are 2,000,000 matches a month. At 3.5 ms each, that is about 2 hours of work a month. Traffic peaks were not tested.

Reproduce it with `python scripts/benchmark_latency.py`.

**What the candidate waits for** (LLM figure from the brief, not measured: ~900 ms p95 per call)

| | Job list | Opening a job |
| --- | --- | --- |
| Naive, LLM for all 20 jobs | At least one LLM call if all 20 run in parallel, up to ~18 s in a row | Already loaded |
| Tiered | ~71 ms p95, no LLM | Cache hit: no LLM wait. Miss: ~900 ms p95, for the tip only |

## 2. Monthly cost, before and after

One LLM call costs 900 × $0.15/1M + 250 × $0.60/1M = $0.000135 + $0.000150 = **$0.000285**.

| | (a) Naive eager LLM | (b) Tiered lazy LLM + cache |
| --- | --- | --- |
| Tips needed | 100,000 × 20 = 2,000,000 | 100,000 × 2 = 200,000 |
| Served from cache | 0 | 45% = 90,000 |
| Paid LLM calls | 2,000,000 | 110,000 |
| **LLM cost** | **$570.00** | **$31.35** |
| VPS | $25.00 | $25.00 |
| **Total per month** | **$595.00** | **$56.35** |

The total falls by $538.65 a month, or 90.5%. Calling the LLM only on click does most of it, from $570.00 to $57.00. The cache then saves another $25.65.

The 45% hit rate is an assumption, so it should be logged from day one. The plan does not depend on it: the LLM bill is $57.00 at 0%, $31.35 at 45% and $17.10 at 70%.

## 3. Cache key and safety rules

The key is `sha256(normalized_skills + job_id + model_version)`. Taken literally, it misses some changes, so each part is defined precisely:

| Part | What goes in | Why |
| --- | --- | --- |
| `normalized_skills` | Sorted, unique skill IDs from our taxonomy | `NodeJS` and `node.js` share an entry, in any order. No free text gets in. |
| `job_id` | Job ID plus a hash of its title and skill lists | Editing a job keeps its ID, so the ID alone would serve old advice. |
| `model_version` | Matcher, taxonomy, prompt and LLM versions | Changing the prompt or the LLM changes the advice, even if the matcher stays the same. |

```python
parts = [sorted(set(skills)), f"{job_id}@{job_hash}", f"{matcher}|{taxonomy}|{prompt}|{llm}"]
key = hashlib.sha256(json.dumps(parts).encode()).hexdigest()
```

JSON keeps the parts separate. Joining them as plain text could give two different inputs the same key.

### When a cached tip stops being valid

| Event | What happens |
| --- | --- |
| Candidate's skills change | New key, so a new tip |
| Employer edits the job's title or skills | New job hash, so a new tip |
| Matcher, taxonomy, prompt or LLM changes | New version, so every tip is renewed |
| Job closes | The API refuses the job before it looks in the cache |
| Harmful or wrong advice is found | Delete the entry, or raise the prompt version to drop all of them |
| 30 days pass | The entry expires. This also clears entries under old keys. |

### Keeping one candidate's data away from another

Two candidates with the same skills share an entry on purpose, so nothing personal may reach it.

1. **The prompt for a cached tip uses only what is in the key:** skill IDs and the job. **Today's `generate_feedback` also sends the cleaned resume, and its redactor does not remove names.** Caching it as it is could show one candidate's name or history to another, so the resume must leave that prompt first. The cost is a less personal tip.
2. **Check before storing.** Only replies that pass the output contract (no PII, links, ratings or invented skills) are stored. Errors and offline fallback tips are not, so a short LLM outage does not last 30 days.
3. **Store the tip only.** No candidate ID, resume or score. The score is always computed live. A hash is not anonymization: a list of skills can be guessed, so keys stay out of public URLs and logs.
4. **Check access first.** The API confirms that the candidate may see the job before the lookup, and sends `Cache-Control: private, no-store` so that no proxy keeps the page.

If the LLM or the cache is down, the candidate still gets the score and the offline tip. When several candidates miss the same key at once, one call is made and the others wait for it.

**Before launch:** remove the resume from the cached prompt, add the tip route and the cache, and test that two candidates with the same skills never see each other's data.
