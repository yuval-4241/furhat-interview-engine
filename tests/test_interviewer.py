"""The interviewer emotion layer end to end: trace records, Retry safety, the tone check and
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
    for key in ("turn", "persona", "response_type", "sar", "state", "emotions", "deltas", "expression", "note",
                "consistency_ok"):
        assert key in rec, key
    assert rec["probe"] == "action" and rec["probe_text"] == "ומה את עשית שם, בעצמך?"
    assert "probe_action" in rec["expression"]["behaviors"]
    assert rec["note"].startswith("[NOTE turn 7]") and "Next move: probe the action" in rec["note"]
    assert len(interviewer.read_trace("s1")) == 1


def test_a_retry_does_not_write_the_same_answer_twice():
    ap = appraisals("storyteller")[0]
    convo = [{"speaker": "robot", "text": "q"}, {"speaker": "participant", "text": "a"}]
    calls = []
    first = interviewer.process_answer(SESSION, TURN, "q", convo, [], appraise=lambda *a: calls.append(1) or ap)
    again = interviewer.process_answer(SESSION, TURN, "q", convo, [], appraise=lambda *a: calls.append(1) or ap)
    assert first == again and calls == [1] and len(interviewer.read_trace("s1")) == 1


def test_the_state_carries_over_between_questions():
    aps = appraisals("storyteller")
    interviewer.process_answer(SESSION, {"id": "t1", "order": 1}, "q", [{"speaker": "participant", "text": "a"}],
                               [], appraise=lambda *a: aps[0])
    rec = interviewer.process_answer(SESSION, {"id": "t2", "order": 2}, "q", [{"speaker": "participant", "text": "b"}],
                                     [], appraise=lambda *a: aps[1])
    start = ist.InterviewerState.initial(ist.load_config())
    assert rec["answers_seen"] == 2 and rec["state"]["competence_impression"] > start.state["competence_impression"]


def test_the_tone_check_catches_a_warm_reply_while_skeptical():
    cfg = ist.load_config()
    faker = appraisals("polished_faker")
    for i, ap in enumerate(faker * 4, 1):  # repeated vague success -> skepticism above the threshold
        rec = interviewer.process_answer(SESSION, {"id": f"t{i}", "order": i}, "q",
                                         [{"speaker": "participant", "text": f"a{i}"}], ["example"],
                                         appraise=lambda *a, ap=ap: ap)
    assert rec["emotions"]["skepticism"] > cfg["consistency_skepticism"]
    last = rec["turn_id"]
    assert interviewer.check_reply("s1", last, "איזה יופי, תשובה מעולה!") is False
    assert interviewer.check_reply("s1", last, "הבנתי. נמשיך לשאלה הבאה.") is True
    assert any(r.get("warning") == "tone_mismatch" for r in interviewer.read_trace("s1"))


def test_the_appraisal_uses_its_own_fast_model_role(monkeypatch):
    """Researcher decision 2026-11-19: the per-answer appraisal runs on its own role (Gemini)."""
    from engine import appraisal
    seen = {}
    monkeypatch.setattr(appraisal.llm_client, "call_llm", lambda **k: seen.update(k) or "{}")
    appraisal.appraise("q", "Candidate: a", ist.load_config())
    assert seen["role"] == "appraisal"
