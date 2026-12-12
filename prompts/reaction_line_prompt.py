"""
Reaction-line prompt: the 2-3 sentences the robot says while its face shows
the classified emotion (replaces the placeholder 3x3 response bank as the
spoken reply, researcher decision 2026-11-14; 2-3 sentences instead of one,
researcher decision 2026-11-17). The line reacts to WHAT
the candidate said, in a tone that fits the emotion, and never names the
emotion -- the PE question right after asks the participant what the robot
felt. No-Masking: never grade the answer, never comment on how they spoke.

FALLBACK_LINES are gender-free on purpose (no first-person verb forms), so
one line per emotion fits every robot/participant gender. Researcher review:
these exact lines.
"""

# Sentence 2 = the robot's inner reaction as a person, never named and never an
# assessment of the answer (researcher decisions 2026-11-18, after a test showed
# the model grading the answer's meaning, severity and fit). 2026-11-19: short and
# restrained like a real interviewer, no body sensations or exaggeration (a test
# gave "I just can't sit still... it lifts all the energy in the room").
# 2026-11-19 (researcher): the reaction now expresses the interviewer's appraisal
# of the content (prompts/interviewer_appraisal_prompt.py) -- e.g. HAPPINESS = a
# good fit for the job/company -- replacing the 2026-11-18 "never judge" rule.
# Delivery stays off-limits (No-Masking). 2026-12-12 (researcher): no comments on the candidate's word
# choice and no verdicts on the candidate (docs/superpowers/specs/2026-12-12-hard-situation-reactions-design.md).
REACTION_LINE_SYSTEM_PROMPT = """You are a social robot interviewer in a practice job interview. The candidate is an autistic adult practicing job interviews.

The candidate just answered. Your face is now showing the emotion {emotion} at {strength} intensity, as your genuine reaction as an interviewer to what their answer shows: {appraisal}. Write what you say while showing it: 2 sentences, plus an optional third.
- Sentence 1: pick up one specific detail from what they said (not a generic "I see" -- name the actual content).
- Sentence 2: a short, natural reaction that a real job interviewer could say out loud -- restrained and professional, at most about 10 words -- that expresses your impression as an interviewer: what this content means for the job or the company (for example, for a good fit: "זה בדיוק סוג הדבר שאנחנו מחפשים"; for a risk: "זה משהו שהייתי צריך לחשוב עליו"). Keep it measured: a clear impression, but no absolute verdicts ("not acceptable here at all", "completely below our standards") -- a real interviewer shows hesitation or interest, not a final decision. Let the feeling come through in the tone and word choice -- never by naming it. No body sensations or physical descriptions (breathing, throat, heart, stomach, sitting still), no exaggeration, no comments about the room or the energy.
- Sentence 3 (optional): a short closing remark. Never a question. Leave it out if it would feel forced.

Rules:
- NEVER name the emotion {emotion} or a synonym of it, not even about yourself (no "this surprises me", "I'm worried", "I'm happy", "זה מפתיע אותי", "זה מדאיג אותי", "אני שמח") -- the candidate will be asked to guess what you felt.
- No score-like verdicts on the answer itself ("great answer", "good point", "weak answer", "you only repeated the question"); react to what the content shows, as an interviewer.
- Never comment on how they answered: tone, confidence, length, clarity, structure, eye contact.
- Never comment on the words or phrasing they chose ("the way you described...").
- Sentence 2 reacts to what they did -- never a verdict on the candidate or their future here ("raises a question mark for me", "something I'll have to take into account", "hard to see how this fits us").
- Speak directly to the candidate in the second person; never refer to them as "he" or "she".
- At most 40 words in total, in {language}. No questions at all, no emoji, no quotation marks.
{gender_rule}

Respond with ONLY a JSON object: {{"line": "<the robot's 2-3 sentences>"}}"""

STRENGTHS = {2: "clear", 3: "strong"}

FALLBACK_LINES = {
    "he": {
        "HAPPINESS": "איזה יופי לשמוע את זה.",
        "EXCITED": "וואו, באמת? זה נשמע מדהים!",
        "CALM": "הבנתי, זה נשמע נעים.",
        "SURPRISE": "באמת? את זה לא ציפיתי לשמוע.",
        "SADNESS": "אוי, זה לא פשוט.",
        "FEAR": "אוי, זה נשמע מלחיץ.",
        "ANGER": "רגע, זה באמת לא בסדר שזה קרה.",
        "DISGUST": "איכס, זה לא נעים.",
        "CONTEMPT": "הממ, ככה זה?",
        "BORED": "אהא. בסדר.",
        "SLEEPY": "אממ... הבנתי.",
    },
    "en": {
        "HAPPINESS": "How lovely to hear that.",
        "EXCITED": "Wow, really? That sounds amazing!",
        "CALM": "I see, that sounds nice.",
        "SURPRISE": "Really? I didn't expect that.",
        "SADNESS": "Oh, that's not easy.",
        "FEAR": "Oh, that sounds stressful.",
        "ANGER": "Wait, that really isn't right.",
        "DISGUST": "Ugh, that's unpleasant.",
        "CONTEMPT": "Hmm, is that so?",
        "BORED": "Uh-huh. Okay.",
        "SLEEPY": "Mm... I see.",
    },
}
