import config
from engine import emotion_classifier
from engine.emotion_classifier import classify_emotion, derive_valence, derive_arousal, CORE_EMOTIONS


def test_classify_emotion_parses_valid_llm_response(monkeypatch):
    monkeypatch.setattr(
        emotion_classifier.llm_client, "call_llm",
        lambda **k: '{"emotion": "FEAR", "intensity": 2}'
    )
    result = classify_emotion("Tell me about a challenge", "I was scared I'd miss the deadline.")
    assert result == {"emotion": "FEAR", "intensity": 2, "trigger": ""}


def test_classify_emotion_strips_code_fences(monkeypatch):
    monkeypatch.setattr(
        emotion_classifier.llm_client, "call_llm",
        lambda **k: '```json\n{"emotion": "HAPPINESS", "intensity": 3}\n```'
    )
    result = classify_emotion("Q", "A")
    assert result == {"emotion": "HAPPINESS", "intensity": 3, "trigger": ""}


def test_classify_emotion_discards_cue_field_from_return_value(monkeypatch):
    """The chain-of-thought "cue" field is a reasoning scratchpad the model
    fills in before naming the emotion -- it must never appear in
    classify_emotion()'s return value, only emotion/intensity do."""
    monkeypatch.setattr(
        emotion_classifier.llm_client, "call_llm",
        lambda **k: '{"cue": "no complaints, flat factual tone", "emotion": "SURPRISE", "intensity": 2}'
    )
    result = classify_emotion("Tell me about yourself", "I have 5 years of experience in QA.")
    assert result == {"emotion": "SURPRISE", "intensity": 2, "trigger": ""}
    assert "cue" not in result


def test_classify_emotion_uses_higher_temperature_for_variety(monkeypatch):
    captured = {}

    def fake_call_llm(**kwargs):
        captured.update(kwargs)
        return '{"cue": "none", "emotion": "HAPPINESS", "intensity": 2}'

    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm", fake_call_llm)
    classify_emotion("Q", "A")

    assert captured["temperature"] == 0.8


def test_classify_emotion_falls_back_on_non_json(monkeypatch):
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm", lambda **k: "not json at all")
    result = classify_emotion("Q", "A")
    assert result == {"emotion": "SURPRISE", "intensity": 2, "trigger": ""}


def test_classify_emotion_falls_back_on_unknown_emotion(monkeypatch):
    monkeypatch.setattr(
        emotion_classifier.llm_client, "call_llm",
        lambda **k: '{"emotion": "LOVE", "intensity": 2}'
    )
    result = classify_emotion("Q", "A")
    assert result == {"emotion": "SURPRISE", "intensity": 2, "trigger": ""}


def test_classify_emotion_falls_back_on_out_of_range_intensity(monkeypatch):
    monkeypatch.setattr(
        emotion_classifier.llm_client, "call_llm",
        lambda **k: '{"emotion": "SADNESS", "intensity": 7}'
    )
    result = classify_emotion("Q", "A")
    assert result == {"emotion": "SURPRISE", "intensity": 2, "trigger": ""}


def test_classify_emotion_falls_back_on_missing_keys(monkeypatch):
    monkeypatch.setattr(
        emotion_classifier.llm_client, "call_llm",
        lambda **k: '{"emotion": "SADNESS"}'
    )
    result = classify_emotion("Q", "A")
    assert result == {"emotion": "SURPRISE", "intensity": 2, "trigger": ""}


def test_every_core_emotion_maps_to_a_valid_valence():
    for emotion in CORE_EMOTIONS:
        assert derive_valence(emotion) in config.VALENCE_LEVELS


def test_derive_arousal_covers_all_three_intensities():
    assert derive_arousal(1) == "low"
    assert derive_arousal(2) == "medium"
    assert derive_arousal(3) == "high"


def test_happiness_maps_to_high_valence():
    assert derive_valence("HAPPINESS") == "high"


def test_surprise_maps_to_medium_valence():
    assert derive_valence("SURPRISE") == "medium"


def test_negative_emotions_map_to_low_valence():
    for emotion in ("ANGER", "CONTEMPT", "DISGUST", "FEAR", "SADNESS"):
        assert derive_valence(emotion) == "low"


def test_excited_and_calm_map_to_high_valence():
    for emotion in ("EXCITED", "CALM"):
        assert derive_valence(emotion) == "high"


def test_bored_and_sleepy_map_to_low_valence():
    for emotion in ("BORED", "SLEEPY"):
        assert derive_valence(emotion) == "low"


def test_core_emotions_are_the_robot_gestures_without_calm():
    assert set(CORE_EMOTIONS) == {
        "ANGER", "CONTEMPT", "DISGUST", "FEAR", "HAPPINESS", "SADNESS", "SURPRISE",
        "EXCITED", "BORED", "SLEEPY",
    }


def test_intensity_1_is_raised_to_2(monkeypatch):
    """Reactions must be clearly visible: intensity is 2 or 3 only."""
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm",
                        lambda **k: '{"emotion": "SADNESS", "intensity": 1}')
    assert classify_emotion("Q", "A") == {"emotion": "SADNESS", "intensity": 2, "trigger": ""}


def test_prompt_asks_for_intensity_2_or_3_only(monkeypatch):
    captured = {}
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm",
                        lambda **k: captured.update(k) or '{"emotion": "FEAR", "intensity": 3}')
    classify_emotion("Q", "A")
    assert "2 (clear) or 3 (strong)" in captured["system"]


def test_recent_emotions_are_listed_in_the_message(monkeypatch):
    captured = {}
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm",
                        lambda **k: captured.update(k) or '{"emotion": "FEAR", "intensity": 3}')
    classify_emotion("Q", "A", recent_emotions=["HAPPINESS", "CALM"])
    assert ("Recent emotions you already showed: HAPPINESS, CALM. "
            "Prefer a different emotion unless this answer strongly demands the same one."
            ) in captured["user_message"]


def test_no_recent_emotions_no_list(monkeypatch):
    captured = {}
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm",
                        lambda **k: captured.update(k) or '{"emotion": "FEAR", "intensity": 3}')
    classify_emotion("Q", "A")
    assert "Recent emotions" not in captured["user_message"]


# ── trigger: what in the answer led to the emotion (2026-11-17 spec) ────────
def test_classifier_returns_trigger(monkeypatch):
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm",
                        lambda **k: '{"cue": "alone", "emotion": "SURPRISE", "intensity": 2, '
                                    '"trigger": "The candidate led a project alone as a junior."}')
    assert classify_emotion("Q", "A")["trigger"] == "The candidate led a project alone as a junior."


def test_classifier_fallback_has_empty_trigger(monkeypatch):
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm", lambda **k: "not json")
    assert classify_emotion("Q", "A")["trigger"] == ""


def test_classifier_trigger_flagged_by_guardrail_is_dropped(monkeypatch):
    monkeypatch.setattr(emotion_classifier.llm_client, "call_llm",
                        lambda **k: '{"emotion": "BORED", "intensity": 2, '
                                    '"trigger": "The candidate seemed nervous and gave a short answer."}')
    result = classify_emotion("Q", "A")
    assert result["emotion"] == "BORED" and result["trigger"] == ""


def test_classifier_prompt_asks_for_a_content_trigger():
    assert '"trigger"' in emotion_classifier._SYSTEM_PROMPT
    assert "CONTENT" in emotion_classifier._SYSTEM_PROMPT


def test_calm_is_not_offered():
    # Researcher decision 2026-11-19: a calm reaction sounded strange in a job interview.
    assert "CALM" not in emotion_classifier.CORE_EMOTIONS
    assert "CALM" not in emotion_classifier._SYSTEM_PROMPT
    assert len(emotion_classifier.CORE_EMOTIONS) == 10


def test_every_emotion_has_an_interviewer_appraisal_in_the_prompt():
    """2026-11-19: the emotion is an interviewer's appraisal of the answer's content."""
    from prompts.interviewer_appraisal_prompt import APPRAISALS
    assert set(APPRAISALS) == set(emotion_classifier.CORE_EMOTIONS)
    for emotion, row in APPRAISALS.items():
        assert row in emotion_classifier._SYSTEM_PROMPT, emotion
    assert "independent of how good or bad" not in emotion_classifier._SYSTEM_PROMPT
    assert "Never from delivery" in emotion_classifier._SYSTEM_PROMPT


def test_hard_situation_rule_is_in_the_classifier_prompt():
    """Researcher decision 2026-12-12 (docs/superpowers/specs/2026-12-12-hard-situation-reactions-design.md)."""
    from engine import emotion_classifier as ec
    assert ec.HARD_SITUATION_RULE in ec._SYSTEM_PROMPT
    for phrase in ("never, by itself, a reason for a negative emotion", "blaming others",
                   "hiding or denying", "doing nothing", "describe someone else's behaviour"):
        assert phrase in ec.HARD_SITUATION_RULE


def test_fear_and_contempt_rows_no_longer_fire_on_the_hard_event_itself():
    from prompts.interviewer_appraisal_prompt import APPRAISALS
    assert "a serious mistake" not in APPRAISALS["FEAR"]
    assert "hiding a mistake or doing nothing about it" in APPRAISALS["FEAR"]
    assert "not describing someone else's bad behaviour" in APPRAISALS["CONTEMPT"]
    assert "firm boundary with someone who behaved abusively" in APPRAISALS["CONTEMPT"]
