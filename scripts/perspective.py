"""
The Perspective Conversation (researcher-only, decision C5): talk with the
interviewer about how it saw a finished session.

    set -a; source .env; set +a
    python -m scripts.perspective <session_id>          # writes logs/<id>/debrief.json, then a chat
    python -m scripts.perspective <session_id> --summary  # one full account (the 8 topics), no chat

The interviewer answers only from its logged trace (logs/<id>/emotion_trace.jsonl).
It also compares what the participant said in the reflection to that trace (EMAD 6):
each moment graded against the face emotion and against the internal emotion,
and the full table in logs/<id>/reflection_table.xlsx (what was said, key words,
what the robot showed / said / thought). New word mappings wait for approval:
python -m scripts.lexicon
"""

import json
import sys

from connectors import supabase_client
from engine import perspective, reflection_table

SUMMARY_QUESTION = ("Walk me through your perspective on this interview: (1) how your feelings developed and the "
                    "turning points, (2) your first impression and how much it still mattered at the end, (3) which "
                    "stories convinced you and which felt incomplete, (4) where you believed the candidate and where "
                    "you doubted, (5) job fit and values fit separately, (6) when you decided and how sure you are, "
                    "(7) which biases may have influenced you, (8) what would have changed your mind.")


def _reflection(session_id: str):
    """The reflection's graded moments and the session's turns, from the website. ([], []) if
    the website can't be reached or there was no reflection."""
    try:
        turns = supabase_client.list_records("Turn", {"session": session_id}, limit=200)
    except Exception as e:
        print(f"(website not reachable, no reflection comparison: {type(e).__name__})")
        return [], []
    moments = [m for t in turns if t.get("phase") == "Debrief" for m in t.get("debrief_moments") or []]
    return moments, turns


def _print_comparison(comparison):
    if not comparison:
        print("No reflection moments to compare.")
        return
    print("\nReflection vs the interviewer (turn | said | face -> grade | internal -> grade | internal rose):")
    for r in comparison["moments"]:
        print(f"  {r['turn_order']} | {r['emotion_named'] or '-'} | {r['face_emotion'] or '-'} -> {r['face_result'] or '-'}"
              f" | {r['internal_emotion'] or '-'} -> {r['internal_result'] or '-'} | {', '.join(r['internal_rose'][:3]) or '-'}")
    print(f"  {json.dumps(comparison['summary'])}\n")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    moments, turns = _reflection(argv[1])
    debrief = perspective.export(argv[1], moments, turns)
    if not debrief.get("turns"):
        print(f"No trace for session {argv[1]} (logs/{argv[1]}/emotion_trace.jsonl).")
        return 1
    print(f"debrief.json written: {debrief['turns']} answers, decision {json.dumps(debrief['decision'])}")
    _print_comparison(debrief.get("pe_vs_internal"))
    if moments:
        lexicon = reflection_table.load_lexicon()
        rows = reflection_table.build_rows(moments, turns, perspective.interviewer.read_trace(argv[1]), lexicon)
        reflection_table.save_lexicon(lexicon)
        path = reflection_table.write_xlsx(rows, perspective.interviewer.trace_path(argv[1]).parent / "reflection_table.xlsx")
        pending = sum(e["status"] == "pending" for e in lexicon.values())
        print(f"Reflection table: {path}  ({pending} word mappings waiting: python -m scripts.lexicon)")
    if "--summary" in argv:
        print(perspective.ask(debrief, SUMMARY_QUESTION))
        return 0
    print("Ask the interviewer (empty line to stop).")
    while True:
        q = input("> ").strip()
        if not q:
            return 0
        print(perspective.ask(debrief, q))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
