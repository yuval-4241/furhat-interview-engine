"""
The Perspective Conversation (researcher-only, decision C5): talk with the
interviewer about how it saw a finished session.

    set -a; source .env; set +a
    python -m scripts.perspective <session_id>          # writes logs/<id>/debrief.json, then a chat
    python -m scripts.perspective <session_id> --summary  # one full account (the 8 topics), no chat

The interviewer answers only from its logged trace (logs/<id>/emotion_trace.jsonl).
"""

import json
import sys

from engine import perspective

SUMMARY_QUESTION = ("Walk me through your perspective on this interview: (1) how your feelings developed and the "
                    "turning points, (2) your first impression and how much it still mattered at the end, (3) which "
                    "stories convinced you and which felt incomplete, (4) where you believed the candidate and where "
                    "you doubted, (5) job fit and values fit separately, (6) when you decided and how sure you are, "
                    "(7) which biases may have influenced you, (8) what would have changed your mind.")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    debrief = perspective.export(argv[1])
    if not debrief.get("turns"):
        print(f"No trace for session {argv[1]} (logs/{argv[1]}/emotion_trace.jsonl).")
        return 1
    print(f"debrief.json written: {debrief['turns']} answers, decision {json.dumps(debrief['decision'])}")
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
