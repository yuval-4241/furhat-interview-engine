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
        {"turn": 99, "var": "warmth", "change": 0.1, "trigger": "invented", "rule": "A.story", "lit": []}]})
    assert not perspective.claims_are_traceable(d, records)


def test_export_writes_debrief_json(session, tmp_path):
    d = perspective.export("s1")
    saved = json.loads((tmp_path / "s1" / "debrief.json").read_text())
    assert saved["turns"] == d["turns"] and saved["decision"] == d["decision"]


def test_no_trace_gives_an_empty_debrief(tmp_path, monkeypatch):
    monkeypatch.setattr(interviewer, "LOG_DIR", tmp_path)
    assert perspective.build_debrief([]) == {"turns": 0}
