"""
The interviewer's appraisal behind each emotion (researcher decision
2026-11-19): every emotion the robot shows is a real interviewer's reaction to
the CONTENT of the answer -- fit to the job, fit to the organization's values,
value or risk to the company. Grounded in docs/literature/interviewer_judgment.md
(P-J / P-O fit, constructs interviewers assess). A deliberate change to the
2026-11-18 rule that the reaction never judges the answer.

No-Masking still applies: never from delivery (length, fluency, confidence,
tone, structure, eye contact). BORED / SLEEPY are about missing or off-topic
content only.

One table, used by both the classifier (which emotion) and the reaction line
(how its second sentence expresses the appraisal), so they can't drift apart.
Researcher review: these exact rows. FEAR and CONTEMPT edited 2026-12-12 (researcher decision,
docs/superpowers/specs/2026-12-12-hard-situation-reactions-design.md): a mistake or someone else's bad
behaviour is the topic of a hard-situation question, not a reason for these faces by itself.
"""

APPRAISALS = {
    "HAPPINESS": "a good fit: relevant skills or experience for the job, or values that match the "
                 "organization -- a positive impression of the candidate",
    "EXCITED": "value beyond expectations: an extraordinary achievement, a special and unusual story, "
               "initiative or impact that would clearly benefit the company",
    "SURPRISE": "something that contradicts the interviewer's expectations (an unexpected background, "
                "choice or achievement)",
    "FEAR": "a risk to the organization: a concern the candidate won't fit the company, won't get along "
            "with people (for example, preferring to work alone or avoiding teamwork) or won't manage the "
            "task; ignoring safety or procedures, hiding a mistake or doing nothing about it, reliability "
            "concerns",
    "SADNESS": "loss, hardship, failure or a missed opportunity the interviewer empathises with",
    "ANGER": "a complete mismatch with the company's values, or personal views that clash with them; "
             "unfair or harmful behavior toward others or the work (blaming others, breaking commitments)",
    "CONTEMPT": "belittling or dismissing other people (looking down on colleagues, customers or others' "
                "work) -- not merely preferring to work alone, which is FEAR; not describing someone else's "
                "bad behaviour, and not setting a firm boundary with someone who behaved abusively",
    "DISGUST": "an ethical violation (dishonesty, cheating, mistreating people)",
    "BORED": "generic content with no concrete example -- nothing to assess",
    "SLEEPY": "content unrelated to the question or the job",
}


def appraisal_table(emotions) -> str:
    """The rows for these emotions, one per line, for a prompt."""
    return "\n".join(f"- {e}: {APPRAISALS[e]}" for e in emotions if e in APPRAISALS)
