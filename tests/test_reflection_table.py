"""The reflection table (2026-11-20): the participant's words -> key words -> which emotion they
point to (approved dictionary first, then the LLM), next to what the robot showed and thought."""

import json

import pytest

from engine import reflection_table as rt
from prompts.reflection_words_prompt import FACE_FEATURES

EMOTIONS = ("HAPPINESS", "EXCITED", "SURPRISE", "FEAR", "SADNESS", "ANGER", "DISGUST", "CONTEMPT", "BORED", "SLEEPY")


def test_every_face_emotion_has_a_feature_description():
    assert set(FACE_FEATURES) == set(EMOTIONS)
    assert all(FACE_FEATURES[e].strip() for e in EMOTIONS)


def _llm(words):
    return lambda quote: words


def test_an_approved_dictionary_entry_overrides_the_llm():
    lex = {"חיוך רחב": {"emotion": "HAPPINESS", "type": "face", "status": "approved"}}
    words = rt.key_words("הוא חייך חיוך רחב", lex, _llm([{"phrase": "חיוך רחב", "type": "face", "emotion": "EXCITED"}]))
    assert words == [{"phrase": "חיוך רחב", "type": "face", "emotion": "HAPPINESS", "source": "dictionary"}]


def test_a_dictionary_phrase_is_found_even_when_the_llm_misses_it():
    lex = {"גבות למעלה": {"emotion": "SURPRISE", "type": "face", "status": "approved"}}
    words = rt.key_words("הגבות שלו היו גבות למעלה", lex, _llm([]))
    assert words[0]["emotion"] == "SURPRISE" and words[0]["source"] == "dictionary"


def test_a_rejected_phrase_points_to_nothing():
    lex = {"נראה": {"emotion": "", "type": "behavior", "status": "rejected"}}
    words = rt.key_words("הוא נראה", lex, _llm([{"phrase": "נראה", "type": "behavior", "emotion": "SADNESS"}]))
    assert words[0]["emotion"] == ""


def test_llm_words_must_be_in_the_quote_and_use_known_values():
    words = rt.key_words("הוא כעס", {}, _llm([{"phrase": "כעס", "type": "emotion_word", "emotion": "ANGER"},
                                             {"phrase": "לא נאמר", "type": "face", "emotion": "FEAR"},
                                             {"phrase": "הוא", "type": "x", "emotion": "NOPE"}]))
    assert words == [{"phrase": "הוא", "type": "", "emotion": "", "source": "llm"},  # in the quote's order
                     {"phrase": "כעס", "type": "emotion_word", "emotion": "ANGER", "source": "llm"}]


def test_points_to_is_the_most_named_emotion_and_ignores_reasons():
    words = [{"emotion": "HAPPINESS", "type": "face"}, {"emotion": "SURPRISE", "type": "face"},
             {"emotion": "HAPPINESS", "type": "emotion_word"}, {"emotion": "ANGER", "type": "reason"},
             {"emotion": "ANGER", "type": "reason"}]
    assert rt.points_to(words) == "HAPPINESS"
    assert rt.points_to([]) == ""


def test_new_llm_words_are_added_as_pending_and_approved_ones_stay():
    lex = {"חיוך רחב": {"emotion": "HAPPINESS", "type": "face", "status": "approved"}}
    rt.add_pending(lex, [{"phrase": "חיוך רחב", "type": "face", "emotion": "HAPPINESS", "source": "dictionary"},
                         {"phrase": "גבות מכווצות", "type": "face", "emotion": "ANGER", "source": "llm"},
                         {"phrase": "כי", "type": "", "emotion": "", "source": "llm"}])
    assert lex["חיוך רחב"]["status"] == "approved"
    assert lex["גבות מכווצות"] == {"emotion": "ANGER", "type": "face", "status": "pending"}
    assert "כי" not in lex  # nothing to approve


def test_lexicon_round_trip(tmp_path):
    path = tmp_path / "lex.json"
    assert rt.load_lexicon(path) == {}
    rt.save_lexicon({"א": {"emotion": "FEAR", "type": "face", "status": "pending"}}, path)
    assert json.loads(path.read_text(encoding="utf-8"))["א"]["emotion"] == "FEAR"


def _trace_record(turn, emotions, deltas=()):
    return {"turn": turn, "state": {}, "emotions": emotions, "deltas": list(deltas), "persona": "Examiner"}


@pytest.fixture
def setup():
    from engine import interviewer_state as ist
    base = dict(ist.load_config()["initial_emotions"])
    happy = dict(base, warmth=0.6, enthusiasm=0.5)
    records = [_trace_record(3, happy, [{"var": "warmth", "change": 0.1, "trigger": "admitted a mistake and fixed it",
                                         "rule": "C.admitted_mistake", "lit": []}])]
    turns = [{"order": 3, "question_text": "ספרי על טעות", "target_emotion": "HAPPINESS",
              "emotion_trigger": "The candidate fixed the mistake the same day.", "robot_line": "יפה שתיקנת."}]
    moments = [{"turn_order": 3, "quote": "הוא חייך חיוך רחב כשסיפרתי שתיקנתי", "emotion_named": "",
                "reason_given": "כי תיקנתי", "emotion_result": "Wrong", "reason_result": "Matches"}]
    return moments, turns, records


def test_a_row_shows_said_words_face_thought_and_the_bridged_match(setup):
    moments, turns, records = setup
    lex = {}
    rows = rt.build_rows(moments, turns, records, lex,
                         analyze=_llm([{"phrase": "חיוך רחב", "type": "face", "emotion": "HAPPINESS"},
                                       {"phrase": "תיקנתי", "type": "reason", "emotion": ""}]),
                         grade=lambda e, t: {"result": "Wrong"})
    r = rows[0]
    assert r["participant_said"] == "הוא חייך חיוך רחב כשסיפרתי שתיקנתי"
    assert "חיוך רחב" in r["key_words"] and "פנים" in r["key_words"]
    assert r["words_point_to"] == "HAPPINESS"
    assert r["robot_emotion"] == "HAPPINESS" and r["robot_face"] == FACE_FEATURES["HAPPINESS"]
    assert r["robot_said"] == "יפה שתיקנת."
    assert "fixed the mistake" in r["robot_thought"]
    assert r["match_face"] == "Correct"  # bridged: the words point to the shown emotion, though the LLM grade said Wrong
    assert "admitted a mistake" in r["internal_thought"]
    assert lex["חיוך רחב"]["status"] == "pending"  # the new mapping waits for the researcher


def test_write_xlsx(setup, tmp_path):
    import pandas as pd
    moments, turns, records = setup
    rows = rt.build_rows(moments, turns, records, {}, analyze=_llm([]), grade=lambda e, t: {"result": "Wrong"})
    path = rt.write_xlsx(rows, tmp_path / "t.xlsx")
    df = pd.read_excel(path)
    assert list(df.columns) == list(rt.COLUMNS.values()) and len(df) == 1
