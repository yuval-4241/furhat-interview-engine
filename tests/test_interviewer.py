"""The interviewer emotion layer end to end: trace records, Retry safety and
the follow-up probes in the Live flow (no LLM: the appraisal is scripted)."""

import json
from pathlib import Path

import pytest

from engine import interviewer
from engine import interviewer_state as ist

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def tmp_logs(tmp_path, monkeypatch):
    monkeypatch.setattr(interviewer, "LOG_DIR", tmp_path)
    return tmp_path


def appraisals(name):
    return [a["appraisal"] for a in json.loads((FIXTURES / f"{name}.json").read_text())["answers"]]


SESSION = {"id": "s1", "language": "he", "participant_gender": "female"}
TURN = {"id": "t1", "order": 7}


def test_a_record_per_answer_with_the_spec_fields():
    ap = appraisals("situation_only")[0]
    convo = [{"speaker": "robot", "text": "ספרי על תקלה"}, {"speaker": "participant", "text": "הייתה השבתה"}]
    rec = interviewer.process_answer(SESSION, TURN, "ספרי על תקלה", convo, [], appraise=lambda *a: ap)
    assert set(rec) == {"key", "turn", "turn_id", "question", "answer", "response_type", "sar", "state", "emotions",
                        "deltas", "probe", "probe_text", "face_emotion_mapped", "answers_seen", "note", "appraisal"}
    assert rec["probe"] == "action" and rec["probe_text"] == "ומה את עשית שם, בעצמך?"
    assert rec["note"].startswith("[NOTE turn 7]") and "Next move: probe the action" in rec["note"]
    assert len(interviewer.read_trace("s1")) == 1


def test_a_retry_does_not_write_the_same_answer_twice():
    ap = appraisals("storyteller")[0]
    convo = [{"speaker": "robot", "text": "q"}, {"speaker": "participant", "text": "a"}]
    calls = []
    first = interviewer.process_answer(SESSION, TURN, "q", convo, [], appraise=lambda *a: calls.append(1) or ap)
    again = interviewer.process_answer(SESSION, TURN, "q", convo, [], appraise=lambda *a: calls.append(1) or ap)
    assert first == again and calls == [1] and len(interviewer.read_trace("s1")) == 1


def test_an_old_trace_still_loads():
    """Old records hold removed variables (confidence; competence, pj_fit, interest) and lettered
    rule names; the variables are dropped and the letters stripped, the rest carries over."""
    cfg = ist.load_config()
    old = {"state": {**cfg["initial_state"], "confidence": 0.8, "pj_fit": 0.6, "competence_impression": 0.6},
           "emotions": {**cfg["initial_emotions"], "interest": 0.7}, "answers_seen": 4,
           "deltas": [{"var": "trust", "change": 0.06, "trigger": "t", "rule": "C.specific_details", "lit": []}]}
    path = interviewer.trace_path("old")
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({**old, "persona": "Examiner"}) + "\n" + json.dumps({"warning": "tone_mismatch"}) + "\n",
                    encoding="utf-8")
    records = interviewer.read_trace("old")
    assert len(records) == 1 and "persona" not in records[0]  # the old tone-warning line is skipped
    assert records[0]["deltas"][0]["rule"] == "specific_details"
    st = interviewer.state_from(records, cfg)
    assert set(st.state) == set(ist.STATE_VARS) and set(st.emotions) == set(ist.EMOTIONS) and st.answers_seen == 4


def test_the_state_carries_over_between_questions():
    aps = appraisals("storyteller")
    interviewer.process_answer(SESSION, {"id": "t1", "order": 1}, "q", [{"speaker": "participant", "text": "a"}],
                               [], appraise=lambda *a: aps[0])
    rec = interviewer.process_answer(SESSION, {"id": "t2", "order": 2}, "q", [{"speaker": "participant", "text": "b"}],
                                     [], appraise=lambda *a: aps[1])
    start = ist.InterviewerState.initial(ist.load_config())
    assert rec["answers_seen"] == 2 and rec["state"]["po_fit"] > start.state["po_fit"]


def test_the_appraisal_uses_its_own_fast_model_role(monkeypatch):
    """Researcher decision 2026-11-19: the per-answer appraisal runs on its own role (Gemini)."""
    from engine import appraisal
    seen = {}
    monkeypatch.setattr(appraisal.llm_client, "call_llm", lambda **k: seen.update(k) or "{}")
    appraisal.appraise("q", "Candidate: a", ist.load_config())
    assert seen["role"] == "appraisal"


def test_lesson_is_kept_only_as_a_real_boolean():
    from engine import appraisal
    cfg = ist.load_config()
    for raw, kept in ((True, True), (False, False), (None, None), ("false", None), ("null", None)):
        assert appraisal._normalise({"lesson": raw}, cfg)["lesson"] is kept
    assert appraisal.empty()["lesson"] is None


def test_the_lesson_probe_line():
    assert interviewer.probe_line("lesson", SESSION) == "ומה למדת מזה?"
