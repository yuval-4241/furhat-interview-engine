"""
expression.py -- the interviewer's private think-aloud note. Logged only: it never
changes what the robot says (decision C7).
"""

from engine import interviewer_state as ist

_ARROW = {True: "↑", False: "↓"}


def note(turn_label, appraisal: dict, deltas: list, probe) -> str:
    """The interviewer's private think-aloud note [LIT: zhao2023], built only from the logged
    appraisal and deltas, so it can't claim anything the trace doesn't show."""
    sar = appraisal.get("sar") or {}
    form = appraisal.get("response_form") or "—"
    sar_txt = " ".join(f"{k[0].upper()} {'✓' if sar.get(k) else '✗'}" for k in ("situation", "action", "result"))
    fit = [f"{d['var']} {_ARROW[d['change'] > 0]} ({d['trigger']})" for d in deltas if d["var"] == "po_fit"]
    felt = [f"{d['var']} {_ARROW[d['change'] > 0]}{abs(d['change']):.2f} ({d['trigger']})" for d in deltas
            if d["var"] in ist.EMOTIONS]
    moved = sum(abs(d["change"]) for d in deltas)
    lines = [f"[NOTE turn {turn_label}]",
             f"Heard: {appraisal.get('paraphrase') or '—'}",
             f"Response type: {form}" + (f" ({sar_txt})" if form in ("story", "pseudo_story") else ""),
             f"Means for: {'; '.join(fit) or 'fit ~'}",
             f"Felt: {'; '.join(felt) or '~'}",
             f"Changes my impression? {'yes' if moved > 0.3 else 'slightly' if moved > 0.05 else 'no'}",
             f"Next move: {('probe the ' + probe) if probe else 'move on'}"]
    return "\n".join(lines)
