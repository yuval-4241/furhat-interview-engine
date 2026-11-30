# evaluation/ — the No-Masking guardrail

| File | What it does |
|---|---|
| `guardrail.py` | No-Masking guardrail: flags style-bias language in the robot's generated lines |

The offline evaluator pipeline (evaluator, LangGraph graph, synthetic personas,
review queue, A/B and bias tests) and the question bank were removed on
2026-11-28: they were not used since the website went live (the website owns
the questions). They are in git history; the idea that remains is in
`docs/tasks/future_ideas.md`.
