"""
interviewer_state.py -- the interviewer's hidden state and the rules that move
it (docs/emotion_layer_plan.md). Deterministic and inspectable: the LLM only
extracts content evidence (engine/appraisal.py); every change here names its
trigger, its rule and its grounding. Tags: [LIT: key] -> docs/literature/
interviewer_emotion_layer.md; [DESIGN] -> a tunable default in config/emotion.yaml.

Researcher decisions 2026-11-19: content only (C1: delivery never moves the
state), Examiner for all (C4), similarity_bias off (C6), at most 3 probes (C3).
"""

import copy
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "emotion.yaml"

STATE_VARS = ("initial_impression", "initial_weight", "competence_impression", "liking", "pp_spark",
              "po_fit", "pj_fit", "trust", "confidence")
# [DESIGN] the spec's 7 labels + five more (researcher requests 2026-11-19) so the face mapping
# can reach all 10 face emotions, each matching a row of prompts/interviewer_appraisal_prompt.py:
# irritation -> ANGER, disappointment -> SADNESS, disdain -> CONTEMPT, aversion -> DISGUST,
# disengagement -> SLEEPY.
EMOTIONS = ("interest", "warmth", "enthusiasm", "trust", "skepticism", "confusion", "impatience",
            "irritation", "disappointment", "disdain", "aversion", "disengagement")
# [DESIGN] most specific first: when several negative emotions rise on one answer, the face
# shows the most specific (an ethical violation over belittling over a general values mismatch...).
NEGATIVE_EMOTIONS = ("aversion", "disdain", "irritation", "disappointment", "skepticism", "disengagement",
                     "confusion", "impatience")

# Which papers ground each rule (the numbers are [DESIGN], in config/emotion.yaml).
RULE_LIT = {
    "A.story": ["bangerter2014"],
    "A.self_description_after_probe": ["bangerter2014", "brosy2020"],
    "A.sar_missing_action": ["bangerter2023"],
    "A.sar_missing_result": ["bangerter2023"],
    "A.no_example_after_probes": [],  # [DESIGN] content-only replacement for rule B (decision C1)
    "C.specific_details": ["roulin2014"],
    "C.admitted_mistake": ["roulin2014"],
    "C.vague_all_success": ["roulin2014"],
    "D.value_shown": ["cable_judge1997"],
    "D.value_violated": ["cable_judge1997"],
    "D.ethics_violated": ["cable_judge1997"],  # honesty violated; the aversion part is [DESIGN]
    "D.belittles_others": [],  # [DESIGN] appraisal table CONTEMPT
    "A.off_topic": [],  # [DESIGN] appraisal table SLEEPY
    "D.capability_shown": ["kristof_brown2000"],
    "D.capability_gap": ["kristof_brown2000"],
    "D.interest_in_company": ["higgins_judge2004"],
    "D.shared_interest": ["rivera2012"],
    "initial_impression": ["barrick2010", "swider2016"],
    "initial_weight_decay": ["swider2016"],
    "confidence": ["frieder2016"],
    "emotion_follows_state": [],  # [DESIGN]
}

_CONFIG_DELTAS = {  # rule -> the config/emotion.yaml `deltas` entry it uses
    "A.story": "story", "A.self_description_after_probe": "self_description_after_probe",
    "A.sar_missing_action": "missing_action", "A.sar_missing_result": "missing_result",
    "A.no_example_after_probes": "no_example_after_probes", "C.specific_details": "specific_details",
    "C.admitted_mistake": "admitted_mistake", "C.vague_all_success": "vague_all_success",
    "D.value_shown": "value_shown", "D.value_violated": "value_violated", "D.ethics_violated": "ethics_violated",
    "D.belittles_others": "belittles_others", "A.off_topic": "off_topic",
    "D.capability_shown": "capability_shown", "D.capability_gap": "capability_gap",
    "D.interest_in_company": "interest_in_company", "D.shared_interest": "shared_interest",
}


def load_config(path=CONFIG_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


@dataclass
class InterviewerState:
    state: dict
    emotions: dict
    answers_seen: int = 0          # Main answers appraised so far (probe answers included)
    decided_at: object = None      # the turn label at which confidence first reached the threshold
    decision: str = ""             # "hire" / "no_hire" once decided

    @classmethod
    def initial(cls, cfg: dict, persona: str = None):
        st = cls(state=dict(cfg["initial_state"]), emotions=dict(cfg["initial_emotions"]))
        p = cfg["personas"][persona or cfg["persona"]]
        st.state["confidence"] = p.get("gut_confidence", st.state["confidence"])  # [LIT: highhouse2008]
        return st


@dataclass
class TurnResult:
    state: InterviewerState
    deltas: list = field(default_factory=list)
    probe: str = None               # "action" / "result" / "example" / None


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


def update(prev: InterviewerState, appraisal: dict, turn_label, probes_asked, cfg: dict,
           persona: str = None) -> TurnResult:
    """Apply the rules to one candidate answer. probes_asked: the follow-up kinds already asked
    on this question (each kind at most once; at most max_probes_per_question in all). Changes per
    variable are summed, then capped at ±max_change_per_turn [DESIGN]."""
    persona = persona or cfg["persona"]
    p = cfg["personas"][persona]
    cap = cfg["max_change_per_turn"]
    st = copy.deepcopy(prev)
    st.answers_seen += 1
    proposed = []  # (var, change, trigger, rule)

    def fire(rule, trigger, scale=1.0):
        for var, change in cfg["deltas"][_CONFIG_DELTAS[rule]].items():
            proposed.append((var, change * scale, trigger, rule))

    a = appraisal
    paraphrase = a.get("paraphrase", "")
    form = a.get("response_form", "")
    sar = a.get("sar") or {}
    probe = None
    asked = list(probes_asked or [])

    def can_probe(kind):
        return kind not in asked and len(asked) < cfg["max_probes_per_question"]

    # A. Response form and S-A-R -- as CONTENT presence only (decision C1)
    if form in ("story", "pseudo_story"):
        fire("A.story", paraphrase)
        if not sar.get("action"):
            fire("A.sar_missing_action", "the answer doesn't say what the candidate did")
            probe = "action" if can_probe("action") else None
        elif not sar.get("result"):
            fire("A.sar_missing_result", "the answer doesn't say how it ended")
            probe = "result" if can_probe("result") else None
    elif not a.get("concrete_example"):
        if can_probe("example"):
            probe = "example"  # one probe before any penalty [LIT: brosy2020]
        else:
            if form == "self_description":
                fire("A.self_description_after_probe", "still no concrete example after a follow-up")
            fire("A.no_example_after_probes", "no concrete example after the follow-up")

    # C. Authenticity
    if a.get("specific_details"):
        fire("C.specific_details", "specific details: " + paraphrase)
    if a.get("admitted_mistake"):
        fire("C.admitted_mistake", "admitted a mistake: " + paraphrase)
    if a.get("vague_all_success"):
        fire("C.vague_all_success", "vague, only-success account")

    # D. Fit (P-J and P-O kept separate [LIT: kristof_brown2000])
    for v in a.get("values") or []:
        if v.get("value") in cfg["company_values"]:
            if v.get("direction") == "shown":
                rule = "D.value_shown"
            else:  # an honesty violation is an ethical one (DISGUST); the other values -> irritation (ANGER)
                rule = "D.ethics_violated" if v["value"] == "honesty" else "D.value_violated"
            fire(rule, f"{v['value']}: {v.get('evidence', '')}")
    if a.get("belittles_others"):
        fire("D.belittles_others", "belittles others: " + paraphrase)
    if a.get("off_topic"):
        fire("A.off_topic", "content unrelated to the question or the job")
    for c in a.get("capabilities") or []:
        rule = "D.capability_shown" if c.get("direction") == "shown" else "D.capability_gap"
        fire(rule, f"{c.get('capability', '')}: {c.get('evidence', '')}")
    if a.get("interest_in_company"):
        fire("D.interest_in_company", "expressed interest in the company")
    if cfg.get("similarity_bias") and a.get("shared_interest"):
        fire("D.shared_interest", a["shared_interest"])

    # Persona reactivity scales emotion changes [DESIGN]
    react = p.get("reactivity") or {}
    proposed = [(var, ch * react.get(var, 1.0), trig, rule) for var, ch, trig, rule in proposed]

    deltas = []
    totals = {}
    for var, ch, trig, rule in proposed:
        totals[var] = totals.get(var, 0.0) + ch
    applied = {var: max(-cap, min(cap, t)) for var, t in totals.items()}
    for var, ch, trig, rule in proposed:
        share = ch * (applied[var] / totals[var]) if totals[var] else 0.0
        deltas.append({"var": var, "change": round(share, 3), "trigger": trig, "rule": rule, "lit": RULE_LIT[rule]})
    for var, change in applied.items():
        target = st.state if var in st.state else st.emotions
        target[var] = _clamp(target[var] + change)

    # Initial impression forms in the first answers, from content [LIT: barrick2010, swider2016];
    # its weight then decays [DESIGN curve]. Delivery is never used (decision C1).
    content_now = (st.state["competence_impression"] + st.state["pj_fit"] + st.state["po_fit"]) / 3
    if st.answers_seen <= cfg["initial_turns"]:
        _move(st.state, "initial_impression", content_now, cap, deltas, "content of the early answers",
              "initial_impression")
    else:
        old = st.state["initial_weight"]
        st.state["initial_weight"] = round(old * cfg["initial_weight_decay"], 4)
        deltas.append({"var": "initial_weight", "change": round(st.state["initial_weight"] - old, 3),
                       "trigger": "later answers weigh more", "rule": "initial_weight_decay",
                       "lit": RULE_LIT["initial_weight_decay"]})

    # Confidence grows with content evidence [LIT: frieder2016 for the idea; rate DESIGN]
    evidence = sum(1 for d in deltas if d["rule"].startswith(("A.story", "C.", "D.")))
    if evidence:
        _move(st.state, "confidence", st.state["confidence"] + evidence * cfg["confidence_per_evidence"], cap,
              deltas, f"{evidence} pieces of content evidence", "confidence")

    # Felt emotions follow the state, gradually [DESIGN]
    for emotion, weights in cfg["emotion_targets"].items():
        target = sum(st.state[var] * w for var, w in weights.items()) / sum(weights.values())
        _move(st.emotions, emotion, target, cap * react.get(emotion, 1.0), deltas,
              "follows " + ", ".join(weights), "emotion_follows_state")

    if st.decided_at is None and st.state["confidence"] >= cfg["decision_confidence"]:
        st.decided_at = turn_label
        st.decision = decide(st, cfg, persona)
    return TurnResult(state=st, deltas=[d for d in deltas if d["change"]], probe=probe)


def _move(values: dict, var: str, target: float, cap: float, deltas: list, trigger: str, rule: str):
    change = max(-cap, min(cap, target - values[var]))
    if abs(change) < 1e-6:
        return
    values[var] = _clamp(values[var] + change)
    deltas.append({"var": var, "change": round(change, 3), "trigger": trigger, "rule": rule, "lit": RULE_LIT[rule]})


def score(st: InterviewerState, cfg: dict, persona: str) -> float:
    """The persona's weighted view of the state [LIT: graves_karren1992 that weights differ; DESIGN values]."""
    w = cfg["personas"][persona]["weights"]
    s = st.state
    initial = s["initial_impression"] * s["initial_weight"]  # first impression colours the view [LIT: swider2016]
    parts = {k: (initial if k == "initial_impression" else s[k]) for k in w}
    return sum(parts[k] * w[k] for k in w) / max(sum(w.values()), 1e-9)


def decide(st: InterviewerState, cfg: dict, persona: str) -> str:
    return "hire" if score(st, cfg, persona) >= cfg["hire_threshold"] else "no_hire"


def face_emotion(prev: InterviewerState, now: InterviewerState, cfg: dict) -> str:
    """Decision C2 [DESIGN]: the felt emotion that rose most this turn, mapped to a face emotion.
    Not live yet -- logged next to the classifier's emotion until the researcher approves the table."""
    rises = {e: now.emotions[e] - prev.emotions[e] for e in EMOTIONS if e in cfg["face_mapping"]}
    # [DESIGN] a negative emotion that rose wins over positive ones: openness about hiding a data
    # leak must not show as HAPPINESS (found in a live check 2026-11-19).
    for e in NEGATIVE_EMOTIONS:
        if e in rises and rises[e] > 1e-6:
            return cfg["face_mapping"][e]
    best = max(rises, key=lambda e: (rises[e], now.emotions[e]))
    return cfg["face_mapping"][best]
