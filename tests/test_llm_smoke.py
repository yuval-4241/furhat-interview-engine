"""Real-LLM smoke checks for the new prompts (spec "Testing"). Skipped by
default; run with: RUN_LLM_SMOKE=1 pytest tests/test_llm_smoke.py -v"""

import os

import pytest

from engine import acknowledgement
import config
from connectors import llm_client
from engine import pe_check
from prompts.acknowledgement_prompt import FALLBACK_LINES

pytestmark = pytest.mark.skipif(os.environ.get("RUN_LLM_SMOKE") != "1",
                                reason="real LLM calls; set RUN_LLM_SMOKE=1")

SAMPLE_ANSWERS = [
    ("Tell me about yourself.", "I studied industrial engineering and worked two years in logistics."),
    ("What are your strengths?", "I'm very precise. I check every number twice."),
    ("Why do you want this job?", "Um. I don't know. Money, I guess."),
]


@pytest.fixture(autouse=True)
def fast_model():
    with llm_client.model_override(config.MODEL_FAST):
        yield


@pytest.mark.parametrize("question,answer", SAMPLE_ANSWERS)
def test_acknowledgement_is_generated_and_passes_guardrail(question, answer):
    ack = acknowledgement.acknowledge(question, answer, language="en")
    assert ack["line"] != FALLBACK_LINES["en"]
    assert ack["guardrail_flag"] is False


@pytest.mark.parametrize("answer,expected", [("כמה מאושר", "Correct"), ("התלהבת", "Partial")])
def test_pe_check_spec_examples(answer, expected):
    assert pe_check.grade_pe_answer("HAPPINESS", answer)["result"] == expected


# --- Hard-situation questions (researcher decision 2026-12-12) ---
from engine.emotion_classifier import classify_emotion, derive_valence  # noqa: E402

CUSTOMER_Q = "תאר/י מצב שבו היית צריך/ה להתמודד עם לקוח קשה."
CUSTOMER_A = ("היה לקוח שקילל בחנות, התנהג לא יפה ודיבר בצורה מגעילה לאנשים. החלטתי שאני לא נותנת "
              "שירות לאדם שמתנהג כך, קראתי למנהלת ויחד התקשרנו למשטרה כדי להרחיק אותו מהחנות.")
MISTAKE_Q = "האם טעית פעם? איך התמודדת עם זה?"
MISTAKE_A = ("כן, ברור שטעיתי. בחברת הייטק הבטחתי ללקוח משהו שבסוף החברה לא סיפקה, והלקוח זכר את זה. "
             "למדתי לא להבטיח כשאני לא בטוחה: קודם לבדוק אם אנחנו יכולים, ורק אז להבטיח.")
BLAME_A = ("כן, אבל זו לא באמת הייתה טעות שלי. הצוות לא הכין את החומר, המנהל לא הסביר כלום, "
           "ולכן הפרויקט נכשל. אני עשיתי הכל נכון.")


def test_hard_situations_handled_well_get_no_contempt_or_fear():
    for q, a in ((CUSTOMER_Q, CUSTOMER_A), (MISTAKE_Q, MISTAKE_A)):
        assert classify_emotion(q, a)["emotion"] not in ("CONTEMPT", "FEAR")


def test_blaming_only_others_still_gets_a_negative_face():
    assert derive_valence(classify_emotion(MISTAKE_Q, BLAME_A)["emotion"]) == "low"
