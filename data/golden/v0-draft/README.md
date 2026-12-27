# Golden set v0 (draft)

144 invented resume-job pairs (12 jobs × 12 resumes) that follow the
[golden set specification](https://github.com/azmy1-wq/resume-matcher-ai/pull/4).

> **The labels are provisional.** An AI assistant (Claude) wrote the resumes and labeled
> them. The specification requires two human reviewers, so this is not the final `v1`, and
> scores measured on it are preliminary.

- `label` comes from the rubric's decision steps, applied to `label_facts`: core skill shown,
  main tool or substitute shown, how many of the four required skills are shown, and proof of
  use. The facts were written by hand with each resume, not computed by the matcher. The
  files were committed before any ranker was run on them.
- `label_a` and `label_b` are empty, waiting for the two reviewers. Hide `label`,
  `label_facts` and `hard_negative_type` from them.
- The same author wrote the resumes and the matcher, so some bias is possible.
- Long resumes reach 200 words with neutral sentences drawn from a shared pool of 14.
- 36 fresh graduates are sparse (at most 3 recognized skills), above the planned 24.

`dev.jsonl` has 4 jobs (48 pairs) and `test.jsonl` has 8 (96 pairs). `test_runs.jsonl` logs
every scoring of the test split.
