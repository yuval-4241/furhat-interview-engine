"""
Emotion Classifier -- which emotion the robot's face shows after a main
answer. One LLM call that sees only the question and the answer, and picks
one emotion (CORE_EMOTIONS: Ekman's 7 plus EXCITED, BORED, SLEEPY, which
EmotionsLibrary.kt also has gestures for) by the interviewer appraisal table
(prompts/interviewer_appraisal_prompt.py), an intensity (2-3) and the reason
(trigger). The reaction line (reaction_line.py) is written from the same
emotion, so the face and the speech can't contradict each other.

It also derives a (valence, arousal) pair -- valence from a fixed emotion
table, arousal from intensity -- which is recorded on the turn.
Design: docs/superpowers/specs/2026-08-16-emotion-first-classification-design.md.
"""

import json
import re
import config
from evaluation import guardrail
from connectors import llm_client
from prompts.interviewer_appraisal_prompt import appraisal_table
CORE_EMOTIONS = [
    "ANGER", "CONTEMPT", "DISGUST", "FEAR", "HAPPINESS", "SADNESS", "SURPRISE",
    "EXCITED", "BORED", "SLEEPY",
]
# CALM was removed (researcher decision 2026-11-19): a calm reaction sounded
# strange in a job interview. EMOTION_TO_VALENCE and the PE check still know it,
# so earlier sessions that showed it keep working.

# Grounded in Schneider et al. (2025)'s circumplex quadrants: HAPPINESS/
# EXCITED/CALM in the positive-valence quadrants (high- and low-arousal
# respectively), the rest in the negative-valence quadrants, SURPRISE
# conventionally placed near-neutral valence at high arousal. BORED/
# SLEEPY are the low-arousal negative-valence quadrant's fill emotions --
# not Ekman emotions, added later purely to give EmotionsLibrary.kt's AU
# calibration sweep gesture coverage in that quadrant too.
EMOTION_TO_VALENCE = {
    "HAPPINESS": "high",
    "SURPRISE": "medium",
    "ANGER": "low",
    "CONTEMPT": "low",
    "DISGUST": "low",
    "FEAR": "low",
    "SADNESS": "low",
    "EXCITED": "high",
    "CALM": "high",
    "BORED": "low",
    "SLEEPY": "low",
}

# Arousal is derived from intensity, NOT fixed per emotion (2026-08-16 design:
# it kept all 9 valence/arousal cells of the old response bank reachable).
INTENSITY_TO_AROUSAL = {1: "low", 2: "medium", 3: "high"}

# Fail-closed default when the LLM returns something unparseable/invalid.
# SURPRISE/2 is the mid-valence, mid-intensity cell: a parsing failure
# implies neither a positive nor a negative read.
_FALLBACK = {"emotion": "SURPRISE", "intensity": 2, "trigger": ""}

# Researcher decision 2026-12-12 (docs/superpowers/specs/2026-12-12-hard-situation-reactions-design.md):
# a question about a hard situation asks for it, so the situation alone never earns a negative face.
HARD_SITUATION_RULE = (
    "The question is often about a hard situation (a mistake, a failure, a difficult customer, a "
    "conflict, pressure). The situation itself is the topic of the question and is never, by itself, "
    "a reason for a negative emotion. React to what the candidate DID in the part the question asks "
    "about: how they handled it, what they learned. A negative emotion fits only when the content "
    "shows blaming others, hiding or denying the problem, doing nothing about it, or a fake difficulty "
    "(\"I work too hard\"). Harsh words the candidate uses to describe someone else's behaviour are "
    "not contempt on the candidate's part.\n\n"
)

# Researcher decision 2026-11-19: the emotion is a real interviewer's appraisal of
# the answer's CONTENT (prompts/interviewer_appraisal_prompt.py, grounded in
# docs/literature/interviewer_judgment.md) -- no longer "independent of how good
# or bad the answer is". Never from delivery (No-Masking).
_SYSTEM_PROMPT = (
    "You are a job interviewer reacting to a candidate's answer. Decide which "
    "emotion a real interviewer would feel from the CONTENT of the answer: "
    "what it shows about the candidate's fit to the job and to the "
    "organization's values, and its value or risk to the company.\n\n"
    "First, find the specific word or phrase in the answer that most "
    "drives that reaction -- what is actually there, not a general "
    "impression. Generic confident or professional phrasing on its own is "
    "not a reason for HAPPINESS.\n\n"
    "Pick exactly one emotion, by what the answer's content shows:\n"
    + appraisal_table(CORE_EMOTIONS) + "\n"
    + HARD_SITUATION_RULE +
    "Never from delivery: how long, fluent, confident, structured or polite "
    "the answer is, its tone or wording style.\n\n"
    "Use the whole range: if the message lists emotions already shown in "
    "this session, prefer one that is not on that list, as long as it still "
    "fits the answer. "
    "Also rate its intensity: 2 (clear) or 3 (strong) -- the robot's face "
    "must show the reaction visibly, so never 1.\n\n"
    "Respond with ONLY a JSON object of the exact shape: "
    '{"cue": "<the word or phrase, or \\"none\\" if truly nothing '
    'stands out>", "emotion": "<ONE_OF_THE_10_WORDS_ABOVE>", '
    '"intensity": <2 or 3>, "trigger": "<one short sentence: what in the '
    'CONTENT of the answer led to this emotion, e.g. \\"The candidate led a '
    'project alone as a junior.\\" Never about how they spoke.>"}'
)


def _strip_fences(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^```(json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    return text


# Reactions must be clearly visible on the face (researcher decision,
# 2026-11-14): intensity 1 is raised to 2, so arousal is never "low".
MIN_INTENSITY = 2


def classify_emotion(question: str, answer_text: str, recent_emotions: list[str] | None = None) -> dict:
    """recent_emotions: the robot's last (up to 2) shown emotions, so the pick varies."""
    user_message = f"Interview question: {question}\n\nCandidate answer: {answer_text}"
    recent = list(dict.fromkeys(recent_emotions or []))  # unique, in order
    if recent:
        user_message += (f"\n\nRecent emotions you already showed: {', '.join(recent)}. "
                         "Prefer a different emotion unless this answer strongly demands the same one.")

    raw = llm_client.call_llm(
        system=_SYSTEM_PROMPT,
        user_message=user_message,
        max_tokens=160,  # room for the trigger sentence
        temperature=0.8,  # variety over reproducibility -- see spec
        role="judgment",
    )
    raw = _strip_fences(raw)

    try:
        data = json.loads(raw)
        emotion = data["emotion"]
        intensity = int(data["intensity"])
        if emotion not in EMOTION_TO_VALENCE or intensity not in INTENSITY_TO_AROUSAL:
            raise ValueError(f"Unexpected emotion/intensity: {data!r}")
    except (json.JSONDecodeError, KeyError, ValueError, TypeError):
        return dict(_FALLBACK)

    # What in the answer caused the reaction (2026-11-17 spec): graded against the
    # participant's "why" later, never spoken. Dropped if it talks about delivery.
    trigger = str(data.get("trigger") or "").strip()
    if trigger and not guardrail.check_rationale(trigger).passed:
        trigger = ""
    return {"emotion": emotion, "intensity": max(intensity, MIN_INTENSITY), "trigger": trigger}


def derive_valence(emotion: str) -> str:
    return EMOTION_TO_VALENCE[emotion]


def derive_arousal(intensity: int) -> str:
    return INTENSITY_TO_AROUSAL[intensity]
