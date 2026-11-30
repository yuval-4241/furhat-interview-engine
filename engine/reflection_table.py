"""
reflection_table.py -- the researcher's table for each reflection moment
(2026-11-20): what the participant said, its key words and which emotion they
point to, next to what the robot showed (emotion + face features), said and
thought, and what the internal log felt and why.

Bridging synonyms (researcher decision: hybrid): approved phrases in the
dictionary (data/emotion_lexicon.json) are used first; the LLM proposes the
rest, and its new phrases are added as "pending" for the researcher to approve
(python -m scripts.lexicon). Researcher-only, after the session.
"""

import json
import re
from collections import Counter
from pathlib import Path

from connectors import llm_client
from engine import pe_check, perspective
from prompts.reflection_words_prompt import EMOTION_HE, FACE_FEATURES, WORD_TYPES, WORDS_SYSTEM_PROMPT

LEXICON_PATH = Path(__file__).resolve().parent.parent / "data" / "emotion_lexicon.json"
EMOTIONS = tuple(FACE_FEATURES)

# Column key -> the header in the Excel file.
COLUMNS = {
    "turn": "שאלה #", "question": "השאלה", "participant_said": "מה המשתתף/ת אמר/ה",
    "key_words": "מילים מרכזיות (סוג → רגש)", "words_point_to": "המילים מצביעות על",
    "robot_emotion": "הרגש שהרובוט הראה", "robot_face": "מה הפנים עשו", "robot_said": "מה הרובוט אמר",
    "robot_thought": "מה ה-LLM חשב (למה הרגש)", "match_face": "התאמה לרגש שהוצג",
    "internal_emotion": "הרגש הפנימי (לוג)", "internal_thought": "מה המראיין חשב (לוג)",
    "match_internal": "התאמה לרגש הפנימי", "reason_given": "הסיבה שנתן/ה", "reason_result": "התאמת הסיבה",
}


def load_lexicon(path=LEXICON_PATH) -> dict:
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_lexicon(lexicon: dict, path=LEXICON_PATH) -> None:
    Path(path).write_text(json.dumps(lexicon, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")


def llm_words(quote: str) -> list:
    """The LLM's key words for one quote; [] on a failure (the dictionary still applies)."""
    system = WORDS_SYSTEM_PROMPT.format(emotions=", ".join(EMOTIONS),
                                        face_features="\n".join(f"- {e}: {f}" for e, f in FACE_FEATURES.items()))
    try:
        raw = llm_client.call_llm(system=system, user_message=quote, max_tokens=600, temperature=0.2, role="judgment")
        return json.loads(re.sub(r"^```(json)?|```$", "", raw.strip()).strip())["words"]
    except Exception:
        return []


def key_words(quote: str, lexicon: dict, analyze=llm_words) -> list:
    """Approved / rejected dictionary phrases first, then the LLM's words (only phrases that are
    really in the quote, only known types and emotions)."""
    words, seen = [], set()
    for phrase, entry in lexicon.items():
        if entry.get("status") in ("approved", "rejected") and phrase in quote:
            emotion = entry["emotion"] if entry["status"] == "approved" else ""
            words.append({"phrase": phrase, "type": entry.get("type", ""), "emotion": emotion, "source": "dictionary"})
            seen.add(phrase)
    for w in analyze(quote) if quote else []:
        phrase = str(w.get("phrase", "")).strip() if isinstance(w, dict) else ""
        if not phrase or phrase not in quote or phrase in seen:
            continue
        seen.add(phrase)
        words.append({"phrase": phrase, "type": w.get("type") if w.get("type") in WORD_TYPES else "",
                      "emotion": w.get("emotion") if w.get("emotion") in EMOTIONS else "", "source": "llm"})
    return sorted(words, key=lambda w: quote.find(w["phrase"]))


def points_to(words: list) -> str:
    """The emotion most key words point to (reasons don't count); ties -> the first named."""
    named = [w["emotion"] for w in words if w["emotion"] and w["type"] != "reason"]
    if not named:
        return ""
    counts = Counter(named)
    return max(named, key=lambda e: counts[e])  # max keeps the first of equal counts


def add_pending(lexicon: dict, words: list) -> None:
    """New LLM phrases that point to an emotion wait for the researcher's approval."""
    for w in words:
        if w["source"] == "llm" and w["emotion"] and w["phrase"] not in lexicon:
            lexicon[w["phrase"]] = {"emotion": w["emotion"], "type": w["type"], "status": "pending"}


def _show_words(words: list) -> str:
    def one(w):
        parts = [WORD_TYPES.get(w["type"], "")] + ([w["emotion"]] if w["emotion"] else [])
        mark = " ✓מילון" if w["source"] == "dictionary" else ""
        return f"{w['phrase']} ({' → '.join(p for p in parts if p)}{mark})"
    return " · ".join(one(w) for w in words)


def _internal_thought(records: list, order, rose: list) -> str:
    recs = [r for r in records if "state" in r and str(r["turn"]).split(".")[0] == str(order)]
    triggers = [d["trigger"] for r in recs for d in r["deltas"]  # what the content made it think
                if d["rule"][:2] in ("A.", "C.", "D.")]  # content rules only, not bookkeeping
    return "; ".join(dict.fromkeys(triggers))


def _bridged(points: str, emotion: str, graded: str) -> str:
    return "Correct" if points and points == emotion else graded


def build_rows(moments: list, turns: list, records: list, lexicon: dict, analyze=llm_words,
               grade=pe_check.grade_pe_answer) -> list:
    by_order = {t.get("order"): t for t in turns}
    compared = perspective.compare_moments(moments, turns, records, grade=grade)["moments"]
    rows = []
    for m, c in zip(moments, compared):
        turn = by_order.get(m.get("turn_order"), {})
        quote = m.get("quote") or m.get("emotion_named", "")
        words = key_words(quote, lexicon, analyze)
        add_pending(lexicon, words)
        points = points_to(words)
        face = turn.get("target_emotion", "")
        rows.append({
            "turn": m.get("turn_order"), "question": turn.get("question_text", ""), "participant_said": quote,
            "key_words": _show_words(words), "words_point_to": points,
            "robot_emotion": face, "robot_face": FACE_FEATURES.get(face, ""), "robot_said": turn.get("robot_line", ""),
            "robot_thought": turn.get("emotion_trigger", ""), "match_face": _bridged(points, face, c["face_result"]),
            "internal_emotion": c["internal_emotion"],
            "internal_thought": _internal_thought(records, m.get("turn_order"), c["internal_rose"]),
            "match_internal": _bridged(points, c["internal_emotion"], c["internal_result"]),
            "reason_given": m.get("reason_given", ""), "reason_result": m.get("reason_result", ""),
        })
    return rows


def _he(emotion: str) -> str:
    return f"{EMOTION_HE[emotion]} ({emotion})" if emotion in EMOTION_HE else emotion


def display_rows(rows: list) -> list:
    """The rows as the website shows them: emotions as "שמחה (HAPPINESS)", like the Excel file."""
    return [{**row, **{col: _he(row.get(col, "")) for col in ("words_point_to", "robot_emotion", "internal_emotion")}}
            for row in rows]


def write_xlsx(rows: list, path) -> Path:
    """One row per moment, Hebrew headers, emotions shown as "שמחה (HAPPINESS)"."""
    import pandas as pd
    from openpyxl.styles import Alignment
    df = pd.DataFrame(rows, columns=list(COLUMNS))
    for col in ("words_point_to", "robot_emotion", "internal_emotion"):
        df[col] = df[col].map(_he)
    df = df.rename(columns=COLUMNS)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xl:
        df.to_excel(xl, index=False, sheet_name="רפלקציה")
        sheet = xl.sheets["רפלקציה"]
        sheet.sheet_view.rightToLeft = True
        for cells in sheet.columns:
            sheet.column_dimensions[cells[0].column_letter].width = 28
            for cell in cells:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
    return path
