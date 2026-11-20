"""
Prompt + reference tables for the reflection table (engine/reflection_table.py,
researcher decision 2026-11-20: hybrid -- the LLM proposes which emotion the
participant's words point to, the researcher approves, approved phrases build
a synonym dictionary used first next time).

FACE_FEATURES [DESIGN]: what the robot's face actually does for each emotion,
in plain Hebrew, read from the Action Units in the face library
(furhat-emotion-study, emotion-library/.../gestures/EmotionsLibrary.kt). If a
face changes there, update it here.
"""

FACE_FEATURES = {
    "HAPPINESS": "חיוך, לחיים מורמות, עיניים מצומצמות, גומות, פה פתוח מעט",
    "EXCITED": "חיוך רחב, גבות מורמות, עיניים פקוחות לרווחה, פה פתוח",
    "SURPRISE": "גבות מורמות, עיניים פקוחות לרווחה, פה פתוח (לסת שמוטה)",
    "FEAR": "גבות מורמות ומכווצות יחד, עיניים פקוחות לרווחה, שפתיים מתוחות לצדדים, פה פתוח מעט",
    "SADNESS": "הקצוות הפנימיים של הגבות מורמים, זוויות הפה למטה, שפתיים לחוצות, עיניים מצומצמות מעט",
    "ANGER": "גבות מכווצות כלפי מטה, מבט נוקב, שפתיים לחוצות, אף מעוקם",
    "DISGUST": "גבות מעט למטה, אף מעוקם, שפה עליונה מורמת, זוויות הפה למטה, סנטר מורם",
    "CONTEMPT": "חיוך חד-צדדי (צד אחד של הפה עולה), שפה עליונה מורמת בצד אחד",
    "BORED": "עפעפיים כבדים, מצמוצים, שפתיים לחוצות, פה רפוי",
    "SLEEPY": "עיניים נעצמות, עפעפיים כבדים",
}

EMOTION_HE = {
    "HAPPINESS": "שמחה", "EXCITED": "התלהבות", "SURPRISE": "הפתעה", "FEAR": "פחד / חשש",
    "SADNESS": "עצב / אכזבה", "ANGER": "כעס", "DISGUST": "גועל", "CONTEMPT": "בוז",
    "BORED": "שעמום", "SLEEPY": "ישנוניות",
}

WORD_TYPES = {"emotion_word": "מילת רגש", "face": "פנים", "behavior": "התנהגות", "reason": "סיבה"}

WORDS_SYSTEM_PROMPT = """A participant in a practice job interview with a robot interviewer is describing, in their own words, how the interviewer reacted at one moment. Find the KEY WORDS in their description that say what the interviewer felt or showed.

For each key word or short phrase (copy it EXACTLY as it appears in the text, 1-4 words):
- type: "emotion_word" (names a feeling: "שמח", "כעס", "הופתע"), "face" (a facial feature: "חיוך רחב", "גבות למעלה", "עיניים גדולות"), "behavior" (something the interviewer did: "הנהן", "הסתכל הצידה", "נשען אחורה"), "reason" (why the participant thinks so: "כי סיפרתי ש...").
- emotion: which ONE of these emotions the word points to, or "" if it doesn't point to one (always "" for a reason): {emotions}

What the robot's face does for each emotion (use it to read face words):
{face_features}

Synonyms and everyday wording count: "קרן", "חייך מאוזן לאוזן" -> HAPPINESS; "התעצבן" -> ANGER. Judge only what the words describe about the interviewer, never how the participant phrased it.

Respond with ONLY a JSON object: {{"words": [{{"phrase": "...", "type": "...", "emotion": "..."}}]}}"""
