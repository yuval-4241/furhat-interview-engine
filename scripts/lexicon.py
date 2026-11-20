"""
Approve the synonym dictionary (data/emotion_lexicon.json) -- researcher
decision 2026-11-20 (hybrid). For each pending phrase the LLM proposed:
  y = approve, n = reject (the phrase points to no emotion),
  an emotion name (e.g. SURPRISE) = approve with that emotion instead,
  empty = decide later.

    python -m scripts.lexicon
"""

import sys

from engine import reflection_table as rt
from prompts.reflection_words_prompt import EMOTION_HE, WORD_TYPES


def main() -> int:
    lexicon = rt.load_lexicon()
    pending = [p for p, e in lexicon.items() if e["status"] == "pending"]
    if not pending:
        print("No word mappings waiting.")
        return 0
    print(f"{len(pending)} waiting. y / n / an emotion ({', '.join(rt.EMOTIONS)}) / empty = later")
    for phrase in pending:
        e = lexicon[phrase]
        answer = input(f'"{phrase}" ({WORD_TYPES.get(e["type"], "")}) -> {EMOTION_HE.get(e["emotion"], "")} '
                       f'({e["emotion"]})? ').strip()
        if answer.lower() == "y":
            e["status"] = "approved"
        elif answer.lower() == "n":
            e.update(status="rejected", emotion="")
        elif answer.upper() in rt.EMOTIONS:
            e.update(status="approved", emotion=answer.upper())
        rt.save_lexicon(lexicon)
    print(f"Approved: {sum(e['status'] == 'approved' for e in lexicon.values())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
