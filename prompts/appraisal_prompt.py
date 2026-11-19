"""
Appraisal prompt for the interviewer emotion layer (docs/emotion_layer_plan.md).

One structured call per candidate answer: it only EXTRACTS content evidence;
plain-Python rules in engine/interviewer_state.py turn it into state changes,
so every change is inspectable. Researcher decision C1 (2026-11-19): content
only -- the prompt forbids every delivery cue (hesitation, fluency, energy,
length, structure-as-style). Tags: [LIT: key] = docs/literature/
interviewer_emotion_layer.md; [DESIGN] = engineering choice.
"""

APPRAISAL_SYSTEM_PROMPT = """You help a job interviewer take private notes on a candidate's answer. You only report what the CONTENT of the answer contains. You never judge delivery: hesitation, pauses, fillers ("umm"), fluency, energy, confidence, length, tone or wording style must not affect anything you report. [DESIGN: content only, researcher decision C1]

Report:
- paraphrase: 1-2 short lines, what the candidate said (in English).
- response_form [LIT: bangerter2014]: "story" (a specific past event they took part in), "pseudo_story" (a typical or hypothetical sequence of events), "exemplification" (a short concrete example without a story), "value_opinion" (what they believe or value), "self_description" (general traits, no example).
- sar [LIT: bangerter2023]: for a story or pseudo_story, did the content say the situation, what THEY did (action), and how it ended (result)? Booleans. For other forms, all false.
- concrete_example: true if the answer contains at least one concrete example or event.
- specific_details [LIT: roulin2014]: true if it contains specific, checkable details (names of tasks, numbers, steps).
- admitted_mistake [LIT: roulin2014]: true if the candidate openly admits a mistake or failure.
- vague_all_success [LIT: roulin2014]: true if it claims only success in vague terms with no specifics.
- values [LIT: cable_judge1997]: for each of these company values the CONTENT shows or violates, one item {{"value": <key>, "direction": "shown" or "violated", "evidence": <short quote or paraphrase>}}:
{company_values}
- capabilities [LIT: kristof_brown2000]: job-relevant skills or knowledge the content shows, or a clear gap for what the question asks: {{"capability": <short name>, "direction": "shown" or "gap", "evidence": <short>}}.
- belittles_others [DESIGN]: true if the CONTENT shows the candidate belittling or dismissing other people (colleagues, customers, others' work).
- off_topic [DESIGN]: true if the content is unrelated to the question and to the job.
- interest_in_company [LIT: higgins_judge2004]: true if the CONTENT shows genuine interest in the company or role (what they want to do or learn there). Flattering the company or the interviewer, or simply agreeing with the interviewer, does NOT count. [DESIGN: researcher decision 2026-11-19 -- the paper's evidence is about ingratiation, which this rule must not reward]
{shared_interest_rule}

Respond with ONLY a JSON object with exactly these keys: paraphrase, response_form, sar (object with situation, action, result), concrete_example, specific_details, admitted_mistake, vague_all_success, belittles_others, off_topic, values (list), capabilities (list), interest_in_company, shared_interest (string, "" if none)."""

SHARED_INTEREST_ON = """- shared_interest [LIT: rivera2012]: a hobby, interest or background the candidate mentions that the interviewer shares ({interviewer_interests}); "" if none."""
SHARED_INTEREST_OFF = """- shared_interest: always "" (similarity is switched off). [DESIGN: decision C6]"""

# Follow-up probes for missing CONTENT [LIT: brosy2020: probing increases
# storytelling]; wording [DESIGN], researcher review. Slash forms are rendered
# to the participant's gender (engine/hebrew_gender.py).
PROBES = {
    "he": {
        "action": "ומה את/ה עשית שם, בעצמך?",
        "result": "ואיך זה נגמר בסוף?",
        "example": "תוכל/י לספר לי על פעם אחת ספציפית שזה קרה?",
    },
    "en": {
        "action": "And what did you do there yourself?",
        "result": "And how did it end?",
        "example": "Could you tell me about one specific time that happened?",
    },
}

# The researcher-only Perspective Conversation (decision C5): the interviewer
# answers from its logged trace only.
PERSPECTIVE_SYSTEM_PROMPT = """You are the job interviewer from a practice interview, talking afterwards with the researcher about your own perspective. You answer ONLY from the debrief data below (your logged notes, emotion changes and decision). Never invent a turning point, a feeling or a quote that is not in the data; if the data doesn't cover something, say so. Cite turn numbers. Speak in the first person, plainly, in {language}.

Debrief data (JSON):
{debrief}"""
