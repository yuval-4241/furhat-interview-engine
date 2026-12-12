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


def run(name, cfg):
    """Feed a fixture's answers. An answer right after a probe belongs to the same question."""
    answers = json.loads((FIXTURES / f"{name}.json").read_text())["answers"]
    st = ist.InterviewerState.initial(cfg)
    history, asked = [], []
    for i, ans in enumerate(answers, 1):
        res = ist.update(st, ans["appraisal"], asked, cfg)
        history.append(res)
        st = res.state
        asked = asked + [res.probe] if res.probe else []
    return ist.InterviewerState.initial(cfg), st, history


def rules(history):
    return [d["rule"] for r in history for d in r.deltas]


def test_storyteller_raises_trust_and_values_fit_with_few_probes(cfg):
    start, end, hist = run("storyteller", cfg)
    assert end.state["trust"] > start.state["trust"]
    assert end.state["po_fit"] > start.state["po_fit"]
    assert sum(1 for r in hist if r.probe) == 0


def test_self_describer_gets_one_probe_then_the_no_example_rule_only(cfg):
    """Researcher decision 2026-11-29: every answer type is treated the same -- no extra
    penalty for a self-description, only the no-example rule after the probe."""
    start, end, hist = run("self_describer", cfg)
    assert [r.probe for r in hist] == ["example", None]
    assert rules(hist[:1]) == []  # the first answer: a probe, no change
    assert "no_example_after_probes" in rules(hist[1:])
    assert end.state["po_fit"] == start.state["po_fit"]
    assert end.emotions["impatience"] > start.emotions["impatience"]


def test_situation_only_gets_targeted_probes_without_changing_values(cfg):
    """Researcher decision 2026-11-29: the missing action / result is asked about, but changes
    no value (a story must not end up worse than a self-description)."""
    start, end, hist = run("situation_only", cfg)
    assert hist[0].probe == "action"   # the first answer said only the situation
    assert hist[1].probe == "result"   # then the action came, but no result
    assert not any(r in ist.MISSING_CONTENT_RULES for r in rules(hist))


@pytest.mark.parametrize("form", ["story", "pseudo_story", "exemplification", "value_opinion", "self_description"])
def test_the_answer_type_alone_changes_nothing(cfg, form):
    """Researcher decision 2026-11-29: the same content gives the same state whatever the type."""
    start = ist.InterviewerState.initial(cfg)
    res = ist.update(start, _ap(response_form=form), [], cfg)
    assert res.deltas == [] and res.probe is None
    assert res.state.state == start.state and res.state.emotions == start.emotions


def test_no_example_after_the_probe_is_the_same_for_every_non_story_type(cfg):
    start = ist.InterviewerState.initial(cfg)
    ends = {form: ist.update(start, _ap(response_form=form, concrete_example=False), ["example"], cfg).state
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


def test_hesitant_delivery_moves_nothing(cfg):
    """Decision C1 (content only): the spec expected hesitation to lower the state; the
    researcher decided delivery never moves the state. The hesitant fixture has the same
    content evidence as a fluent answer, so its state must match a fluent one exactly."""
    _, hesitant, _ = run("hesitant", cfg)
    fluent = json.loads((FIXTURES / "hesitant.json").read_text())["answers"][0]["appraisal"]
    st = ist.update(ist.InterviewerState.initial(cfg), fluent, [], cfg).state
    assert hesitant.state == st.state


def test_every_value_stays_between_0_and_1(cfg):
    big = {"paraphrase": "x", "response_form": "story", "sar": {"situation": True, "action": True, "result": True},
           "concrete_example": True, "specific_details": True, "admitted_mistake": True, "vague_all_success": False,
           "values": [{"value": v, "direction": "shown", "evidence": "e"} for v in cfg["company_values"]],
           }
    st = ist.InterviewerState.initial(cfg)
    for _ in range(10):
        st = ist.update(st, big, [], cfg).state
    assert all(0.0 <= v <= 1.0 for v in list(st.state.values()) + list(st.emotions.values()))
    assert st.state["po_fit"] == 1.0


def test_every_change_names_its_trigger_rule_and_grounding(cfg):
    _, _, hist = run("storyteller", cfg)
    for r in hist:
        for d in r.deltas:
            assert d["trigger"] and d["rule"] in ist.RULE_LIT and d["lit"] == ist.RULE_LIT[d["rule"]]


def test_the_interviewer_has_exactly_these_parts(cfg):
    """The parts left after the researcher's 2026-12-11/12 decisions (personas, confidence, the hire
    decision, job fit, skills, the copying emotions, the cap, the tone check and the rules that never
    fired were removed). The code's lists and the config must agree."""
    assert set(cfg) == {"max_probes_per_question", "initial_turns", "initial_state", "initial_emotions",
                        "deltas", "company_values", "face_mapping"}
    assert set(ist.STATE_VARS) == set(cfg["initial_state"]) == {"initial_impression", "po_fit", "trust"}
    assert set(ist.EMOTIONS) == set(cfg["initial_emotions"])
    assert set(ist.CONTENT_RULES) == set(cfg["deltas"]) == set(ist.RULE_LIT) - {"initial_impression"}
    assert set(cfg["face_mapping"]) == set(ist.EMOTIONS) | {"trust", "po_fit"}

def test_face_mapping_is_one_of_the_ten(cfg):
    start, end, _ = run("storyteller", cfg)
    from engine.emotion_classifier import CORE_EMOTIONS
    assert ist.face_emotion(start, end, cfg) in CORE_EMOTIONS


def _ap(**kw):
    base = {"paraphrase": "x", "response_form": "story", "sar": {"situation": True, "action": True, "result": True},
            "concrete_example": True, "specific_details": False, "admitted_mistake": False,
            "vague_all_success": False, "values": [],
            }
    return {**base, **kw}


def test_a_values_violation_raises_irritation_and_maps_to_anger(cfg):
    """Researcher request 2026-11-19: the mapping can reach ANGER (appraisal table: a values mismatch)."""
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(values=[{"value": "responsibility", "direction": "violated", "evidence": "left the task to others"}])
    end = ist.update(start, ap, [], cfg).state
    assert end.emotions["irritation"] > start.emotions["irritation"]
    assert ist.face_emotion(start, end, cfg) == "ANGER"


def test_no_example_after_the_probe_raises_disappointment_and_maps_to_sadness(cfg):
    """Researcher request 2026-11-19: the mapping can reach SADNESS. Since 2026-12-12 (skills
    removed) only through 'no example after the follow-up'."""
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(response_form="self_description", concrete_example=False)
    end = ist.update(start, ap, ["example"], cfg).state
    assert end.emotions["disappointment"] > start.emotions["disappointment"]
    assert ist.face_emotion(start, end, cfg) == "SADNESS"


def test_values_fit_rising_maps_to_excited_and_trust_rising_to_happiness(cfg):
    """Since 2026-12-12 the meters themselves map (the copying emotions were removed)."""
    start = ist.InterviewerState.initial(cfg)
    shown = _ap(values=[{"value": "cooperation", "direction": "shown", "evidence": "helped a colleague"}])
    assert ist.face_emotion(start, ist.update(start, shown, [], cfg).state, cfg) == "EXCITED"
    assert ist.face_emotion(start, ist.update(start, _ap(admitted_mistake=True), [], cfg).state, cfg) == "HAPPINESS"


def test_off_topic_content_raises_disengagement_and_maps_to_sleepy(cfg):
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(response_form="value_opinion", concrete_example=True, off_topic=True)
    end = ist.update(start, ap, [], cfg).state
    assert end.emotions["disengagement"] > start.emotions["disengagement"]
    assert ist.face_emotion(start, end, cfg) == "SLEEPY"


def test_the_mapping_reaches_seven_face_emotions(cfg):
    """Researcher decisions 2026-12-12 removed the only routes to SURPRISE (interest, confusion),
    DISGUST (aversion) and CONTEMPT (disdain). The mapping is logged only; the robot's face
    (the classifier) still shows all ten."""
    from engine.emotion_classifier import CORE_EMOTIONS
    assert set(cfg["face_mapping"].values()) == set(CORE_EMOTIONS) - {"SURPRISE", "DISGUST", "CONTEMPT"}


def test_a_negative_emotion_wins_the_face_over_rising_trust(cfg):
    """Live check 2026-11-19: openly telling how you hid a data leak raised trust more than the
    negative emotion, and the mapping showed HAPPINESS. A negative emotion that rose now wins
    (since 2026-12-12 an honesty violation is a plain values violation -> ANGER)."""
    start = ist.InterviewerState.initial(cfg)
    ap = _ap(specific_details=True, admitted_mistake=True,
             values=[{"value": "honesty", "direction": "violated", "evidence": "hid the leak"}])
    end = ist.update(start, ap, [], cfg).state
    assert end.state["trust"] - start.state["trust"] > 0
    assert ist.face_emotion(start, end, cfg) == "ANGER"




# --- The lesson follow-up (researcher decision 2026-12-12) ---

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
    assert ist.update(start, _ap(), [], cfg).probe is None  # no key at all


def test_the_lesson_probe_respects_once_and_the_limit(cfg):
    start = ist.InterviewerState.initial(cfg)
    assert ist.update(start, _ap(lesson=False), ["lesson"], cfg).probe is None
    assert ist.update(start, _ap(lesson=False), ["action", "result", "example"], cfg).probe is None


def test_a_non_behavioural_question_gets_no_follow_up_and_no_missing_content_penalty(cfg):
    """Researcher decision 2026-12-12: follow-ups only on behavioural (PBDI) questions. "Tell me
    about yourself" without an example got "tell me about one specific time" -- out of place."""
    start = ist.InterviewerState.initial(cfg)
    no_example = _ap(response_form="self_description", concrete_example=False, lesson=False, specific_details=True)
    res = ist.update(start, no_example, ["example"], cfg, behavioural=False)
    assert res.probe is None
    assert "no_example_after_probes" not in rules([res])
    assert "specific_details" in rules([res])  # the interviewer still thinks about the content
    assert ist.update(start, no_example, [], cfg, behavioural=True).probe == "example"
