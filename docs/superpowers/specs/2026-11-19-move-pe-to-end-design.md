# Perspective-taking moves to the end: one reflection phase — design

Date: 2026-11-19. Status: **built 2026-11-19** (Engine + website, tests
pass); the live run on the virtual robot is still to do.
Literature: `docs/literature/reflective_listening_mi.md` (the researcher's
note on reflective listening and MI, with its sources).
Repos: `conversation_engine` (Engine), `furhat-insight-lab` (website).
Builds on `2026-11-17-friend-debrief-pe-design.md`, whose "Future" section
already anticipated moving the PE feedback to the end, inside the friend
conversation.

## 1. Intent

During the interview the robot keeps **reacting** emotionally (face + voice +
reaction line) and keeps **recording** each reaction. It no longer stops to
ask "what did I feel?" after each reaction. All perspective-taking happens
once, at the end, in the friend debrief, which becomes a **reflection
phase**: the friend helps the participant look back at the interview,
notice the interviewer's reactions and think about why they happened. The
friend talks in a reflective-listening (Rogerian) and Motivational
Interviewing (MI) style. The website makes the start of this phase obvious.

## 2. What exists today (read 2026-11-19)

- **Reactions are rare by design:** only PBDI questions get an emotional
  reaction — **2 per Full interview, 1 per Short** (`interviewPlan.js`
  `COUNTS.pbdi`). Every other Main question gets a content-only
  acknowledgement.
- **The "Emotion Log" is not a table.** It is these turn fields, written by
  the Engine: `target_emotion`, `intensity` (2–3), `valence`, `arousal`,
  `emotion_trigger` (one content sentence: what in the answer caused it).
  There is no dominance (D) value today, so "VAD" is really VA.
- **Per-turn PE (Live), `conversation_flow.py`:** researcher approves the
  proposal → `robot_reacting` (`_react`: reaction + `PE_QUESTION`) →
  `pe_listening` (`_listen_pe`) → `engine_processing` (`_grade_pe`:
  `pe_check.grade_pe_answer` + `pe_feedback`) → `awaiting_feedback`
  (researcher approves) → `robot_feedback` (`_give_feedback`: the robot says
  what it felt and why) → `done`.
- **Per-turn PE (Simulation/Mock), `engine_worker.py`:** `robot_reacting` →
  `awaiting_pe` (website types the guess) → `awaiting_pe_check` (`check_pe`)
  → `awaiting_feedback` → done.
- **The debrief (`debrief.py`, phase `Debrief`, one turn at the end):** the
  robot switches to the friend's face/voice (`config.FRIEND_FACE/VOICE`,
  never switched back), asks how it went, asks at most
  `DEBRIEF_MAX_FOLLOW_UPS` (2) open follow-ups, says goodbye, then
  `extract_moments()` matches the story to reacted turns and grades each
  moment's emotion (Correct/Partial/Wrong) and reason
  (Matches/Partly/No/Missing) against `target_emotion` + `emotion_trigger` —
  the same rules as `pe_check`. Stored in `turns.debrief_moments`.
- **Website chat:** `ChatTranscript.jsx` already groups turns by phase with
  a small grey header (`PHASE_LABELS.Debrief` = "שיחה עם חבר").

## 3. Flow — current vs. new

Current (Live, one PBDI turn):

```
question → listen → [researcher approves proposal] → REACT (face+voice+line)
  → "שמת לב איך הגבתי? מה לדעתך עבר עליי?" → listen → grade (pe_check)
  → [researcher approves feedback] → robot reveals what it felt → done
... Closing ... → DEBRIEF (friend): how did it go? → ≤2 follow-ups → goodbye
  → extract_moments (graded)
```

New:

```
question → listen → [researcher approves proposal] → REACT (face+voice+line)
  → done   (no PE question; the next turn starts)
... Closing ...
══════════ the interview is over — REFLECTION PHASE (phase=Debrief) ══════════
FRIEND  1. opener: the interview is over, how did it go?
        2. reflective follow-ups on what the participant said (≤2)
        3. EVERY reacted moment, in interview order: raise its CONTENT only
           ("you told him about the release without tests — what do you think
            was going on for him then, and why?") + ≤1 reflective follow-up
        4. summary reflection → the reveal: what the interviewer really felt
           at each moment and why → goodbye
ENGINE  extract_moments → each moment graded vs. target_emotion + trigger
```

## 4. Design

### 4.1 Interview turns (Engine: `conversation_flow.py`)

- `_react`: after the reaction plays, the turn goes straight to `done`
  (`robot_line` = the reaction line). The reaction line already gives the
  content acknowledgement, so no extra line is said.
- Removed from the Live path: `PE_QUESTION` after the reaction, `_listen_pe`,
  `_grade_pe`, `_give_feedback`, the statuses `pe_listening`,
  `awaiting_feedback`, `robot_feedback`, and the PE branch of `_process`.
- Kept unchanged: the classifier, the researcher's approval of the proposal
  (`awaiting_approval`), the reaction itself, and all Emotion Log fields.
- `dialogue_history()` keeps reading `participant_pe_answer` /
  `final_feedback` so sessions recorded before the change still replay.

### 4.2 The reflection phase (Engine: `debrief.py`, `conversation_flow.py`, `prompts/debrief_prompt.py`)

Still one `Debrief` turn and one `small_talk_log`; the friend's lines are
generated, filtered by `mentions_emotion()` + the guardrail, with fixed
fallbacks (as today). New steps inside the turn:

1. **Open invitation** (opener): the interview is over; how did it go, what
   did you notice about the interviewer. Participant speaks first
   (MI: evoking, not leading).
2. **Reflective follow-ups** (≤ `DEBRIEF_MAX_FOLLOW_UPS`): each line = a
   short reflection of what they said (simple or complex reflection) +, when
   natural, one open question about something they *already* said.
3. **Every reacted moment, in order (Q3, 2026-11-19):** the friend raises
   each reacted Main turn in interview order (1–2 per session), **by content
   only** — built from that turn's question/answer, never from
   `target_emotion` or `emotion_trigger` — and asks an open question about
   what the interviewer might have felt and why. At most one reflective
   follow-up per moment (`DEBRIEF_MAX_MOMENT_FOLLOW_UPS = 1`, new). No
   coverage check: every moment is raised, so all moments are cued. Concrete
   wording, little ambiguity (the note's ASD point, its section 4).
4. **Close (Q5, 2026-11-19):** an MI summary (reflecting back what the
   participant said, in their terms), then **the reveal**: the friend tells
   what the interviewer really felt at each moment and why ("you know what he
   told me afterwards? when you talked about X he was …, because …") —
   built from `target_emotion` + `emotion_trigger`, said only after all the
   participant's answers are in. **The reveal waits for the researcher's
   Approve (Q6):** the Debrief turn reuses today's feedback approval —
   `proposed_feedback` = the reveal, status `awaiting_feedback`; the
   researcher edits/approves (`final_feedback`) → `robot_feedback` → the
   friend says it, then a warm goodbye → `done`. The reveal is the one place
   the friend may name a feeling; `mentions_emotion()` filtering stays on for
   every other friend line.
5. **Extraction** (unchanged call, after the goodbye) on the conversation
   **before the reveal**, so the reveal can't count as the participant's
   answer. Grading rules unchanged, so earlier per-turn PE data stays on the
   same scale.

Style rules for every friend line (prompt, plus the existing filters):
open questions; reflections before questions; **affirmations only of effort
or of what they noticed, never of answer quality and never of delivery**
(No-Masking); no grading, no "right/wrong", no advice, no hints, never
naming a feeling (that would give the PE answer away). Affirmations are
**outside** the 2-compliments-per-interview limit (Q7): the limit is the
interviewer's; the friend affirms effort and what was noticed only.

### 4.3 Website (`furhat-insight-lab`)

What the Engine sends: **nothing new** for the transition — the website
already writes `phase: 'Debrief'` on the turn when it builds the plan, and the
Engine writes `small_talk_log` + `debrief_moments` as today.

What the website renders:

- **Transcript (`ChatTranscript.jsx`):** the Debrief group gets a prominent
  full-width divider instead of the small grey header: a coloured band with
  an icon and "הראיון הסתיים · שלב הרפלקציה" / "Interview over · Reflection",
  plus the time the phase started (first Debrief turn's `claimed_at`).
- **Live screen (`LiveSession.jsx` / `LiveFlowStage.jsx`):** when the
  current turn's phase is `Debrief`, a banner at the top of the stage:
  "שלב הרפלקציה — החבר מדבר עם המשתתף/ת". These are the researcher's
  screens only: the participant sees no screen (Q8), so for the participant
  the transition is the friend's face/voice switch and the opener saying out
  loud that the interview is over.
- **Reveal approval:** the existing feedback-approval controls, now shown
  for the Debrief turn's `awaiting_feedback` (label: "החשיפה בסוף — דורשת
  אישור").
- **PE UI removed from the Live flow:** `PE_ASKED_STATUSES`, the PE
  question bubble and `onPECheck` only render for turns that actually have
  `participant_pe_answer` (old sessions). Feedback approval stays (the
  reveal).
- **Researcher view of the reflection:** `debrief_moments` already render
  under the Debrief turn; add, per reacted Main turn, a link to its moment.
- `PHASE_LABELS.Debrief` → "רפלקציה עם חבר" / "Reflection with a friend".

### 4.4 Contract and docs

`ENGINE_INTEGRATION.md` + `migration/ENGINE_API.md`: Live turns no longer
use `pe_listening`; `awaiting_feedback` / `robot_feedback` now belong to the
Debrief turn only (the reveal); and
Simulation/Mock no longer use `awaiting_pe` / `awaiting_pe_check` (Q4); the PE
columns stay (nullable) for earlier data. No migration needed. `SESSION_LOG.md`, `CLAUDE.md`
(architecture list).

## 5. Files touched (expected)

| Repo | File | Change |
|---|---|---|
| Engine | `engine/conversation_flow.py` | `_react` → done; drop PE handlers/statuses; debrief steps 3–4 |
| Engine | `engine/debrief.py` | moment prompt, summary line, reveal line |
| Engine | `prompts/debrief_prompt.py` | reflective/MI friend rules; moment + summary prompts |
| Engine | `config.py` | `DEBRIEF_MAX_MOMENT_FOLLOW_UPS` |
| Engine | `engine/engine_worker.py` | Simulation/Mock: approved reaction → done; drop `check_pe` (Q4) |
| Engine | `engine/pe_feedback.py` | replaced by the friend's reveal; delete once unused |
| Engine | tests | flow, debrief, worker |
| Website | `ChatTranscript.jsx`, `LiveFlowStage.jsx`, `LiveSession.jsx`, `TranscriptTurn.jsx`, `sessionUtils.js`, `interviewPlan.js` | divider, banner, PE UI only for old turns, labels |
| Website | `ENGINE_INTEGRATION.md`, `migration/ENGINE_API.md` | contract |

## 6. Measurement change (deliberate — confirm, **Q1**)

Today PE is measured **immediately**: one guess per reaction, seconds after
it, with the face still fresh. After the change PE is measured **with a
delay** (minutes later, after all questions) and partly **aggregated**
across the interview. That measures something different:

| | Per-turn (today) | End reflection (new) |
|---|---|---|
| What it captures | reading the emotion in the moment | remembering the reaction + reasoning about its cause |
| Memory load | none | high (a reaction from ~10 minutes earlier) |
| Cued? | always cued | always cued: the friend raises every moment (Q3) |
| Interruption of the interview | yes, after every reaction | none: the interview flows like a real one |
| Comparability with earlier sessions | — | same grading scale; different timing, so analyse as a separate condition |

Consequences to document in the thesis: a correct answer now needs the
participant to have noticed *and* remembered the reaction; a miss may be a
memory miss, not a reading miss. Confirmed as intended by the researcher
(Q1, 2026-11-19); per-turn PE is dropped completely.

## 7. Non-goals / anti-goals

- No change to which emotions are shown or how they are chosen.
- The friend never leads: no naming or hinting a feeling, no "he looked
  worried, right?", no summary of the interviewer's feelings unless Q5 says
  so at the very end.
- No grading of *how* the participant tells it (No-Masking).
- Per-turn PE is not kept as an option or a flag (one flow, simple code)
  unless the researcher asks for it (Q1).

## 8. Testing

- Flow: approved reaction → `done`, no `PE_QUESTION` said, no PE statuses
  set; old turns with PE fields still render in `dialogue_history`.
- Debrief: opener → follow-ups → one prompt per reacted turn in order (none
  if there were no reactions) → summary → reveal → goodbye → extraction on
  the part before the reveal; non-reveal lines contain no emotion words;
  moment prompts built only from question/answer content.
- Website: divider and banner appear for `phase='Debrief'`; PE controls
  hidden for turns without a PE answer.
- One live run on the virtual robot.

## 9. Researcher decisions and open questions

Answered 2026-11-19:
- **Q1 — Measurement change:** intended; per-turn PE is dropped completely.
- **Q2 — How many moments:** all of them (1–2 per session; follows from Q3).
- **Q3 — Who raises the moments:** the friend goes through all of them, in
  interview order.
- **Q4 — Unused PE states:** removed in every mode (Live, Simulation, Mock);
  the PE columns stay for earlier data.
- **Q5 — The reveal:** the friend reveals what the interviewer felt and why,
  at the end, after the summary.
- **Sources:** the researcher's note is saved as
  `docs/literature/reflective_listening_mi.md`. The EMAD internal-state note
  was not shared yet.

- **Q6 — Approval:** the reveal waits for the researcher's Approve
  (reusing the feedback approval on the Debrief turn).
- **Q7 — Affirmations:** outside the 2-compliment limit; the limit is the
  interviewer's.
- **Q8 — Screens:** the participant sees no screen; the website markers are
  for the researcher, and the friend announces the transition out loud.
