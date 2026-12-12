# Reactions to Hard-Situation Questions — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In questions about a mistake, a failure or another hard situation, the robot reacts to how the candidate handled it (not to the hard event), asks "ומה למדת מזה?" when the question asks for a lesson and the answer lacks one, and never closes with a verdict or a comment on word choice.

**Architecture:** Prompt changes plus one new fixed follow-up. The face classifier gets one general rule and two edited appraisal-table rows; the appraisal LLM reports a new `lesson` field; `interviewer_state.update` turns `lesson: false` into a `"lesson"` probe after the action / result probes; the reaction-line prompt gets two rules.

**Tech Stack:** Python 3.10+, pytest, the OpenAI-compatible `llm_client`.

**Spec:** `docs/superpowers/specs/2026-12-12-hard-situation-reactions-design.md`

## Global Constraints

- Content only (No-Masking): never the answer's structure, length, confidence, directness, hesitation or tone.
- Do not modify `config.NO_MASKING_FLAG_PATTERNS`.
- Follow-ups come from one fixed list, each kind at most once, at most `max_probes_per_question` (3) per question; a missing lesson changes no value (researcher decision 2026-11-29).
- Never start the Engine. Real-LLM checks run only with the researcher's OK (`RUN_LLM_SMOKE=1`).
- The suite before this plan: 379 passed, 5 skipped.

## Review Focus

1. An appraisal without a `lesson` key (older traces, an LLM that omits it) → no lesson probe.
2. The LLM returns `lesson` as a string ("false", "null") → treated as not reported (`None`), no probe.
3. The question asks for a lesson but 3 follow-ups were already asked → no lesson probe.
4. The lesson probe was asked and the answer still has no lesson → no second lesson probe, no value change.
5. An answer that blames only others still gets a negative emotion (the rule must not make the robot always positive).

Tests for 1–4 are in Task 2; 5 is in Task 4.

---

### Task 1: The general rule and the two table rows (face classifier)

**Files:**
- Modify: `prompts/interviewer_appraisal_prompt.py` (`APPRAISALS["FEAR"]`, `APPRAISALS["CONTEMPT"]`)
- Modify: `engine/emotion_classifier.py` (`_SYSTEM_PROMPT`, right after the appraisal table)
- Test: `tests/test_emotion_classifier.py`

**Interfaces:**
- Produces: `emotion_classifier.HARD_SITUATION_RULE: str` (the rule text, also inserted into `_SYSTEM_PROMPT`).

- [ ] **Step 1: Write the failing tests**

```python
def test_hard_situation_rule_is_in_the_classifier_prompt():
    from engine import emotion_classifier as ec
    assert ec.HARD_SITUATION_RULE in ec._SYSTEM_PROMPT
    for phrase in ("never, by itself, a reason for a negative emotion", "blaming others",
                   "hiding or denying", "doing nothing", "describe someone else's behaviour"):
        assert phrase in ec.HARD_SITUATION_RULE

def test_fear_and_contempt_rows_no_longer_fire_on_the_hard_event_itself():
    from prompts.interviewer_appraisal_prompt import APPRAISALS
    assert "a serious mistake" not in APPRAISALS["FEAR"]
    assert "hiding a mistake or doing nothing about it" in APPRAISALS["FEAR"]
    assert "not describing someone else's bad behaviour" in APPRAISALS["CONTEMPT"]
    assert "firm boundary with someone who behaved abusively" in APPRAISALS["CONTEMPT"]
```

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/test_emotion_classifier.py -k "hard_situation or fear_and_contempt" -v`
Expected: FAIL (`HARD_SITUATION_RULE` not defined; old FEAR row)

- [ ] **Step 3: Implement**

`HARD_SITUATION_RULE` = the rule paragraph from the spec ("The rule" section), worded so the asserted phrases appear verbatim. Insert it into `_SYSTEM_PROMPT` after `appraisal_table(CORE_EMOTIONS)`. Edit the two rows as asserted; add a dated comment in both files (researcher decision 2026-12-12, spec path).

- [ ] **Step 4: Run the file**

Run: `pytest tests/test_emotion_classifier.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add prompts/interviewer_appraisal_prompt.py engine/emotion_classifier.py tests/test_emotion_classifier.py
git commit -m "Face classifier: the hard situation is the topic, not a reason for a negative face"
```

### Task 2: The `lesson` field and the lesson follow-up

**Files:**
- Modify: `prompts/appraisal_prompt.py` (a `lesson` line in `APPRAISAL_SYSTEM_PROMPT` and in its key list; `PROBES["he"]["lesson"] = "ומה למדת מזה?"`, `PROBES["en"]["lesson"] = "And what did you learn from it?"`)
- Modify: `engine/appraisal.py` (`empty()` gets `"lesson": None`; `_normalise` keeps `lesson` only if it is a real `bool`, else `None`)
- Modify: `engine/interviewer_state.py` (`update`: the lesson probe)
- Test: `tests/test_interviewer_state.py`, `tests/test_interviewer.py`

**Interfaces:**
- Consumes: nothing from Task 1.
- Produces: appraisal key `lesson: bool | None`; probe kind `"lesson"` (`TurnResult.probe == "lesson"`); `interviewer.probe_line("lesson", session) -> str`.

- [ ] **Step 1: Write the failing tests** (in `tests/test_interviewer_state.py`, using the existing `_ap` helper)

```python
def test_a_missing_lesson_gets_one_lesson_probe_that_changes_nothing(cfg):
    start = ist.InterviewerState.initial(cfg)
    res = ist.update(start, _ap(lesson=False), [], cfg)
    assert res.probe == "lesson"
    assert all(d["rule"] == "initial_impression" for d in res.deltas)  # the lesson itself moves nothing

def test_the_lesson_probe_comes_after_action_and_result(cfg):
    start = ist.InterviewerState.initial(cfg)
    no_action = _ap(lesson=False, sar={"situation": True, "action": False, "result": True})
    assert ist.update(start, no_action, [], cfg).probe == "action"
    assert ist.update(start, no_action, ["action"], cfg).probe == "lesson"

def test_no_lesson_probe_when_the_question_does_not_ask_or_it_was_said(cfg):
    start = ist.InterviewerState.initial(cfg)
    for lesson in (None, True):
        assert ist.update(start, _ap(lesson=lesson), [], cfg).probe is None
    assert ist.update(start, _ap(), [], cfg).probe is None          # no key at all

def test_the_lesson_probe_respects_once_and_the_limit(cfg):
    start = ist.InterviewerState.initial(cfg)
    assert ist.update(start, _ap(lesson=False), ["lesson"], cfg).probe is None
    assert ist.update(start, _ap(lesson=False), ["action", "result", "example"], cfg).probe is None
```

and in `tests/test_interviewer.py`:

```python
def test_lesson_is_kept_only_as_a_real_boolean():
    cfg = ist.load_config()
    for raw, kept in ((True, True), (False, False), (None, None), ("false", None), ("null", None)):
        assert appraisal._normalise({"lesson": raw}, cfg)["lesson"] is kept
    assert appraisal.empty()["lesson"] is None

def test_the_lesson_probe_line():
    assert interviewer.probe_line("lesson", SESSION) == "ומה למדת מזה?"
```

- [ ] **Step 2: Run them to see them fail**

Run: `pytest tests/test_interviewer_state.py tests/test_interviewer.py -k lesson -v`
Expected: FAIL (`probe` is `None`; `KeyError: 'lesson'`)

- [ ] **Step 3: Implement**

- Prompt line, after `sar`: `lesson`: `true` / `false` when the QUESTION asks what they learned or would do differently (for example "מה למדת", "מה היית עושה אחרת"); `null` when it doesn't ask. Content only. Add `lesson` to the "exactly these keys" list.
- `update`: after the existing missing-content block, `if probe is None and a.get("lesson") is False and can_probe("lesson"): probe = "lesson"`, with a comment (researcher decision 2026-12-12; [LIT: brosy2020]).

- [ ] **Step 4: Run the whole suite**

Run: `pytest tests/ -q`
Expected: all pass (379 + the new tests), 5 skipped.

- [ ] **Step 5: Commit**

```bash
git add prompts/appraisal_prompt.py engine/appraisal.py engine/interviewer_state.py tests/test_interviewer_state.py tests/test_interviewer.py
git commit -m "Interviewer layer: ask for the lesson when the question asks for one and it is missing"
```

### Task 3: The reaction line — no word-choice comments, no verdicts

**Files:**
- Modify: `prompts/reaction_line_prompt.py` (`REACTION_LINE_SYSTEM_PROMPT`, the Rules list)
- Test: `tests/test_reaction_line.py`

**Interfaces:** none.

- [ ] **Step 1: Write the failing test**

```python
def test_prompt_forbids_word_choice_comments_and_verdicts_on_the_candidate():
    from prompts.reaction_line_prompt import REACTION_LINE_SYSTEM_PROMPT as p
    assert "words or phrasing they chose" in p
    assert "never a verdict on the candidate" in p
    for example in ("the way you described", "raises a question mark for me",
                    "something I'll have to take into account"):
        assert example in p
```

- [ ] **Step 2: Run it to see it fail**

Run: `pytest tests/test_reaction_line.py -k verdicts -v`
Expected: FAIL

- [ ] **Step 3: Implement** two Rules lines worded so the asserted phrases appear verbatim: (1) never comment on the words or phrasing they chose ("the way you described..."); (2) sentence 2 reacts to what they did — never a verdict on the candidate or their future here ("raises a question mark for me", "something I'll have to take into account", "hard to see how this fits us"). Dated comment (researcher decision 2026-12-12).

- [ ] **Step 4: Run the file**

Run: `pytest tests/test_reaction_line.py -v`
Expected: PASS (the existing prompt tests too)

- [ ] **Step 5: Commit**

```bash
git add prompts/reaction_line_prompt.py tests/test_reaction_line.py
git commit -m "Reaction line: no comments on word choice, no verdicts on the candidate"
```

### Task 4: Real-LLM check and the docs

**Files:**
- Modify: `tests/test_llm_smoke.py`
- Modify: `CLAUDE.md` (the test count), `SESSION_LOG.md` (a short entry)

**Interfaces:**
- Consumes: `emotion_classifier.classify_emotion(question, answer_text, recent_emotions)`, `emotion_classifier.derive_valence(emotion)`.

- [ ] **Step 1: Write the smoke tests** (skipped unless `RUN_LLM_SMOKE=1`; import `classify_emotion` and `derive_valence` from `engine.emotion_classifier`)

```python
CUSTOMER_Q = "תאר/י מצב שבו היית צריך/ה להתמודד עם לקוח קשה."
CUSTOMER_A = ("היה לקוח שקילל בחנות, התנהג לא יפה ודיבר בצורה מגעילה לאנשים. החלטתי שאני לא נותנת "
              "שירות לאדם שמתנהג כך, קראתי למנהלת ויחד התקשרנו למשטרה כדי להרחיק אותו מהחנות.")
MISTAKE_Q = "האם טעית פעם? איך התמודדת עם זה?"
MISTAKE_A = ("כן, ברור שטעיתי. בחברת הייטק הבטחתי ללקוח משהו שבסוף החברה לא סיפקה, והלקוח זכר את זה. "
             "למדתי לא להבטיח כשאני לא בטוחה: קודם לבדוק אם אנחנו יכולים, ורק אז להבטיח.")
BLAME_A = ("כן, אבל זו לא באמת הייתה טעות שלי. הצוות לא הכין את החומר, המנהל לא הסביר כלום, "
           "ולכן הפרויקט נכשל. אני עשיתי הכל נכון.")

def test_hard_situations_handled_well_get_no_contempt_or_fear():
    for q, a in ((CUSTOMER_Q, CUSTOMER_A), (MISTAKE_Q, MISTAKE_A)):
        assert classify_emotion(q, a)["emotion"] not in ("CONTEMPT", "FEAR")

def test_blaming_only_others_still_gets_a_negative_face():
    assert derive_valence(classify_emotion(MISTAKE_Q, BLAME_A)["emotion"]) == "low"
```

- [ ] **Step 2: Run the normal suite** (smoke skipped)

Run: `pytest tests/ -q`
Expected: all pass, the new smoke tests skipped.

- [ ] **Step 3: Ask the researcher, then run the real check**

Run (with her OK; uses the judgment model, GPT-5): `set -a; source .env; set +a; RUN_LLM_SMOKE=1 pytest tests/test_llm_smoke.py -k "hard_situations or blaming" -v`
Expected: PASS. A failure is reported in the CLAUDE.md "If something doesn't work" format, not patched blindly.

- [ ] **Step 4: Update `CLAUDE.md` (the test count) and `SESSION_LOG.md` (what changed, the spec and plan paths, the smoke result)**

- [ ] **Step 5: Commit**

```bash
git add tests/test_llm_smoke.py CLAUDE.md SESSION_LOG.md
git commit -m "Smoke tests for hard-situation reactions; docs"
```
