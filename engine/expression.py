"""
expression.py -- how the interviewer's state shows in its behavior (spec
section 3), the private think-aloud note (section 5), and the tone check.

Decision C7 (2026-11-19): today's rules win -- the spoken tone of
acknowledgements and reactions stays restrained (2 compliments per interview,
sentence 2 rules, researcher approval). So the layer drives WHAT is asked
(follow-up probes) and what is LOGGED (signaling mode, behaviors); it never
makes the robot announce a feeling.
"""

# Signaling modes [LIT: wilhelmy2016]. Choice rules [DESIGN].
MODES = ("attractiveness", "authenticity", "closeness", "professional_distance", "superiority_distance")

# Words that make a reply sound warm [DESIGN], for the tone check.
WARM_MARKERS = ("איזה יופי", "מעולה", "נהדר", "כיף", "מדהים", "great", "wonderful", "amazing", "love")


def signaling_mode(state: dict, emotions: dict, cfg: dict, score: float) -> str:
    if emotions["skepticism"] > cfg["consistency_skepticism"] or state["trust"] < 0.4:
        return "professional_distance"  # skepticism -> distance, specific follow-ups [LIT: roulin2014, wilhelmy2016]
    if cfg.get("similarity_bias") and emotions["warmth"] > 0.65:
        return "closeness"  # [LIT: wilhelmy2016]
    if score >= cfg["hire_threshold"] and emotions["enthusiasm"] > 0.55:
        return "attractiveness"  # a positive impression -> selling the role [LIT: dougherty1994]
    return "authenticity"  # [DESIGN] the Examiner's default


def behaviors(probe, state: dict, cfg: dict, mode: str) -> list:
    out = [f"probe_{probe}"] if probe else []  # targeted probe [LIT: bangerter2023, brosy2020]
    if state["confidence"] < cfg["decision_confidence"]:
        out.append("gather_evidence")  # low confidence keeps gathering, no decision signal [LIT: frieder2016]
    if mode == "attractiveness":
        out.append("sell_role")  # [LIT: dougherty1994] -- logged; spoken tone stays as decided (C7)
    return out


def consistency_ok(reply: str, emotions: dict, cfg: dict) -> bool:
    """[DESIGN] A warm reply while skepticism is high is a mismatch."""
    if not reply or emotions["skepticism"] <= cfg["consistency_skepticism"]:
        return True
    low = reply.lower()
    return not any(m in low for m in WARM_MARKERS)


_ARROW = {True: "↑", False: "↓"}


def note(turn_label, appraisal: dict, deltas: list, probe, state: dict, cfg: dict) -> str:
    """The interviewer's private think-aloud note [LIT: zhao2023], built only from the logged
    appraisal and deltas, so it can't claim anything the trace doesn't show."""
    sar = appraisal.get("sar") or {}
    form = appraisal.get("response_form") or "—"
    sar_txt = " ".join(f"{k[0].upper()} {'✓' if sar.get(k) else '✗'}" for k in ("situation", "action", "result"))
    fit = [f"{d['var']} {_ARROW[d['change'] > 0]} ({d['trigger']})" for d in deltas
           if d["rule"].startswith("D.") and d["var"] in ("pj_fit", "po_fit")]
    felt = [f"{d['var']} {_ARROW[d['change'] > 0]}{abs(d['change']):.2f} ({d['trigger']})" for d in deltas
            if d["var"] in ("interest", "warmth", "enthusiasm", "skepticism", "confusion", "impatience",
                            "irritation", "disappointment", "disdain", "aversion", "disengagement")]
    moved = sum(abs(d["change"]) for d in deltas)
    lines = [f"[NOTE turn {turn_label}]",
             f"Heard: {appraisal.get('paraphrase') or '—'}",
             f"Response type: {form}" + (f" ({sar_txt})" if form in ("story", "pseudo_story") else ""),
             f"Means for: {'; '.join(fit) or 'fit ~'}",
             f"Felt: {'; '.join(felt) or '~'}",
             f"Changes my impression? {'yes' if moved > 0.3 else 'slightly' if moved > 0.05 else 'no'}",
             f"Next move: {('probe the ' + probe) if probe else 'move on'}"]
    if cfg.get("effective_interviewer"):  # state the criteria explicitly [LIT: graves_karren1992]
        lines.append("Criteria: P-J (capability for the question), P-O (" + ", ".join(cfg["company_values"]) + ")")
    return "\n".join(lines)
