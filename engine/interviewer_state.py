"""
interviewer_state.py -- the interviewer's hidden state and the rules that move
it (docs/emotion_layer_plan.md). Deterministic and inspectable: the LLM only
extracts content evidence (engine/appraisal.py); every change here names its
trigger, its rule and its grounding. Tags: [LIT: key] -> docs/literature/
interviewer_emotion_layer.md; [DESIGN] -> a tunable default in config/emotion.yaml.

Content only: delivery never moves anything (decision C1). What was removed and
when: docs/emotion_layer_plan.md (top note) and git history.
"""

import copy
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "emotion.yaml"

STATE_VARS = ("initial_impression", "po_fit", "trust")
# The interviewer's (negative) emotions, most specific first: when several rise on one answer,
# the face mapping shows the first [DESIGN]. Which face each maps to: config `face_mapping`.
EMOTIONS = ("irritation", "disappointment", "skepticism", "disengagement", "impatience")

# The rules that read the answer's content, by group. A rule's name is its entry in
# config/emotion.yaml `deltas` (the numbers are [DESIGN] there).
MISSING_CONTENT_RULES = ("no_example_after_probes", "off_topic")
TRUST_RULES = ("specific_details", "admitted_mistake", "vague_all_success")
VALUES_RULES = ("value_shown", "value_violated")
CONTENT_RULES = MISSING_CONTENT_RULES + TRUST_RULES + VALUES_RULES

# Which papers ground each rule.
RULE_LIT = {
    "no_example_after_probes": [],  # [DESIGN] content only (decision C1)
    "off_topic": [],  # [DESIGN] appraisal table SLEEPY
    "specific_details": ["roulin2014"],
    "admitted_mistake": ["roulin2014"],
    "vague_all_success": ["roulin2014"],
    "value_shown": ["cable_judge1997"],
    "value_violated": ["cable_judge1997"],
    "initial_impression": ["barrick2010", "swider2016"],
}


def load_config(path=CONFIG_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class InterviewerState:
    state: dict
    emotions: dict
    answers_seen: int = 0          # Main answers appraised so far (probe answers included)

    @classmethod
    def initial(cls, cfg: dict):
        return cls(state=dict(cfg["initial_state"]), emotions=dict(cfg["initial_emotions"]))


@dataclass
class TurnResult:
    state: InterviewerState
    deltas: list = field(default_factory=list)
    probe: str = None               # "action" / "result" / "example" / None


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def update(prev: InterviewerState, appraisal: dict, probes_asked, cfg: dict, behavioural: bool = True) -> TurnResult:
    """Apply the rules to one candidate answer. probes_asked: the follow-up kinds already asked
    on this question (each kind at most once; at most max_probes_per_question in all). Each
    change is added and the value kept between 0 and 1. behavioural: a PBDI question -- only then
    is missing content asked about (researcher decision 2026-12-12)."""
    st = copy.deepcopy(prev)
    st.answers_seen += 1
    proposed = []  # (var, change, trigger, rule)

    def add_rule(rule, trigger, scale=1.0):
        for var, change in cfg["deltas"][rule].items():
            proposed.append((var, change * scale, trigger, rule))

    a = appraisal
    paraphrase = a.get("paraphrase", "")
    form = a.get("response_form", "")
    sar = a.get("sar") or {}
    probe = None
    asked = list(probes_asked or [])

    def can_probe(kind):
        return kind not in asked and len(asked) < cfg["max_probes_per_question"]

    # Missing content -> a probe (decision C1). Researcher decision 2026-11-29: every answer
    # type is treated the same -- the type itself changes no value (no story bonus, no extra
    # self-description penalty), and a missing action / result is only asked about.
    if behavioural:  # follow-ups only on behavioural (PBDI) questions
        if form in ("story", "pseudo_story"):
            if not sar.get("action"):
                probe = "action" if can_probe("action") else None  # [LIT: bangerter2014, brosy2020]
            elif not sar.get("result"):
                probe = "result" if can_probe("result") else None
        elif not a.get("concrete_example"):
            if can_probe("example"):
                probe = "example"  # one probe before any penalty [LIT: brosy2020]
            else:
                add_rule("no_example_after_probes", "no concrete example after the follow-up")

        # The question asks for a lesson and the answer has none -> ask for it, once, after the action /
        # result follow-ups; it changes no value [LIT: brosy2020; researcher decision 2026-12-12].
        if probe is None and a.get("lesson") is False and can_probe("lesson"):
            probe = "lesson"

    if a.get("off_topic"):
        add_rule("off_topic", "content unrelated to the question or the job")

    # Trust: is the answer believable?
    if a.get("specific_details"):
        add_rule("specific_details", "specific details: " + paraphrase)
    if a.get("admitted_mistake"):
        add_rule("admitted_mistake", "admitted a mistake: " + paraphrase)
    if a.get("vague_all_success"):
        add_rule("vague_all_success", "vague, only-success account")

    # Values: fit to the company's values (po_fit)
    for v in a.get("values") or []:
        if v.get("value") in cfg["company_values"]:
            rule = "value_shown" if v.get("direction") == "shown" else "value_violated"  # violated -> ANGER
            add_rule(rule, f"{v['value']}: {v.get('evidence', '')}")

    deltas = []
    for var, change, trigger, rule in proposed:
        values = st.state if var in st.state else st.emotions
        old = values[var]
        values[var] = _clamp(old + change)
        deltas.append({"var": var, "change": round(values[var] - old, 3), "trigger": trigger, "rule": rule,
                       "lit": RULE_LIT[rule]})

    # The first impression is values fit over the first answers, then it stays
    # [LIT: barrick2010, swider2016; researcher decision 2026-12-12: values fit only].
    if st.answers_seen <= cfg["initial_turns"]:
        old = st.state["initial_impression"]
        st.state["initial_impression"] = st.state["po_fit"]
        deltas.append({"var": "initial_impression", "change": round(st.state["po_fit"] - old, 3),
                       "trigger": "values fit in the early answers", "rule": "initial_impression",
                       "lit": RULE_LIT["initial_impression"]})
    return TurnResult(state=st, deltas=[d for d in deltas if d["change"]], probe=probe)


def rises(prev: InterviewerState, now: InterviewerState, cfg: dict) -> dict:
    """How much each value with a face (config `face_mapping`: the emotions, trust, values fit)
    rose from prev to now."""
    before, after = {**prev.state, **prev.emotions}, {**now.state, **now.emotions}
    return {k: after[k] - before[k] for k in cfg["face_mapping"]}


def face_emotion(prev: InterviewerState, now: InterviewerState, cfg: dict) -> str:
    """Decision C2 [DESIGN]: the value that rose most this turn, mapped to a face emotion. Logged
    only -- the robot's face is the classifier's."""
    r = rises(prev, now, cfg)
    # [DESIGN] an emotion that rose wins over trust / values fit: openness about hiding a data
    # leak must not show as HAPPINESS (found in a live check 2026-11-19).
    for e in EMOTIONS:
        if r[e] > 1e-6:
            return cfg["face_mapping"][e]
    after = {**now.state, **now.emotions}
    best = max(r, key=lambda k: (r[k], after[k]))
    return cfg["face_mapping"][best]
