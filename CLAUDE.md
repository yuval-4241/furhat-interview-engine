# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Conversation Engine — the Python Engine behind a Furhat social robot
job-interview training system (thesis project). It runs Live sessions from
the experiment website: small talk, interview questions, the robot's
emotional reaction to each answer (face + speech), and the friend debrief
(the reflection phase, where perspective-taking is measured). The **No-Masking
constraint is a hard methodology requirement**: everything the Engine judges
or says is about answer *content* only, never delivery style (tone, eye
contact, STAR structure, directness) — this is what `guardrail.py` and
`config.NO_MASKING_FLAG_PATTERNS` exist to enforce and audit. Every design
decision gets checked against this constraint.

The robot side is a separate Furhat Skill project (`furhat-emotion-study`,
Kotlin/JVM, the `interview-skill`), reached over a local HTTP bridge
(`furhat_client.py`).

The earlier offline evaluator pipeline (GOOD/NEUTRAL/BAD evaluator,
LangGraph graph, synthetic personas, review queue, A/B and bias tests) was
removed on 2026-11-28 (unused since the website); it is in git history, and
the idea that remains is in `docs/tasks/future_ideas.md`.

## Stack

- Python 3.10+
- LLM access via an OpenAI-compatible client (`llm_client.py`) — the lab GPU
  server, OpenAI, or OpenRouter. Models are split by task (`.env`):
  `LLM_JUDGMENT_MODEL` (emotion classifier, PE check, debrief grading; today
  `openai/gpt-5`) and `LLM_LINES_MODEL` (the robot's generated lines; today
  `google/gemini-3.8-flash`), `LLM_APPRAISAL_MODEL` (the interviewer layer's
  appraisal; today `google/gemini-3.8-flash`). Empty -> the session's model, as before.
- Data: pandas (the reflection table -> Excel), NumPy (listening gestures)
- Streamlit: `apps/gesture_review_app.py` (listening-gesture review)
- Experiment website: "Furhat Interview Lab" (frontend + DB only). Since
  2026-11-10 a Claude-built site on Supabase (`supabase_client.py`, PostgREST
  over `requests`, signs in as the `engine` user). The old Base44 app and
  its client were removed on 2026-11-28. Contract: the website
  repo's `ENGINE_INTEGRATION.md` and `migration/ENGINE_API.md`

## Commands

```bash
# Setup
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
export LAB_LLM_TOKEN="your_token"        # or set LLM_PROVIDER=openai + OPENAI_API_KEY

# .env is NOT auto-loaded by Python — load it into each new terminal
# (holds the Supabase sign-in and the model keys among others)
set -a; source .env; set +a

# Run the Engine worker (shortcut: type `engine` — an alias in ~/.zshrc that
# runs this in a subshell, so the .env keys don't stay in the terminal). It
# first starts the robot's local voice (scripts/voice_server.sh: BlueTTS on
# port 8767, in the background, skipped if already running; stop it with
# `pkill -f scripts/voice_server.py`)
(cd ~/Documents/GitHub/conversation_engine && scripts/voice_server.sh && source venv/bin/activate && set -a && source .env && set +a && python -m engine.engine_worker)
# To recreate the shortcut on a new machine, add to ~/.zshrc:
# alias engine='(cd ~/Documents/GitHub/conversation_engine && scripts/voice_server.sh && source venv/bin/activate && set -a && source .env && set +a && python -m engine.engine_worker)'

# Read-only check that the website connection works
python -c "from connectors import supabase_client as db; print(db.list_records('EngineHeartbeat'))"

# The researcher's tools after a session
python -m scripts.perspective <session_id>   # talk with the interviewer about the session
python -m scripts.lexicon                     # approve the synonym dictionary's pending phrases
```

To add an LLM model: see the ▶▶ ADD NEW LLM MODELS HERE ◀◀ block in
`config.py` (`LLM_PROVIDERS` / `LLM_MODELS`), and add it on the website
(admin → models) with the same `engine_key`.

```bash
# Run the automated test suite (399 passed, 7 skipped: conversation flow, engine
# worker, emotion classifier, guardrail, PE check, debrief, reflection table,
# interviewer layer, website clients, model registry, Furhat client, ...)
pytest tests/ -v

# Real-LLM smoke tests (skipped unless RUN_LLM_SMOKE=1; needs a model key)
RUN_LLM_SMOKE=1 pytest tests/test_llm_smoke.py -v
```

Beyond the automated suite, end-to-end verification is a Live session on the
robot, run by the researcher (never start the Engine from Claude).

## Architecture

**Folder layout (since 2026-11-17):** the modules below live in packages —
`engine/` (the Live session), `connectors/` (LLM, website DB, robot),
`evaluation/` (No-Masking guardrail), `scripts/` (run with
`python -m scripts.<name>`), `apps/` (Streamlit, `streamlit run apps/<name>.py`).
`config.py` and `prompts/` stay at the root. Import as `from engine import
small_talk`. Each folder's README lists its files.

One Main answer in a Live session (the interviewer layer also runs on the
scripted opening answers, except small talk in `config.NO_THOUGHTS_PHRASES`;
the face reaction is PBDI only):

```
participant's answer
   ├─ appraisal (interviewer layer: state, private note, follow-up probe?) ┐ in parallel
   └─ emotion classifier (face emotion + intensity + trigger)              ┘
        -> reaction line (what the robot says, from the same emotion)
        -> researcher's Approve -> robot face + speech
last turn: Debrief (the friend) -> extract_moments -> reflection table
```

- **`interviewer.py`** + **`interviewer_state.py`** (the interviewer layer,
  `config/emotion.yaml`) — per answer: an LLM content appraisal
  (`appraisal.py`) → 7 plain-named rules over 3 meters (first impression,
  values fit `po_fit`, trust) and 5 emotions → a follow-up probe for missing
  content and a private note (`expression.py`), written to
  `logs/<session>/emotion_trace.jsonl`. Only the probes reach the
  participant; the rest is logged (perspective conversation, reflection
  table). Simplified 2026-12-11/12 (personas, hire decision, job fit and more
  removed; see the top note of `docs/emotion_layer_plan.md`). Older traces
  are upgraded in one place, `interviewer.read_trace`.
- **`guardrail.py`** (#5 No-Masking guardrail) — `check_rationale()` scans
  text the Engine generates (the robot's lines, the classifier's trigger)
  for style-bias language from `config.NO_MASKING_FLAG_PATTERNS`; a flagged
  line falls back to a fixed one. Deliberately rule-based, not a second LLM
  call, so it stays fast and fully auditable.
  `GuardrailResult.style_leakage_score` is derived (`len(matched_patterns)`),
  never set independently, so it can't drift out of sync with the match list.
- **`emotion_classifier.py`** — `classify_emotion(question, answer_text,
  recent_emotions)`, one LLM call that sees only the question and answer.
  Picks one of `CORE_EMOTIONS` (Ekman's 7 plus EXCITED, BORED, SLEEPY) by
  the interviewer appraisal table (`prompts/interviewer_appraisal_prompt.py`),
  an intensity 2-3 and the `trigger` (what in the content caused it).
  `derive_valence()` (fixed emotion→valence table, after Schneider et al.
  2025) and `derive_arousal()` (from intensity) give the `(valence, arousal)`
  recorded on the turn. The reaction line is written from the same emotion,
  so face and speech can never contradict each other. See
  `docs/superpowers/specs/2026-08-16-emotion-first-classification-design.md`.
- **`supabase_client.py`** — the only file that talks to the lab website
  (`list_records`, `get_record`, `create_record`, `update_record`, `claim`;
  the Engine's code calls it as `db`). The website is frontend + DB only and
  never calls the Engine; the Engine polls by `status` and writes back.
  `claim()` is a compare-and-set on `{id, status}` so two Engine instances
  can't process the same Turn. Unlike `furhat_client.py`, it raises
  `LabDBError` / `RateLimited` — the polling worker must know a write failed.
- **`engine_worker.py`** — polling loop over the lab website, run by
  hand on experiment days (`python -m engine.engine_worker`, Ctrl+C to stop).
  Heartbeat runs on its own thread (a `/listen` blocks the main loop).
  Live sessions go to `conversation_flow` (`run_live_session`: turns run
  back to back unless the researcher pauses/ends the session); Simulation
  and Mock keep the typed-answer flow (`awaiting_engine` → proposal,
  `robot_reacting` → `done`). Since 2026-11-19 there is no per-turn PE
  question in any mode: perspective-taking happens only in the debrief
  (`docs/superpowers/specs/2026-11-19-move-pe-to-end-design.md`).
  Each proposal records `engine_model`. Polls every `WORKER_POLL_ACTIVE`
  (6 s) while a session is Running, `WORKER_POLL_IDLE` (20 s) when idle.
  Contract, status machine, MVP shortcuts and open questions:
  `docs/superpowers/specs/2026-11-02-base44-lab-app-integration-design.md`.
- **`conversation_flow.py`** — the Live turn state machine
  (`current_turn`, `advance`): the robot runs small talk, asks questions,
  listens, reacts, asks the PE question and gives feedback itself. Design:
  `docs/superpowers/specs/2026-11-04-autonomous-robot-conversation-design.md`.
- **`small_talk.py`**, **`acknowledgement.py`** — the robot's generated
  lines for the opening/closing and the acknowledgement after an answer.
  All go through
  `llm_line.py` (one shared LLM-line helper: call, clean, fall back to a
  fixed line). PE word lists and fallback lines await researcher review.
  Since 2026-11-17 the opening is the website's fixed script (Opening turns
  with `question_text`, `generated_by_engine` false): `small_talk.bridge()`
  adds a short reaction before each script line after the first, the line
  is said word for word, and answers go to the small-talk follow-ups. The
  acknowledgement after a main answer is 2-3 sentences.
- **`reaction_line.py`** — the sentence the robot says with its PBDI
  reaction: one LLM line (role "lines") from the classified emotion and the
  answer's content, in both speakers' grammatical gender. It never names
  the emotion (that would give away the PE answer) and never grades the
  answer; otherwise a fixed per-emotion fallback.
- **`listening_gestures.py`** + **`gesture_review_app.py`** — the robot's
  listening gestures (nods, head tilt, brow raise, slight smile) are
  generated offline by an LLM within an allowed range of "listening
  muscles" (`ALLOWED_PARAMS`), validated, de-duplicated (NumPy distance),
  and approved by the researcher on the robot (`streamlit run
  gesture_review_app.py`, plays each via the skill's `/gesture`). Kept
  gestures go to the skill's `src/main/resources/listening_gestures.json`;
  rebuild the skill to use them (built-in fallback set otherwise). Offline
  on purpose: content-driven listening gestures would be a hidden
  evaluation (No-Masking).
- **`pe_check.py`** — `grade_pe_answer(emotion, answer, trigger="")` grades the
  participant's PE answer as Correct / Partial / Wrong with an explanation,
  and separately grades their reason against the reaction's recorded
  `emotion_trigger` (`emotion_classifier` now returns it): Matches / Partly /
  No / Missing (empty when no trigger). Surprise words count as Partial for
  a Fear target (the Furhat face limitation, 2026-11-17).
- **`debrief.py`** — the friend debrief = the reflection phase, the last
  turn of every Live session (`phase` `Debrief`) and, since 2026-11-19, the
  only place for perspective-taking. The robot switches to the friend's
  face/voice (`config.FRIEND_FACE` / `FRIEND_VOICE`, never switched back);
  the friend (reflective listening + MI style) asks how it went (≤2 open
  follow-ups), brings up every reacted moment by its content
  (`moment_question`, ≤1 follow-up each), summarises (`summary`);
  `extract_moments()` grades what the candidate said per moment
  (`debrief_moments`); the reveal of what the interviewer felt (`reveal`)
  waits for the researcher's Approve (`awaiting_feedback`), then the friend
  says it and goodbye. Lines other than the summary/reveal never name a
  feeling. Specs: `2026-11-17-friend-debrief-pe-design.md`,
  `2026-11-19-move-pe-to-end-design.md`; literature:
  `docs/literature/reflective_listening_mi.md`.
- **`hebrew_gender.py`** — masculine/feminine Hebrew wording helpers, driven
  by the participant's and the robot's gender (`engine_worker.speech_context`).
- **`worker_common.py`** — `WORKER_ID`, `log`, `now`, shared by the worker
  and the flow.
- **`tests/fakes.py`** — `FakeLabDB`, `FakeRobot`, `heard`: shared test
  doubles (no network, no real robot).
- **`model_registry.py`** — `model_for_session(session)` returns the
  session's chosen model (the website owns the `LLMModel` list), falling
  back to `MODEL_DEFAULT` (warn once) if it is inactive, unknown, or the
  website errors; `RateLimited` propagates. `engine_worker.py` runs each session's
  turns inside `llm_client.model_override(...)`.
- **`furhat_client.py`** — `listen()` and `set_persona(character, voice,
  language)` talk to the interview-skill bridge; they never raise. `engine_worker.py` applies the Persona's `furhat_face` /
  `furhat_voice` once per Live session.
- **`interview-skill`** (in the separate `furhat-emotion-study` repo, branch
  `interview-skill`) — the Furhat skill to load for experiments. Hosts the
  HTTP bridge on `localhost:8765` (`/say`, `/react`, `/listen`, `/persona`,
  `/health`) and shares an `emotion-library` module with `EmotionSkill`
  (calibration study only; no longer hosts the bridge). Build with
  `interview-skill/rebuild.sh`.
- **`llm_client.py`** — the only file that imports `openai` directly. Every
  other module calls `llm_client.call_llm()`; swapping providers/backends
  only ever touches this file.
- **`config.py`** — central settings: models, `NO_MASKING_FLAG_PATTERNS`,
  file paths, the robot bridge and Live-session settings.
- **`prompts/`** — all prompt text (`prompts/README.md` indexes them).
  Prompts do not live inline in modules or in `config.py`.

**Methodology-locked content** (do not edit without flagging — see rules
below): `config.NO_MASKING_FLAG_PATTERNS`. It encodes a thesis-methodology
decision, not an implementation detail.

`docs/unified_architecture.md` is a historical gap analysis of the removed
evaluator pipeline; don't assume anything it describes exists.

## Rules for every session

- **Use `config.MODEL_FAST` while building/debugging** (`llama3.1-8b` on the
  lab server, `gpt-4o-mini` under `LLM_PROVIDER=openai`). Fast feedback
  matters more than quality during iteration. Switch to `MODEL_DEFAULT`
  only for real test passes.
- **Never use 70B+ models.** Too slow, blocks the shared GPU.
- **Never commit `.env` or hardcode `LAB_LLM_TOKEN`/`OPENAI_API_KEY`/
  `OPENROUTER_API_KEY`/`SUPABASE_KEY`/`ENGINE_PASSWORD`** — `config.py` reads them with
  `os.environ.get(..., "")`, default always empty.
- **Don't modify `config.NO_MASKING_FLAG_PATTERNS` without flagging it
  first** — it is a thesis-methodology decision, not a code decision.
- **Every design decision involves the researcher.** Before deciding any
  design question (what the robot says or shows, methodology, data,
  architecture), ask her one clear question with the options, what each
  trades off, and your recommendation, and wait for her answer. Whenever
  something needs her action, list the exact steps she has to do (commands,
  links, where to click), numbered.
- **Prefer a simple architecture and simple code.** Choose the simplest
  design that does the job: few moving parts, small functions, plain data,
  no abstraction or configurability until it's needed. When two approaches
  both work, recommend the simpler one and say why.
- **Every academic paper you use must be recorded.** When a paper backs a
  decision, a design, a feature list or anything written for the thesis,
  add it to the literature files (`docs/literature/` — e.g.
  `literature_review.xlsx` or the topic review such as
  `vocal_emotion_features.md`) or to the Notion table "thesis paper using
  in code"
  (https://app.notion.com/p/thesis-paper-using-in-code-41b0701ff8ee8009828ef5ac7705f21c), with: which
  paper (authors, year, title, venue, link) and **for what purpose** it was
  used here. A paper that isn't recorded may not be cited.
- **Where things are:** `docs/README.md` maps every document (design docs,
  plans, backlog, literature, website prompts); `prompts/README.md` indexes
  every LLM prompt. Paper PDFs: `~/Documents/Workspace/University/תואר שני/מאמרים/`
  (by topic). Large data this project needs stays inside it, gitignored:
  `data/external/` (MIT, Kaggle), `data/הקלטות-יובל/`. The website repo:
  `~/Documents/Workspace/University/lab-website/furhat-insight-lab`.
- Current day-by-day task list and progress live in `PROJECT_PLAN.md`
  (week-by-week plan) and `SESSION_LOG.md` (running log, "resume from here"
  notes) — check those for what's already built vs. up next, rather than
  relying on any task list baked into this file.

## If something doesn't work

Report in this exact format — do not guess at the root cause, list options:

**Possible causes:**
- (bullet each plausible cause)

**Possible fixes:**
- (bullet each fix option, tag with effort: low/medium/high)

## End of session

Stop and report:
- what ran successfully
- the test suite result (passed / skipped / failed)
- exact next step for next session

## Learning and Interview-Preparation Mode

I am using this project both to build a working solution and to prepare
for technical job interviews. One job requirement I'm preparing for
specifically needs: Python, Pandas, NumPy, SciPy.

Involve me actively in development rather than completing everything
without my participation.

### How to work with me

1. Before an important technical or implementation decision, explain the
   available options in simple English and ask me to choose.

2. When using Python, Pandas, NumPy, SciPy, or another important library:
   - Explicitly say which library is being used.
   - Explain why it fits this task.
   - Explain the main functions/classes/data structures involved.
   - Show the relevant code and walk through how it works.
   - Point out details useful in a technical interview.
   - Mention reasonable alternatives and why we did/didn't choose them.

3. Give me small learning tasks during the project:
   - Ask me to predict what a piece of code will do.
   - Ask me to choose between two implementation approaches.
   - Ask me to explain a function in my own words.
   - Direct me to inspect a specific file/function/output/doc section.
   - Ask me to implement a small, manageable part before doing it yourself.

4. Don't make this overwhelming:
   - One focused question at a time.
   - Simple, clear English.
   - Break complex implementations into small steps.
   - Separate essential knowledge from optional advanced details.

5. After implementing an important feature, give a short learning summary:
   - What we implemented.
   - Which Python tools/libraries we used, and why.
   - What I should understand for an interview.
   - One possible interview question about this implementation.

6. Don't ask my input on trivial choices (formatting, obvious variable
   names, routine boilerplate). Ask about decisions with educational or
   architectural value.

Balance active learning with steady progress toward a correct, clean,
tested, maintainable implementation.
