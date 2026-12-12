import pytest
from engine import reaction_line
from prompts.reaction_line_prompt import FALLBACK_LINES
from engine.emotion_classifier import CORE_EMOTIONS


def _fake(monkeypatch, line, seen=None):
    def fake(system, user_message):
        if seen is not None:
            seen.update(system=system, user=user_message)
        return line
    monkeypatch.setattr(reaction_line.llm_line, "request_line", fake)


def test_returns_the_generated_line_and_sends_emotion_gender_and_answer(monkeypatch):
    seen = {}
    _fake(monkeypatch, "אוי, ביטלו לך את הטיסה לספרד?", seen)

    line = reaction_line.generate("SADNESS", 3, "ספר על אכזבה", "הטיול לספרד בוטל",
                                  "he", participant_gender="female", robot_gender="male")

    assert line == "אוי, ביטלו לך את הטיסה לספרד?"
    assert "SADNESS" in seen["system"] and "strong" in seen["system"]
    assert "masculine form" in seen["system"] and "feminine form" in seen["system"]
    assert "הטיול לספרד בוטל" in seen["user"]


def test_line_that_names_the_emotion_falls_back(monkeypatch):
    """The PE question asks what the robot felt; the line must not give it away."""
    _fake(monkeypatch, "זה ממש עצב לשמוע את זה")
    assert reaction_line.generate("SADNESS", 2, "Q", "A") == FALLBACK_LINES["he"]["SADNESS"]


def test_line_with_an_emotion_word_falls_back(monkeypatch):
    _fake(monkeypatch, "אני ממש שמח בשבילך")
    assert reaction_line.generate("HAPPINESS", 2, "Q", "A") == FALLBACK_LINES["he"]["HAPPINESS"]


def test_flagged_line_falls_back(monkeypatch):
    _fake(monkeypatch, "תשובה מעולה, ספר עוד")
    assert reaction_line.generate("EXCITED", 3, "Q", "A") == FALLBACK_LINES["he"]["EXCITED"]


def test_llm_failure_falls_back(monkeypatch):
    _fake(monkeypatch, None)
    assert reaction_line.generate("FEAR", 2, "Q", "A") == FALLBACK_LINES["he"]["FEAR"]


def test_every_emotion_has_a_fallback_that_does_not_name_it():
    for lang, lines in FALLBACK_LINES.items():
        assert set(CORE_EMOTIONS) <= set(lines), lang  # CALM stays for earlier sessions (2026-11-19)
    for emotion, line in FALLBACK_LINES["he"].items():
        assert not reaction_line.names_emotion(emotion, line), emotion


def test_prompt_asks_for_two_sentences_and_a_closing_remark_that_is_never_a_question(monkeypatch):
    seen = {}
    _fake(monkeypatch, "line", seen)
    reaction_line.generate("SURPRISE", 2, "Q", "A")
    assert "2 sentences, plus an optional third" in seen["system"]
    assert "Never a question" in seen["system"]
    assert "ONE short sentence" not in seen["system"]


def test_prompt_sentence_two_is_an_inner_reaction_never_named_or_graded():
    """Researcher decisions 2026-11-18: sentence 2 is the robot's inner reaction as a person
    (no assessment of meaning, severity or fit), never naming the feeling, and no questions."""
    from prompts.reaction_line_prompt import REACTION_LINE_SYSTEM_PROMPT as p
    assert "never by naming it" in p
    assert "זה מפתיע אותי" in p  # listed as forbidden: it would give away the PE answer
    assert "No questions at all" in p


def test_sentence_two_expresses_the_interviewers_appraisal_of_the_content(monkeypatch):
    """2026-11-19 (researcher): the reaction expresses the interviewer's appraisal (fit, value,
    risk) from the content -- e.g. HAPPINESS: a good fit -- never the delivery."""
    from prompts.interviewer_appraisal_prompt import APPRAISALS
    seen = {}
    monkeypatch.setattr(reaction_line.llm_line, "request_line",
                        lambda system, user: seen.update(system=system) or "בנית דשבורד לצוות. זה בדיוק מה שאנחנו צריכים.")
    reaction_line.generate("HAPPINESS", 2, "שאלה", "תשובה", "he")
    assert APPRAISALS["HAPPINESS"] in seen["system"]
    assert APPRAISALS["FEAR"] not in seen["system"]  # only the shown emotion's appraisal
    assert "how they answered" in seen["system"]  # delivery stays off-limits


def test_sentence_two_is_a_restrained_interviewer_reaction():
    from prompts.reaction_line_prompt import REACTION_LINE_SYSTEM_PROMPT as p
    assert "real job interviewer" in p and "No body sensations" in p and "no exaggeration" in p


@pytest.mark.parametrize("emotion,line", [
    ("CONTEMPT", "זלזול כזה בלקוחות לא מקובל אצלנו."),  # found in the 2026-11-19 sample run
    ("FEAR", "זה משהו מדאיג."),
    ("FEAR", "יש לי חשש מזה."),
    ("SURPRISE", "זה מפתיע."),
])
def test_noun_and_verb_forms_of_the_emotion_are_caught(emotion, line):
    assert reaction_line.names_emotion(emotion, line)


def test_sentence_two_is_softened_not_a_verdict():
    """2026-11-19 (researcher): a clear impression, but an interviewer's hesitation, not a verdict."""
    from prompts.reaction_line_prompt import REACTION_LINE_SYSTEM_PROMPT as p
    assert "no absolute verdicts" in p


def test_prompt_forbids_word_choice_comments_and_verdicts_on_the_candidate():
    """Researcher decision 2026-12-12: a live line said "בחרת לתאר לקוח בצורה כזו" and
    "זה בהחלט משהו שאצטרך לקחת בחשבון"."""
    from prompts.reaction_line_prompt import REACTION_LINE_SYSTEM_PROMPT as p
    assert "words or phrasing they chose" in p
    assert "never a verdict on the candidate" in p
    for example in ("the way you described", "raises a question mark for me",
                    "something I'll have to take into account"):
        assert example in p


def test_the_risk_example_shows_interest_not_a_verdict():
    """Final review 2026-12-12: the old risk example ("זה משהו שהייתי צריך לחשוב עליו") was almost the
    forbidden verdict; the researcher chose a new one."""
    from prompts.reaction_line_prompt import REACTION_LINE_SYSTEM_PROMPT as p
    assert "זה משהו שהייתי צריך לחשוב עליו" not in p
    assert "זה החלק שהייתי רוצה להבין יותר" in p
