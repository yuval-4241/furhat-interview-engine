# Interviewer emotion layer + Perspective Conversation — plan

> **2026-12-11:** after the researcher's paper review (frieder2016,
> graves_karren1992, papalia2024, wilhelmy2016, judge_bretz1992, moy2006,
> bangerter2023 rejected), the personas, `confidence`, the hire decision
> (`score`/`decide`, `hire_threshold`), the signaling modes, `sell_role`,
> `gather_evidence`, `effective_interviewer` and Perspective Conversation §6
> were removed. The 5 company values stay.
> **2026-12-12** (simpler architecture, researcher decisions): job fit
> (`pj_fit`), `competence_impression` and the skills check; the emotions
> interest, confusion, trust, enthusiasm, aversion and disdain; the first
> impression's weight (`initial_weight`); the per-turn cap; the tone check; the
> rules `ethics_violated`, `belittles_others` and `interest_in_company` (never
> fired in the logged sessions); perspective §6 (biases). Rules lost their
> A/C/D letters. Left: 3 meters, 5 emotions, 7 rules, the probes, the note and
> the perspective conversation (6 sections). Sections below that describe the
> removed parts are history.

Date: 2026-11-19. Status: **built 2026-11-19** after the researcher's
decisions (section 5): `engine/appraisal.py`, `engine/interviewer_state.py`,
`engine/expression.py`, `engine/interviewer.py`, `engine/perspective.py`,
`scripts/perspective.py`, `prompts/appraisal_prompt.py`, `config/emotion.yaml`,
tests (`test_interviewer_state.py` with the 7 fixtures, `test_interviewer.py`,
`test_perspective.py`, flow probes). Live in Live sessions on Main questions;
not yet in Simulation/Mock. Not run on the robot yet.
Realises backlog Task B in `docs/tasks/2026-11-17-feedback-agent-and-interviewer-agent.md`.

## 1. What exists today (Step 0 map)

| Spec asks about | Where it is now |
|---|---|
| Interviewer prompts | `prompts/`: `small_talk_prompt.py` (opening/closing, bridge, follow-ups), `acknowledgement_prompt.py` (non-reaction Main answers), `reaction_line_prompt.py` (the spoken reaction), `interviewer_appraisal_prompt.py` (emotion ↔ content appraisal, 2026-11-19), classifier prompt inline in `engine/emotion_classifier.py`; `evaluator_prompt.py` is methodology-locked |
| Assembly | each `engine/*.py` module formats its prompt; `engine/llm_line.py` calls the LLM; `engine/conversation_flow.py` drives the turn |
| Existing "emotion" output | per PBDI turn only (1–2 per session): `target_emotion` (10 face-displayable emotions), `intensity`, `valence`, `arousal`, `emotion_trigger`, `engine_rationale`; written to the website's `turns` table; researcher approves before the robot shows it |
| Per-turn hidden reasoning / logging | evaluator rationale + trigger on PBDI turns; `data/run_log.jsonl` for the batch pipeline only; no per-turn interviewer state, no `logs/` folder |
| Response timing | **not available**: the robot returns only the recognised text; `answer_submitted_at` is when the Engine saved it, not when speech started. Would need the skill's `/listen` to report speech-onset time |
| Literature | `docs/literature/` (`interviewer_judgment.md` already has Cable & Judge 1997, Kristof-Brown 2000; `reflective_listening_mi.md`; `vocal_emotion_features.md`; `literature_review.xlsx`) + the Notion table. No `docs/LITERATURE.md`: the spec's entries go to a new topic file `docs/literature/interviewer_emotion_layer.md` (keys as given, `[VERIFY]` kept) |
| End-of-interview conversation | the friend's reflection phase (`engine/debrief.py`, built 2026-11-19): reacted moments, participant's PE, the reveal after the researcher's approval |

## 2. Proposed architecture ("two minds", backlog option B3)

```
candidate answer
   │
   ├─► APPRAISAL (judgment model, one structured call)          logged only
   │      response form, S-A-R presence, fit evidence, trust cues,
   │      triggers  →  rule engine (config/emotion.yaml, [DESIGN] deltas, ±cap)
   │      →  hidden STATE (9 vars) + FELT EMOTIONS (7 labels) + NOTE
   │      →  logs/<session>/emotion_trace.jsonl
   │
   ├─► EXPRESSION policy: signaling mode + behaviors (probe / sell / distance)
   │      →  next interviewer line (follow-up probe or acknowledgement)
   │      →  consistency check (tone vs. logged emotions) → regenerate or warn
   │
   └─► (PBDI turns) displayed face emotion = mapped from FELT EMOTIONS  ← Q2
after the interview:
   PERSPECTIVE CONVERSATION from the trace + notes only → debrief.json  ← Q5
```

Rules are plain Python over the appraisal JSON (inspectable, testable); the
LLM only extracts evidence and writes lines. Numbers live in
`config/emotion.yaml`.

## 3. Rule → tag table (as specified; ⚠ = conflicts, section 5)

| Rule / element | Tag | Status |
|---|---|---|
| State vars `competence_impression`, `liking` kept separate | [LIT: barrick2010] | ok |
| `initial_impression` from fluency, energy, clarity | [LIT: barrick2012] | ⚠ C1 (delivery) |
| `initial_weight` decays | [LIT: swider2016]; curve [DESIGN] | ok if C1 resolved |
| `pp_spark`, Airport Test | [LIT: rivera2012]; switch [DESIGN] | ⚠ C6 (bias) |
| `po_fit` from values in stories | [LIT: cable_judge1997] | ok (content) |
| `pj_fit` vs `po_fit` separate | [LIT: kristof_brown2000] | ok (content) |
| `trust` from specifics / admitted mistakes | [LIT: roulin2014] | ok (content) |
| `confidence` + decision threshold | [LIT: frieder2016]; threshold [DESIGN] | ok |
| 7 felt-emotion labels, ±0.15 cap, triggers | [DESIGN] | ⚠ C2 (face/PE set) |
| A. response form classification | [LIT: bangerter2014] | ⚠ C1 (structure) |
| A. S-A-R check + targeted probes | [LIT: bangerter2023], [LIT: brosy2020] | ⚠ C1 (STAR), C3 (probes) |
| B. delay / hedging / disfluency → confidence, impatience | [LIT: brosy_thesis]; text proxy [DESIGN] | ⚠ C1 (delivery), C8 (no timing) |
| C. polished/vague → skepticism | [LIT: roulin2014] | ok if judged on content (vagueness of facts), not style |
| D. interest in company / agreement → po_fit | [LIT: higgins_judge2004] | ok (content) |
| Expression table (selling, distance, probes, humor) | [LIT: dougherty1994], [LIT: wilhelmy2016], [LIT: roulin2014], [LIT: frieder2016] | ⚠ C3, C7 |
| Consistency check | [DESIGN] | ok |
| Personas Charmer/Examiner/Harmonizer/Challenger | labels [LIT: papalia2024] (practitioner); weights differ [LIT: graves_karren1992]; vectors [DESIGN] | ⚠ C4 |
| Charmer/Challenger hold gut judgments | [LIT: highhouse2008] | ok |
| Think-aloud notes | [LIT: zhao2023]; decision-from-notes [DESIGN] | ok |
| Perspective Conversation sections 1–8 | per spec | ⚠ C5 |

## 4. Files (expected, once decisions are in)

New: `engine/interviewer_state.py` (state, rules, caps), `engine/appraisal.py`
(the structured LLM call), `engine/expression.py` (signaling mode, behaviors,
consistency check), `engine/perspective.py` (Perspective Conversation +
`debrief.json`), `prompts/appraisal_prompt.py`, `prompts/perspective_prompt.py`,
`config/emotion.yaml`, `docs/literature/interviewer_emotion_layer.md`,
`tests/fixtures/*.json` (the 7 scripted candidates), tests per module.
Changed: `engine/conversation_flow.py` (call the layer every Main answer; probes;
trace writing), `engine/reaction_line.py` / `acknowledgement.py` (take the
expression plan), possibly the website (persona style field, trace view).

## 5. Conflicts — need the researcher's decision before building

- **C1 — No-Masking (the main one).** The thesis's hard constraint (CLAUDE.md,
  `guardrail.py`, `config.NO_MASKING_FLAG_PATTERNS`) is that the interviewer
  judges answer *content* only, never delivery — and "STAR structure",
  "flat affect", "lacked enthusiasm" are explicitly on the forbidden list.
  The spec makes delivery move the state: fluency/energy/clarity →
  `initial_impression`; delay, hedging, disfluency → `confidence`/`impatience`;
  story form and S-A-R completeness → `competence_impression` and penalties.
  For autistic adults these are exactly the cues the bias literature warns
  about (Whelpley 2022; Norris 2024 in `interviewer_judgment.md`).
  Options: (a) **content-only version** — drop rule B and the delivery part of
  `initial_impression`; keep S-A-R only as *content presence* ("did they say
  what they did / how it ended?") that triggers a probe, never a penalty;
  (b) build the spec as written as a separate experimental condition, with a
  thesis-level justification; (c) log delivery cues but never let them move
  the state (data for analysis only).
- **C2 — Which emotions the robot shows.** The face library and the PE task
  use 10 emotions (HAPPINESS … SLEEPY; CALM removed). The spec's 7 felt labels
  (interest, warmth, enthusiasm, trust, skepticism, confusion, impatience) are
  not face gestures. Options: (a) felt labels stay internal; the shown emotion
  is mapped from them (e.g. enthusiasm→EXCITED, warmth→HAPPINESS,
  confusion→SURPRISE, impatience→BORED, skepticism→?) [DESIGN]; (b) replace
  the shown set (new face gestures, new PE word lists — large).
- **C3 — Probes change the interview structure.** Today a Main question gets
  one answer, then an acknowledgement or a reaction; the spec adds follow-up
  probes on Main questions. More turns per session, and every participant gets
  a different number of questions (comparability).
- **C4 — "Persona" already means something.** The website's Persona = face +
  voice (Noa, Daniel). The spec's interviewer styles would be a new field
  (e.g. `Persona.interviewer_style`, website + DB change) — or one fixed style
  for all participants (comparability).
- **C5 — Who talks after the interview.** The spec's Perspective Conversation
  is the *interviewer* explaining its own view; today's end phase is the
  *friend* (reflection + the participant's PE + the reveal). Options: (a) the
  interviewer's perspective replaces the friend's reveal; (b) it comes after
  the friend; (c) it is a researcher-only mode (the "me" in the spec), not part
  of the participant's session.
- **C6 — Similarity bias.** `pp_spark` / the Airport Test reward similarity to
  the interviewer — a known source of bias against autistic candidates.
  Default `similarity_bias: off`?
- **C7 — The rules agreed today.** 2 compliments per interview, restrained
  sentence 2, the appraisal table, researcher approval of each reaction. The
  spec's "selling the company", humor and warmth signals would interact with
  these; which wins?
- **C8 — Timing data.** Response delay needs the skill to report when speech
  started (small skill change). Without it the spec's fallback is a text proxy
  (hedging) — itself a delivery cue (C1).

### Decided by the researcher (2026-11-19)

- **C1 → (a) content only.** Rule B and the delivery part of
  `initial_impression` are dropped; delivery (hesitation, fluency, energy,
  delay) never moves the state or the reply. S-A-R stays only as *content
  presence* ("did they say what they did / how it ended?") → one targeted
  probe; a missing concrete example lowers the impression only after the
  probe. Response form is used the same way (no example → probe), never as a
  structure penalty. C8 (timing) is therefore not needed.
- **C2 → (a) internal labels + a face mapping.** The 7 felt emotions stay
  internal and logged; the shown face emotion (one of the 10) is derived by a
  mapping table [DESIGN] for the researcher to approve. Face library and PE
  task unchanged.
- **C5 → (a) researcher-only.** The Perspective Conversation is a research
  tool run after the session from the trace + notes (+ `debrief.json`). The
  participant's session is unchanged (the friend stays to the end).

- **C3 → at most 3 follow-up probes per Main question**, only for missing
  content (what *you* did / how it ended / a concrete example).
- **C4 → one style for all: Examiner.** The other three (Charmer, Harmonizer,
  Challenger) are kept as documented weight vectors in `config/emotion.yaml`,
  not used in sessions; tests use them to show the same transcript yields
  different decisions [LIT: graves_karren1992].
- **C6 → `similarity_bias: off`** by default (switchable for a later condition).
- **C7 → today's rules win**: 2 compliments per interview, restrained
  sentence 2, the appraisal table, researcher approval of each reaction. The
  layer changes *what is asked* (probes) and *what is logged*; the spoken tone
  of acknowledgements/reactions stays as decided. The face emotion stays the
  classifier's (appraisal table) until the researcher approves the C2 mapping
  table; meanwhile the mapped emotion is logged next to it.
- **2026-11-29 → every answer type is treated the same.** The response form
  no longer changes any value: the story bonus (`A.story`), the extra
  self-description penalty (`A.self_description_after_probe`) and the
  confusion for a story's missing action / result (`A.sar_missing_*`) were
  removed. The probes stay (what *you* did / how it ended for a story, a
  concrete example for the other types); the only group-A value change left is
  `A.no_example_after_probes`, the same for every non-story type. The response
  form is still extracted and logged (it chooses which probe to ask).
- **2026-11-29 → the interviewer thinks after every answer, not only Main.**
  The interviewer layer (appraisal + rules, the interviewer's "emotion" =
  its thoughts) also runs on the scripted opening answers (about yourself,
  interest in the role, strength, something to improve), with probes like a
  Main question. Skipped: small talk, recognised by the phrases in
  `config.NO_THOUGHTS_PHRASES` ("מה שלומך", "מה קורה", "איך הייתה הדרך"…), the
  Closing and the friend debrief. The face expression stays on PBDI questions
  only (it takes time). Since the opening answers come first, the initial
  impression now forms from them.
- **2026-11-29 → `liking`, `pp_spark` and `warmth` removed**, with the
  shared-hobby rule (`D.shared_interest`) and the `similarity_bias` switch
  (C6). None of them could move while similarity was off. The state has 7
  values and the interviewer 11 internal emotions; HAPPINESS is still reached
  through the `trust` emotion.
- **Company values (P-O)** — five, researcher-approved, grounded in
  `docs/literature/interviewer_emotion_layer.md` (Company values section):
  honesty & integrity; responsibility & reliability; concern for others &
  cooperation; fairness; achievement & learning. **P-J**: the capability the
  question asks about (problem solving, responsibility, learning…) — no fixed
  job description.

- **Face (C2, final, 2026-11-19):** the face stays the classifier's
  (appraisal table, all 10 emotions). The 7 internal emotions drive the log,
  the probes and the Perspective Conversation; the face mapping is logged only.
- **Internal emotions extended (researcher requests 2026-11-19) [DESIGN]:**
  irritation→ANGER (a values violation), disappointment→SADNESS (a capability
  gap / no example after a probe), disdain→CONTEMPT (`belittles_others`),
  aversion→DISGUST (an honesty violation), disengagement→SLEEPY (`off_topic`);
  the logged mapping now reaches all 10 face emotions. Face rules [DESIGN]: a
  negative emotion that rose wins over positive ones, the most specific first
  (aversion > disdain > irritation > disappointment > skepticism >
  disengagement > confusion > impatience). Live check on five answers matched
  the appraisal table (CONTEMPT, DISGUST, ANGER, SLEEPY, EXCITED).
- **Appraisal model:** Gemini 3.8 Flash (`LLM_APPRAISAL_MODEL`), ~2.5 s.
- **Probes:** only when content is missing, at most 3 per question, none if
  nothing is missing; wording kept.
- **Rule D interest_in_company:** kept, genuine interest only — flattery or
  agreeing with the interviewer doesn't count (higgins_judge2004's evidence is
  about ingratiation).

## 6. Open questions

- The spec's `hesitant` fixture expected confidence to fall; under C1 the
  test asserts the opposite (delivery never moves the state).
- Haptonstahl (1998) — perceived similarity on achievement, fairness,
  honesty and concern for others predicted P-O fit — is relevant to the
  company values but not yet recorded; add only if the researcher wants it.

- The EMAD internal-state note (mentioned with the MI note) may overlap with
  the state model; not received yet.
- `[VERIFY]` entries (bangerter2023, brosy2020, brosy_thesis,
  higgins_judge2004) need checking before the thesis cites them.
- papalia2024 is a practitioner book: fine for labels, not for any rule.
- Org value profile and job description (needed for P-O / P-J fit): one fixed
  fictional company and role for all sessions?
