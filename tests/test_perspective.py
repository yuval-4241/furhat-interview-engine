"""The Perspective Conversation is built from the trace only: every claim maps to a logged delta."""

import json
from pathlib import Path

import pytest

from engine import interviewer, perspective

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.setattr(interviewer, "LOG_DIR", tmp_path)
    s = {"id": "s1", "language": "he", "participant_gender": "female"}
    answers = []
    for name in ("storyteller", "situation_only", "polished_faker", "honest_with_mistake"):
        answers += json.loads((FIXTURES / f"{name}.json").read_text())["answers"]
    for i, ans in enumerate(answers, 1):
        interviewer.process_answer(s, {"id": f"t{i}", "order": i}, "q",
                                   [{"speaker": "participant", "text": ans["text"]}], [],
                                   appraise=lambda *a, ap=ans["appraisal"]: ap)
    return s


def test_debrief_covers_the_eight_topics(session):
    d = perspective.build_debrief(interviewer.read_trace("s1"))
    for key in ("emotional_arc", "turning_points", "first_impression", "stories", "trust", "fit", "decision",
                "possible_biases", "counterfactual"):
        assert key in d, key
    assert 2 <= len(d["turning_points"]) <= 4
    assert "pj_fit" in d["fit"] and "po_fit" in d["fit"] and "airport_test" not in d["fit"]  # similarity off
    assert any(not s["convincing"] for s in d["stories"])  # the situation-only story was incomplete


def test_every_claim_maps_to_a_logged_delta(session):
    records = interviewer.read_trace("s1")
    d = perspective.build_debrief(records)
    assert perspective.claims_are_traceable(d, records)


def test_an_invented_turning_point_is_caught(session):
    records = interviewer.read_trace("s1")
    d = perspective.build_debrief(records)
    d["turning_points"].append({"turn": 99, "said": "never said", "changes": [
        {"turn": 99, "var": "interest", "change": 0.1, "trigger": "invented", "rule": "C.specific_details", "lit": []}]})
    assert not perspective.claims_are_traceable(d, records)


def test_export_writes_debrief_json(session, tmp_path):
    d = perspective.export("s1")
    saved = json.loads((tmp_path / "s1" / "debrief.json").read_text())
    assert saved["turns"] == d["turns"] and saved["decision"] == d["decision"]


def test_no_trace_gives_an_empty_debrief(tmp_path, monkeypatch):
    monkeypatch.setattr(interviewer, "LOG_DIR", tmp_path)
    assert perspective.build_debrief([]) == {"turns": 0}


# --- EMAD 6: the participant's reflection compared to the internal log (2026-11-20) ---

def _rec(turn, emotions, prev_emotions=None):
    return {"turn": turn, "state": {}, "emotions": emotions, "deltas": [], "persona": "Examiner"}


def _emotions(**over):
    from engine import interviewer_state as ist
    cfg = ist.load_config()
    e = dict(cfg["initial_emotions"])
    e.update(over)
    return e


def test_internal_emotion_spans_the_whole_question_with_its_probes():
    records = [_rec(1, _emotions()),
               _rec(2, _emotions(confusion=0.2)),        # the first answer
               _rec("2.1", _emotions(confusion=0.2, disdain=0.17))]  # after a probe
    got = perspective.internal_at(records, 2)
    assert got["emotion"] == "CONTEMPT"  # disdain rose over the question
    assert got["rose"][0] == "disdain" and "confusion" in got["rose"]


def test_no_trace_for_the_turn_gives_nothing():
    assert perspective.internal_at([_rec(1, _emotions())], 5) == {}


def test_compare_moments_reuses_the_face_grade_when_both_agree():
    records = [_rec(1, _emotions(disdain=0.17))]
    turns = [{"order": 1, "target_emotion": "CONTEMPT"}]
    moments = [{"turn_order": 1, "emotion_named": "בוז", "emotion_result": "Correct"}]
    calls = []
    out = perspective.compare_moments(moments, turns, records, grade=lambda *a: calls.append(a))
    assert calls == []  # same emotion -> no second grading
    assert out["moments"][0]["internal_result"] == "Correct" and out["moments"][0]["agree"]
    assert out["summary"] == {"moments": 1, "correct_vs_face": 1, "correct_vs_internal": 1, "face_and_internal_agree": 1}


def test_compare_moments_grades_against_the_internal_emotion_when_they_differ():
    records = [_rec(1, _emotions(aversion=0.17))]  # internal: DISGUST
    turns = [{"order": 1, "target_emotion": "ANGER"}]
    moments = [{"turn_order": 1, "emotion_named": "נגעל", "emotion_result": "Wrong"},
               {"turn_order": None, "emotion_named": "שמח", "emotion_result": ""}]
    out = perspective.compare_moments(moments, turns, records,
                                      grade=lambda emotion, text: {"result": "Correct" if emotion == "DISGUST" else "Wrong"})
    m = out["moments"][0]
    assert (m["face_emotion"], m["internal_emotion"], m["internal_result"], m["agree"]) == ("ANGER", "DISGUST", "Correct", False)
    assert out["moments"][1]["internal_result"] == ""  # an unmatched moment is not graded
    assert out["summary"]["correct_vs_face"] == 0 and out["summary"]["correct_vs_internal"] == 1
