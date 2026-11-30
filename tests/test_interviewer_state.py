"""The interviewer's state rules on the scripted candidates (tests/fixtures/). Only the
DIRECTION of change is asserted, never exact numbers (spec section 9)."""

import json
from pathlib import Path

import pytest

from engine import interviewer_state as ist

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def cfg():
    return ist.load_config()


def run(name, cfg, persona=None):
    """Feed a fixture's answers. An answer right after a probe belongs to the same question."""
    answers = json.loads((FIXTURES / f"{name}.json").read_text())["answers"]
    st = ist.InterviewerState.initial(cfg, persona)
    history, asked = [], []
    for i, ans in enumerate(answers, 1):
        res = ist.update(st, ans["appraisal"], i, asked, cfg, persona)
        history.append(res)
        st = res.state
        asked = asked + [res.probe] if res.probe else []
    return ist.InterviewerState.initial(cfg, persona), st, history


def rules(history):
    return [d["rule"] for r in history for d in r.deltas]


def test_storyteller_raises_interest_and_competence_with_few_probes(cfg):
    start, end, hist = run("storyteller", cfg)
    assert end.emotions["interest"] > start.emotions["interest"]
    assert end.state["competence_impression"] > start.state["competence_impression"]
    assert sum(1 for r in hist if r.probe) == 0


def test_self_describer_gets_one_probe_then_the_no_example_rule_only(cfg):
    """Researcher decision 2026-11-29: every answer type is treated the same -- no extra
    penalty for a self-description, only the no-example rule after the probe."""
    start, end, hist = run("self_describer", cfg)
    assert [r.probe for r in hist] == ["example", None]
    assert rules(hist[:1]) == []  # the first answer: a probe, no change
    assert "A.no_example_after_probes" in rules(hist[1:])
    assert end.state["competence_impression"] == start.state["competence_impression"]
    assert end.emotions["impatience"] > start.emotions["impatience"]


def test_situation_only_gets_targeted_probes_without_changing_values(cfg):
    """Researcher decision 2026-11-29: the missing action / result is asked about, but changes
    no value (a story must not end up worse than a self-description)."""
    start, end, hist = run("situation_only", cfg)
    assert hist[0].probe == "action"   # the first answer said only the situation
    assert hist[1].probe == "result"   # then the action came, but no result
    assert end.emotions["confusion"] == start.emotions["confusion"]
    assert not any(r.startswith("A.") for r in rules(hist))


@pytest.mark.parametrize("form", ["story", "pseudo_story", "exemplification", "value_opinion", "self_description"])
def test_the_answer_type_alone_changes_nothing(cfg, form):
    """Researcher decision 2026-11-29: the same content gives the same state whatever the type."""
    start = ist.InterviewerState.initial(cfg)
    res = ist.update(start, _ap(response_form=form), 1, [], cfg)
    assert res.deltas == [] and res.probe is None
    assert res.state.state == start.state and res.state.emotions == start.emotions


def test_no_example_after_the_probe_is_the_same_for_every_non_story_type(cfg):
    start = ist.InterviewerState.initial(cfg)
    ends = {form: ist.update(start, _ap(response_form=form, concrete_example=False), 1, ["example"], cfg).state
            for form in ("exemplification", "value_opinion", "self_description")}
    first = ends["exemplification"]
    for form, st in ends.items():
        assert (st.state, st.emotions) == (first.state, first.emotions), form


def test_polished_faker_raises_skepticism_and_lowers_trust(cfg):
    start, end, _ = run("polished_faker", cfg)
    assert end.emotions["skepticism"] > start.emotions["skepticism"]
    assert end.state["trust"] < start.state["trust"]


def test_honest_with_mistake_raises_trust(cfg):
    start, end, _ = run("honest_with_mistake", cfg)
    assert end.state["trust"] > start.state["trust"]
    assert end.emotions["trust"] > start.emotions["trust"]


def test_liking_spark_and_warmth_are_gone(cfg):
    """Researcher decision 2026-11-29: liking, pp_spark and warmth (and the similarity rule) removed."""
    for name in ("liking", "pp_spark"):
        assert name not in ist.STATE_VARS and name not in cfg["initial_state"]
    assert "warmth" not in ist.EMOTIONS and "warmth" not in cfg["initial_emotions"]
    assert "D.shared_interest" not in ist.RULE_LIT and "similarity_bias" not in cfg


def test_hesitant_delivery_does_not_lower_confidence(cfg):
    """Decision C1 (content only): the spec expected confidence to fall for hesitation; the
    researcher decided delivery never moves the state. The hesitant fixture has the same
    content evidence as a fluent answer, so its state must match a fluent one exactly."""
    _, hesitant, _ = run("hesitant", cfg)
    fluent = json.loads((FIXTURES / "hesitant.json").read_text())["answers"][0]["appraisal"]
    st = ist.update(ist.InterviewerState.initial(cfg), fluent, 1, [], cfg).state
    assert hesitant.state == st.state
    assert hesitant.state["confidence"] >= ist.InterviewerState.initial(cfg).state["confidence"]


def test_no_change_exceeds_the_cap(cfg):
    big = {"paraphrase": "x", "response_form": "story", "sar": {"situation": True, "action": True, "result": True},
           "concrete_example": True, "specific_details": True, "admitted_mistake": True, "vague_all_success": False,
           "values": [{"value": v, "direction": "shown", "evidence": "e"} for v in cfg["company_values"]],
           "capabilities": [{"capability": "c", "direction": "shown", "evidence": "e"}] * 5,
           "interest_in_company": True}
    start = ist.InterviewerState.initial(cfg)
    end = ist.update(start, big, 1, [], cfg).state
    for var in ist.STATE_VARS:
        assert abs(end.state[var] - start.state[var]) <= cfg["max_change_per_turn"] + 1e-9, var
    for e in ist.EMOTIONS:
        assert abs(end.emotions[e] - start.emotions[e]) <= cfg["max_change_per_turn"] + 1e-9, e


def test_every_change_names_its_trigger_rule_and_grounding(cfg):
    _, _, hist = run("storyteller", cfg)
    for r in hist:
        for d in r.deltas:
            assert d["trigger"] and d["rule"] in ist.RULE_LIT and d["lit"] == ist.RULE_LIT[d["rule"]]


def test_the_same_transcript_gives_different_decisions_across_personas(cfg):
    """[LIT: graves_karren1992]: interviewers weight the same criteria differently -- the same
    candidate is hired by some personas and not by others."""
    # honest_with_mistake (since 2026-11-29; situation_only no longer carries enough evidence)
    decisions = {p: ist.decide(run("honest_with_mistake", cfg, p)[1], cfg, p) for p in cfg["personas"]}
    assert set(decisions.values()) == {"hire", "no_hire"}
    scores = {p: ist.score(run("honest_with_mistake", cfg, p)[1], cfg, p) for p in cfg["personas"]}
    assert len({round(v, 4) for v in scores.values()}) == len(cfg["personas"])


def test_face_mapping_is_one_of_the_ten(cfg):
    start, end, _ = run("storyteller", cfg)
    from engine.emotion_classifier import CORE_EMOTIONS
    assert ist.face_emotion(start, end, cfg) in CORE_EMOTIONS


def test_decision_is_recorded_when_confidence_reaches_the_threshold(cfg):
    st = ist.InterviewerState.initial(cfg)
    answers = json.loads((FIXTURES / "storyteller.json").read_text())["answers"] * 4
    for i, ans in enumerate(answers, 1):
        st = ist.update(st, ans["appraisal"], i, [], cfg).state
    assert st.decided_at is not None and st.decision in ("hire", "no_hire")


def _ap(**kw):
    base = {"paraphrase": "x", "response_form": "story", "sar": {"situation": True, "action": True, "result": True},
            "concrete_example": True, "specific_details": False, "admitted_mistake": False,
            "vague_all_success": False, "values": [], "capabilities": [], "interest_in_company": False,
            }
    return {**base, **kw}


def test_a_values_violation_raises_irritation_and_maps_to_anger(cfg):
    """Researcher request 2026-11-19: the mapping can reach ANGER (appraisal table: a values mismatch)."""
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(values=[{"value": "responsibility", "direction": "violated", "evidence": "left the task to others"}])
    end = ist.update(start, ap, 1, [], cfg).state
    assert end.emotions["irritation"] > start.emotions["irritation"]
    assert ist.face_emotion(start, end, cfg) == "ANGER"


def test_a_capability_gap_raises_disappointment_and_maps_to_sadness(cfg):
    """Researcher request 2026-11-19: the mapping can reach SADNESS (appraisal table: a missed opportunity)."""
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(capabilities=[{"capability": "debugging", "direction": "gap", "evidence": "couldn't find the bug"}])
    end = ist.update(start, ap, 1, [], cfg).state
    assert end.emotions["disappointment"] > start.emotions["disappointment"]
    assert ist.face_emotion(start, end, cfg) == "SADNESS"


def test_the_starting_emotions_sit_at_their_neutral_targets(cfg):
    """Otherwise an emotion drifts on the first answer whatever was said (found 2026-11-19:
    enthusiasm started at 0.3 and every first answer mapped to EXCITED)."""
    s = cfg["initial_state"]
    for emotion, weights in cfg["emotion_targets"].items():
        target = sum(s[var] * w for var, w in weights.items()) / sum(weights.values())
        assert cfg["initial_emotions"][emotion] == pytest.approx(target), emotion



def test_an_honesty_violation_raises_aversion_and_maps_to_disgust(cfg):
    """Appraisal table DISGUST: an ethical violation (dishonesty). Honesty -> disgust, the other values -> anger."""
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(values=[{"value": "honesty", "direction": "violated", "evidence": "hid a data leak"}])
    end = ist.update(start, ap, 1, [], cfg).state
    assert end.emotions["aversion"] > start.emotions["aversion"]
    assert end.emotions["irritation"] == start.emotions["irritation"]
    assert ist.face_emotion(start, end, cfg) == "DISGUST"


def test_belittling_others_raises_disdain_and_maps_to_contempt(cfg):
    start = ist.InterviewerState.initial(cfg)
    end = ist.update(start, _ap(belittles_others=True), 1, [], cfg).state
    assert end.emotions["disdain"] > start.emotions["disdain"]
    assert ist.face_emotion(start, end, cfg) == "CONTEMPT"


def test_off_topic_content_raises_disengagement_and_maps_to_sleepy(cfg):
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(response_form="value_opinion", concrete_example=True, off_topic=True)
    end = ist.update(start, ap, 1, [], cfg).state
    assert end.emotions["disengagement"] > start.emotions["disengagement"]
    assert ist.face_emotion(start, end, cfg) == "SLEEPY"


def test_the_mapping_can_reach_all_ten_face_emotions(cfg):
    from engine.emotion_classifier import CORE_EMOTIONS
    assert set(cfg["face_mapping"].values()) == set(CORE_EMOTIONS)


def test_a_negative_emotion_wins_the_face_over_rising_trust(cfg):
    """Live check 2026-11-19: openly telling how you hid a data leak raised trust more than aversion,
    and the mapping showed HAPPINESS. A negative emotion that rose now wins."""
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(specific_details=True, admitted_mistake=True,
             values=[{"value": "honesty", "direction": "violated", "evidence": "hid the leak"}])
    end = ist.update(start, ap, 1, [], cfg).state
    assert end.emotions["trust"] - start.emotions["trust"] > end.emotions["aversion"] - start.emotions["aversion"]
    assert ist.face_emotion(start, end, cfg) == "DISGUST"


def test_the_most_specific_negative_emotion_wins(cfg):
    """Live check 2026-11-19: belittling customers also violated cooperation, and hiding a leak also
    violated responsibility; the specific emotion (CONTEMPT / DISGUST) must win over ANGER."""
    start = ist.InterviewerState.initial(cfg)
    belittle = _ap(belittles_others=True, values=[{"value": "cooperation", "direction": "violated", "evidence": "e"},
                                                  {"value": "fairness", "direction": "violated", "evidence": "e"}])
    assert ist.face_emotion(start, ist.update(start, belittle, 1, [], cfg).state, cfg) == "CONTEMPT"
    leak = _ap(values=[{"value": "honesty", "direction": "violated", "evidence": "e"},
                       {"value": "responsibility", "direction": "violated", "evidence": "e"}])
    assert ist.face_emotion(start, ist.update(start, leak, 1, [], cfg).state, cfg) == "DISGUST"
