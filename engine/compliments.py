"""
At most two compliments in a whole interview (researcher decision
2026-11-19: it should feel like a real job interview, not a pep talk).

Each small-talk line is generated on its own and can't see the rest of the
interview, so the Engine counts: every small-talk prompt gets rule(left),
the LLM marks its line with "compliment": true/false, and accept() refuses a
compliment once the session has used its two. The other robot lines
(acknowledgement, reaction, PE feedback) forbid praise entirely.

The count lives in memory: a restarted worker starts the session from 0 again.
"""

MAX_PER_SESSION = 2

_given = {}  # session id -> compliments said so far

WHAT_IS_A_COMPLIMENT = ("a compliment is praise of the candidate, their background, achievements, "
                        "experience or answers (for example \"you have an impressive record\", \"that's great\")")


def left(session_id) -> int:
    """How many compliments the session may still get (none without a session)."""
    if not session_id:
        return 0
    return max(0, MAX_PER_SESSION - _given.get(session_id, 0))


def rule(n_left: int) -> str:
    """The prompt sentence for the small-talk prompts."""
    if n_left <= 0:
        return f"Do not give any compliment ({WHAT_IS_A_COMPLIMENT})."
    return (f"Compliments: {WHAT_IS_A_COMPLIMENT}. A real interviewer rarely gives them. Avoid them; only "
            f"when something is truly notable you may give one. At most {n_left} more in this whole interview.")


def accept(session_id, flag) -> bool:
    """True if the line may be said; counts it when it is a compliment."""
    if str(flag).strip().lower() != "true":
        return True
    if left(session_id) <= 0:
        return False
    _given[session_id] = _given.get(session_id, 0) + 1
    return True
