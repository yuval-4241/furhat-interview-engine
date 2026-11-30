# data/ — inputs and working data

Large datasets are here but gitignored: `external/` (MIT raw + processed, Kaggle) and `הקלטות-יובל/` (recordings).

| File | What it does |
|---|---|
| `listening_gestures_candidates.json` | Generated listening gestures, before review |
| `listening_gestures_review.json` | The researcher's keep/drop decisions on them |
| `external/` | External datasets (MIT, Kaggle) and real answers — gitignored |
| `sessions/` | The interviewer layer's per-session trace — gitignored |
| `run_log.jsonl, review_queue.jsonl, technical_log.jsonl` | Archive: logs of the removed evaluator pipeline and the earlier demo (no longer written) — gitignored |
