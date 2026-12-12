# Reactions to questions about hard situations — design

Date: 2026-12-12. Status: draft for the researcher's approval.

## Why

In a Live session on 2026-12-12 the robot reacted to two real stories with a
negative face and a sentence that closed the topic like a verdict:

- "Tell me about a difficult customer": the candidate refused service to a
  customer who was cursing and behaving badly, called the manager, and they
  called the police. The face classifier chose **CONTEMPT 3** ("they belittle
  the customer and dismiss them") and the robot said "בחרת לתאר לקוח בצורה
  כזו ... גישה כזו כלפי לקוחות מעלה אצלי סימן שאלה. נמשיך הלאה."
- "Have you ever made a mistake? How did you handle it?": the candidate
  promised a customer something the company could not deliver and learned not
  to promise before checking. The classifier chose **FEAR 2** ("offered no
  corrective action ... risk") and the robot said "... מצב כזה מול לקוחות עלול
  ליצור נזק ממשי עבורנו. זה בהחלט משהו שאצטרך לקחת בחשבון."

The interviewer layer read both answers positively (cooperation; an admitted
mistake raises trust). The researcher: the question *asks* for a mistake or a
hard situation, so the hard part can't be a reason to react negatively; it
happens to everyone. The robot should react like a real interviewer: to how
the candidate handled it, and ask a follow-up ("what did you learn?") when
that part is missing.

The researcher's two guides (what an interviewer checks in the failure and the
mistake questions) are in `docs/question_guides.md`. What they share is the
rule below.

## The rule

> The question is often about a hard situation (a mistake, a failure, a
> difficult customer, a conflict, pressure). The situation itself is the topic
> of the question and is never, by itself, a reason for a negative emotion.
> React to what the candidate **did** in the part the question asks about
> (how they handled it, what they learned). A negative emotion fits only when
> the content shows: blaming others, hiding or denying the problem, doing
> nothing about it, or a fake difficulty ("I work too hard"). Harsh words the
> candidate uses to describe someone else's behaviour are not contempt on the
> candidate's part.

Content only (No-Masking): never the structure of the answer, its length, how
confident, direct or hesitant it sounds.

## Approaches

- **A. One general rule (chosen).** The rule goes into the face classifier
  and the appraisal. The LLM reads from the question's wording which part is
  its core, as it already does for situation / action / result. One new fixed
  follow-up: the lesson. No per-question data, no website change; new
  questions work by themselves.
- B. A fixed label per question (handling / lesson / result). Fully
  predictable, but 55 entries to keep, and every new question needs one.
- C. The researcher's full guides inserted per question. Closest to a real
  interviewer, but the most work, longer prompts, and a website field.

A was chosen because it is the simplest and fits the researcher's direction (as
simple an architecture as possible). If a question turns out not to fit the
rule, a label can be added for that question alone.

## What changes

1. **Face classifier** (`engine/emotion_classifier.py`, `_SYSTEM_PROMPT`): the
   rule above, right after the appraisal table.
2. **Appraisal table** (`prompts/interviewer_appraisal_prompt.py`, rows under
   researcher review; these two edits need her approval through this doc):
   - FEAR: "a serious mistake" → "hiding a mistake or doing nothing about it".
   - CONTEMPT: add "-- not describing someone else's bad behaviour, and not
     setting a firm boundary with someone who behaved abusively".
3. **Appraisal** (`prompts/appraisal_prompt.py`, `engine/appraisal.py`): a new
   field `lesson`: `true` / `false` when the question asks what they learned or
   would do differently; `null` when it doesn't ask.
4. **A new follow-up** (`engine/interviewer_state.py`, `PROBES`): when
   `lesson` is `false`, ask "ומה למדת מזה?" ("And what did you learn from
   it?"), once, after the missing action / result follow-ups, within the
   existing limit of 3. Like the action / result follow-ups, it changes no
   value (researcher decision 2026-11-29). The face then reacts to the whole
   answer, as today (the early pick is dropped when a follow-up is asked).
5. **The reaction line** (`prompts/reaction_line_prompt.py`):
   - never comment on the words or phrasing the candidate chose ("the way you
     described...");
   - sentence 2 reacts to what the candidate did, never a verdict on them or
     their future here ("raises a question mark for me", "something I'll have
     to take into account", "hard to see how this fits us").

## Goals, non-goals, anti-goals

- Goal: in hard-situation questions the robot reacts to the handling and the
  lesson, and asks for the lesson when it is missing.
- Non-goals: per-question guides in the prompts; any website change; the
  "prefer a different emotion than the last two" rule (it pushed the FEAR
  pick, but it is a separate decision); `config.NO_MASKING_FLAG_PATTERNS`.
- Anti-goals: a robot that is always positive (the perspective-taking measure
  needs negative reactions when the content earns them); judging structure,
  length or confidence.

## Tests

- The classifier prompt contains the rule; the FEAR and CONTEMPT rows read as
  above.
- `lesson: false` gives the "lesson" follow-up once, after action / result;
  `lesson: null` or `true` gives none; it changes no value.
- The reaction-line prompt has the two new rules.
- A real-LLM check (`RUN_LLM_SMOKE=1`, the researcher's OK, uses GPT-5): the
  two answers above no longer get CONTEMPT / FEAR, and an answer that blames
  only others still gets a negative emotion.

## Literature

The rule rests on approved papers: admitting a mistake and specific details
raise trust (Roulin et al., 2014); a follow-up before judging (Brosy et al.,
2019; Bangerter et al., 2014); follow-ups from one fixed list, the same for
everyone (Levashina et al., 2013). The researcher's two guides have no
recorded source; in the thesis they are her design.

## Left to the builder

The exact wording of the prompt lines and the English probe text.
