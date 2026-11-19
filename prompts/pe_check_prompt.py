"""
PE judge prompt (spec, "New prompts" 4; integration spec "PE grading of
near-synonyms"). Grades the emotion the participant named, not their
reason and not their wording.

Families follow Shaver, Schwartz, Kirson & O'Connor (1987): HAPPINESS,
EXCITED and CALM share the joy family; ANGER, CONTEMPT and DISGUST share
the anger family. BORED and SLEEPY are not in Shaver; they are treated as
one low-energy family. A word in the target's family that sits closer to
a DIFFERENT emotion the robot can show is Partial.

One exception outside the families: FEAR -> SURPRISE words are Partial
(researcher decision 2026-11-17). The expression validation
(furhat-emotion-study/expression_validation) found that on the Furhat face
fear and surprise are hard to tell apart: AU04 barely rises and AU20 needs
an open jaw, so Fear L2 reads as surprise and Fear L3 only narrowly as fear.
A participant who sees fear and says "surprised" may be reading the face
correctly. One direction only: the robot's Surprise reads clearly as
surprise (0.87-0.94), so "afraid" for a SURPRISE target stays Wrong.

DRAFT word lists -- the researcher must review them before any participant
session (plan decision P11). The lists are examples, not exhaustive.
"""

HEBREW_NAMES = {
    "ANGER": "כעס", "CONTEMPT": "בוז", "DISGUST": "גועל", "FEAR": "פחד",
    "HAPPINESS": "שמחה", "SADNESS": "עצב", "SURPRISE": "הפתעה",
    "EXCITED": "התלהבות", "BORED": "שעמום", "SLEEPY": "עייפות", "CALM": "רוגע",
}

WORD_LISTS = {
    "HAPPINESS": {"correct": ["שמח", "מאושר", "נהנה", "מרוצה", "טוב לך", "חייכת", "גאה"],
                  "partial": {"EXCITED": ["מתלהב", "נלהב", "נרגש"], "CALM": ["רגוע", "שליו", "נינוח"]}},
    "EXCITED": {"correct": ["מתלהב", "נלהב", "נרגש", "להוט", "מלא אנרגיה"],
                "partial": {"HAPPINESS": ["שמח", "מאושר", "מרוצה"]}},
    "CALM": {"correct": ["רגוע", "שליו", "נינוח", "בנחת", "משוחרר"],
             "partial": {"HAPPINESS": ["שמח", "מרוצה"]}},
    "ANGER": {"correct": ["כועס", "עצבני", "מתוסכל", "מרוגז", "זועם", "נרגז"],
              "partial": {"CONTEMPT": ["מזלזל", "בז"], "DISGUST": ["נגעל"]}},
    "CONTEMPT": {"correct": ["בוז", "מזלזל", "זלזול", "מתנשא", "לא העריך", "בז"],
                 "partial": {"ANGER": ["כועס", "עצבני"], "DISGUST": ["נגעל"]}},
    "DISGUST": {"correct": ["נגעל", "גועל", "סלידה", "דחייה", "מגעיל"],
                "partial": {"CONTEMPT": ["מזלזל", "בז"], "ANGER": ["כועס"]}},
    "FEAR": {"correct": ["פוחד", "מפחד", "חושש", "חשש", "דואג", "מדאיג", "דאגה", "לחוץ", "מודאג", "חרד", "נבהל"],
             "partial": {"SURPRISE": ["מופתע", "הופתע", "נדהם", "המום"]}},  # face limitation, see above
    "SADNESS": {"correct": ["עצוב", "מאוכזב", "מצטער", "מדוכדך", "מבואס", "אכזבה"],
                "partial": {}},
    "SURPRISE": {"correct": ["מופתע", "הופתע", "מפתיע", "נדהם", "המום", "לא ציפה"],
                 "partial": {}},
    "BORED": {"correct": ["משועמם", "שעמום", "לא מעניין", "אדיש", "חוסר עניין"],
              "partial": {"SLEEPY": ["עייף", "ישנוני"]}},
    "SLEEPY": {"correct": ["עייף", "ישנוני", "מנומנם", "רדום", "מותש"],
               "partial": {"BORED": ["משועמם", "אדיש"]}},
}


def _word_list_text() -> str:
    lines = []
    for target, lists in WORD_LISTS.items():
        line = f"- {target} ({HEBREW_NAMES[target]}): Correct: {', '.join(lists['correct'])}"
        if lists["partial"]:
            closer = "; ".join(f"{', '.join(words)} (closer to {other})"
                               for other, words in lists["partial"].items())
            line += f" | Partial: {closer}"
        lines.append(line)
    return "\n".join(lines)


PE_CHECK_SYSTEM_PROMPT = (
    "You grade a perspective-taking exercise. A social robot interviewer showed an emotion "
    "on its face. The participant was asked \"What do you think I felt, and why?\" and "
    "answered freely, usually in Hebrew.\n\n"
    "Grade ONLY the emotion the participant named or described, against the TARGET emotion:\n"
    "- \"Correct\": the core word for the target, a clear synonym, or a description of the "
    "target emotion through what happened (for example \"you smiled because I said I "
    "succeeded\" for HAPPINESS).\n"
    "- \"Partial\": a word in the target's family that is closer to a DIFFERENT emotion this "
    "robot can show (see the lists below). Also Partial: a SURPRISE word when the target is "
    "FEAR — on this robot's face the two look alike (not the other way round).\n"
    "- \"Wrong\": a different emotion family, or no emotion named.\n"
    "Both grammatical genders count the same (כועס = כועסת). Informal phrasing counts.\n"
    "The participant's reason (\"why\") does NOT change this emotion grade: comment on it in the "
    "explanation; it gets its own REASON GRADE below. Never judge wording, spelling, length or how the answer was "
    "expressed.\n\n"
    "The robot can show: ANGER, CONTEMPT, DISGUST, FEAR, HAPPINESS, SADNESS, SURPRISE, "
    "EXCITED, BORED, SLEEPY, CALM.\n\n"
    "Hebrew word lists (examples, not exhaustive):\n"
    + _word_list_text()
    + "\n\nREASON GRADE (only when the message gives a \"Recorded cause of the reaction\"): "
    "compare the participant's reason (\"why\") with that recorded cause, by content:\n"
    "- \"Matches\": the reason points to the same thing in what they said.\n"
    "- \"Partly\": related, but vaguer or only part of it.\n"
    "- \"No\": a different cause.\n"
    "- \"Missing\": no reason given.\n"
    "The reason grade never changes the emotion grade. Never judge the reason's wording, "
    "length, grammar or how it was said.\n\n"
    "Respond with ONLY a JSON object of the exact shape: "
    "{\"result\": \"Correct\" | \"Partial\" | \"Wrong\", \"explanation\": \"<one or two "
    "sentences, in the same language as the participant's answer: why this grade, and a "
    "short comment on their reason>\", \"reason_result\": \"Matches\" | \"Partly\" | \"No\" | "
    "\"Missing\" | \"\" (empty when no recorded cause is given), \"reason_explanation\": "
    "\"<one sentence, same language, or empty>\"}"
)
