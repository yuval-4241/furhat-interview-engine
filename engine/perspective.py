"""
perspective.py -- the Perspective Conversation (spec section 7). Decision C5
(2026-11-19): a researcher-only tool, run after the session; the participant's
session is unchanged.

build_debrief() is deterministic: it reads ONLY the logged trace, so every
claim it makes (a turning point, a doubt, the decision) carries the turn and
the rule it comes from. ask() lets the interviewer answer the researcher in
words, from that debrief only (prompts/appraisal_prompt.py PERSPECTIVE_SYSTEM_PROMPT).
"""

import json

from connectors import llm_client
from engine import interviewer
from engine import interviewer_state as ist
from prompts.appraisal_prompt import PERSPECTIVE_SYSTEM_PROMPT

EMOTION_VARS = set(ist.EMOTIONS)


def _claim(rec: dict, d: dict) -> dict:
    return {"turn": rec["turn"], "var": d["var"], "change": d["change"], "trigger": d["trigger"],
            "rule": d["rule"], "lit": d["lit"]}


def build_debrief(records: list, cfg: dict = None) -> dict:
    """The interviewer's perspective from its trace. Sections follow spec section 7."""
    cfg = cfg or ist.load_config()
    records = [r for r in records if "state" in r]
    if not records:
        return {"turns": 0}
    first, last = records[0], records[-1]

    # 1. Emotional arc + 2-4 turning points: the answers that moved the felt emotions most
    arc = [{"turn": r["turn"], "emotions": r["emotions"]} for r in records]
    moved = sorted(records, key=lambda r: -sum(abs(d["change"]) for d in r["deltas"] if d["var"] in EMOTION_VARS))
    turning = [{"turn": r["turn"], "said": r.get("appraisal", {}).get("paraphrase") or r.get("answer", ""),
                "changes": [_claim(r, d) for d in r["deltas"] if d["var"] in EMOTION_VARS]}
               for r in moved[:4] if any(d["var"] in EMOTION_VARS for d in r["deltas"])]

    # 2. First impression and its weight at the end [LIT: swider2016]
    early = records[:cfg["initial_turns"]]
    first_impression = {"value": early[-1]["state"]["initial_impression"],
                        "formed_by_turn": early[-1]["turn"],
                        "weight_at_end": last["state"]["initial_weight"]}

    # 3. Stories [LIT: bangerter2014, bangerter2023]
    stories = []
    for r in records:
        if r.get("response_type") in ("story", "pseudo_story"):
            missing = [k for k in ("action", "result") if not (r.get("sar") or {}).get(k)]
            stories.append({"turn": r["turn"], "said": r.get("appraisal", {}).get("paraphrase", ""),
                            "convincing": not missing, "missing": missing})

    def claims(prefixes):
        return [_claim(r, d) for r in records for d in r["deltas"] if d["rule"].startswith(prefixes)]

    # 4. Trust [LIT: roulin2014]; 5. Fit P-J vs P-O [LIT: kristof_brown2000]
    trust = claims(("C.",))
    fit = {"pj_fit": last["state"]["pj_fit"], "po_fit": last["state"]["po_fit"],
           "pj_evidence": claims(("D.capability",)), "po_evidence": claims(("D.value", "D.interest"))}
    if cfg.get("similarity_bias"):  # [LIT: rivera2012]
        fit["airport_test"] = "yes" if last["state"]["pp_spark"] > 0.6 and last["state"]["liking"] > 0.6 else "no"

    # 6. Decision timing [LIT: frieder2016]
    decided = next((r for r in records if r.get("decided_at") is not None), None)
    decision = {"decided_at_turn": decided["decided_at"] if decided else None,
                "decision": last.get("decision") or ist.decide(_state(last), cfg, last["persona"]),
                "confidence_at_end": last["state"]["confidence"], "score": last.get("score")}

    # 7. Possible biases, from the trace [DESIGN rules; LIT: graves_karren1992, dougherty1994]
    biases = []
    if decided and records.index(decided) < len(records) / 2:
        biases.append({"bias": "early decision / confirmation", "evidence": f"decided at turn {decided['decided_at']}"})
    if first_impression["weight_at_end"] > 0.3:
        biases.append({"bias": "first impression", "evidence": f"its weight was still {first_impression['weight_at_end']}"})
    if cfg.get("similarity_bias") and claims(("D.shared_interest",)):
        biases.append({"bias": "similarity", "evidence": "shared interests raised warmth"})

    # 8. Counterfactual: the negative evidence that weighed most [DESIGN]
    negatives = sorted((c for r in records for c in [_claim(r, d) for d in r["deltas"]]
                        if c["change"] < 0 and c["rule"][0] in "ACD"), key=lambda c: c["change"])
    counterfactual = [{"turn": c["turn"], "would_change_my_mind": f"if not: {c['trigger']}", "rule": c["rule"]}
                      for c in negatives[:3]]

    return {"turns": len(records), "persona": last["persona"], "emotional_arc": arc, "turning_points": turning,
            "first_impression": first_impression, "stories": stories, "trust": trust, "fit": fit,
            "decision": decision, "possible_biases": biases, "counterfactual": counterfactual,
            "notes": [r["note"] for r in records]}


def _state(rec: dict) -> ist.InterviewerState:
    return ist.InterviewerState(state=dict(rec["state"]), emotions=dict(rec["emotions"]))


def export(session_id: str) -> dict:
    """Writes logs/<session_id>/debrief.json and returns it."""
    debrief = build_debrief(interviewer.read_trace(session_id))
    path = interviewer.trace_path(session_id).parent / "debrief.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(debrief, ensure_ascii=False, indent=2), encoding="utf-8")
    return debrief


def ask(debrief: dict, question: str, language: str = "Hebrew") -> str:
    """The interviewer answers the researcher, from its debrief only."""
    system = PERSPECTIVE_SYSTEM_PROMPT.format(language=language, debrief=json.dumps(debrief, ensure_ascii=False))
    return llm_client.call_llm(system=system, user_message=question, max_tokens=900, temperature=0.3, role="judgment")


def claims_are_traceable(debrief: dict, records: list) -> bool:
    """Every turning-point / trust / fit / counterfactual claim matches a logged delta."""
    logged = {(r["turn"], d["rule"], d["trigger"]) for r in records if "deltas" in r for d in r["deltas"]}
    found = [c for tp in debrief.get("turning_points", []) for c in tp["changes"]]
    found += debrief.get("trust", []) + debrief.get("fit", {}).get("pj_evidence", []) + \
        debrief.get("fit", {}).get("po_evidence", [])
    ok = all((c["turn"], c["rule"], c["trigger"]) in logged for c in found)
    ok = ok and all((c["turn"], c["rule"]) in {(t, r) for t, r, _ in logged} for c in debrief.get("counterfactual", []))
    return ok
