"""
perspective.py -- the Perspective Conversation (decision C5): a researcher-only
tool, run after the session; the participant's session is unchanged.

build_debrief() is deterministic: it reads ONLY the logged trace, so every
claim it makes (a turning point, a doubt) carries the turn and
the rule it comes from. ask() lets the interviewer answer the researcher in
words, from that debrief only (prompts/appraisal_prompt.py PERSPECTIVE_SYSTEM_PROMPT).
"""

import json

from connectors import llm_client
from engine import interviewer, pe_check
from engine import interviewer_state as ist
from prompts.appraisal_prompt import PERSPECTIVE_SYSTEM_PROMPT


def _claim(rec: dict, d: dict) -> dict:
    return {"turn": rec["turn"], "var": d["var"], "change": d["change"], "trigger": d["trigger"],
            "rule": d["rule"], "lit": d["lit"]}


def build_debrief(records: list, cfg: dict = None) -> dict:
    """The interviewer's perspective from its trace records (interviewer.read_trace), in 6 sections."""
    cfg = cfg or ist.load_config()
    if not records:
        return {"turns": 0}
    last = records[-1]
    felt = cfg["face_mapping"]  # the values with a face: the emotions, trust, values fit

    # 1. Emotional arc + 2-4 turning points: the answers that moved the felt values most
    arc = [{"turn": r["turn"], "emotions": r["emotions"]} for r in records]
    moved = sorted(records, key=lambda r: -sum(abs(d["change"]) for d in r["deltas"] if d["var"] in felt))
    turning = [{"turn": r["turn"], "said": r.get("appraisal", {}).get("paraphrase") or r.get("answer", ""),
                "changes": [_claim(r, d) for d in r["deltas"] if d["var"] in felt]}
               for r in moved[:4] if any(d["var"] in felt for d in r["deltas"])]

    # 2. First impression [LIT: swider2016]
    early = records[:cfg["initial_turns"]]
    first_impression = {"value": early[-1]["state"]["initial_impression"], "formed_by_turn": early[-1]["turn"]}

    # 3. Stories [LIT: bangerter2014]
    stories = []
    for r in records:
        if r.get("response_type") in ("story", "pseudo_story"):
            missing = [k for k in ("action", "result") if not (r.get("sar") or {}).get(k)]
            stories.append({"turn": r["turn"], "said": r.get("appraisal", {}).get("paraphrase", ""),
                            "convincing": not missing, "missing": missing})

    def claims(rules):
        return [_claim(r, d) for r in records for d in r["deltas"] if d["rule"] in rules]

    # 4. Trust [LIT: roulin2014]; 5. Values fit [LIT: cable_judge1997]
    trust = claims(ist.TRUST_RULES)
    fit = {"po_fit": last["state"]["po_fit"], "po_evidence": claims(ist.VALUES_RULES)}

    # 6. Counterfactual: the negative evidence that weighed most [DESIGN]
    negatives = sorted((_claim(r, d) for r in records for d in r["deltas"]
                        if d["change"] < 0 and d["rule"] in ist.CONTENT_RULES), key=lambda c: c["change"])
    counterfactual = [{"turn": c["turn"], "would_change_my_mind": f"if not: {c['trigger']}", "rule": c["rule"]}
                      for c in negatives[:3]]

    return {"turns": len(records), "emotional_arc": arc, "turning_points": turning,
            "first_impression": first_impression, "stories": stories, "trust": trust, "fit": fit,
            "counterfactual": counterfactual,
            "notes": [r["note"] for r in records]}


def internal_at(records: list, order, cfg: dict = None) -> dict:
    """[DESIGN] What the interviewer felt over one Main question (its first answer and every
    probe): the felt values that rose from before the question to its last answer, most first, and
    the face emotion the C2 mapping gives for that change. {} when the trace has no such turn."""
    cfg = cfg or ist.load_config()
    idx = [i for i, r in enumerate(records) if str(r["turn"]).split(".")[0] == str(order)]
    if not idx:
        return {}
    prev = interviewer.state_from(records[:idx[0]], cfg)
    now = interviewer.state_from(records[:idx[-1] + 1], cfg)
    rises = ist.rises(prev, now, cfg)
    return {"emotion": ist.face_emotion(prev, now, cfg),
            "rose": [k for k in sorted(rises, key=lambda k: -rises[k]) if rises[k] > 1e-6]}


def compare_moments(moments: list, turns: list, records: list, cfg: dict = None,
                    grade=pe_check.grade_pe_answer) -> dict:
    """EMAD 6 (2026-11-20): each moment the participant described in the reflection, graded
    against the face emotion (already in the moment) AND against the internal log's emotion for
    that question. Researcher-only, after the session. A second LLM grading only when the two
    emotions differ."""
    target = {t.get("order"): t.get("target_emotion", "") for t in turns}
    out = []
    for m in moments:
        order = m.get("turn_order")
        internal = internal_at(records, order, cfg) if order is not None else {}
        face, named = target.get(order, ""), m.get("emotion_named", "")
        row = {"turn_order": order, "emotion_named": named, "face_emotion": face,
               "face_result": m.get("emotion_result", ""), "internal_emotion": internal.get("emotion", ""),
               "internal_rose": internal.get("rose", []), "internal_result": "",
               "agree": bool(internal) and internal["emotion"] == face}
        if internal and named:
            row["internal_result"] = row["face_result"] if row["agree"] else grade(internal["emotion"], named)["result"]
        out.append(row)
    summary = {"moments": len(out),
               "correct_vs_face": sum(r["face_result"] == "Correct" for r in out),
               "correct_vs_internal": sum(r["internal_result"] == "Correct" for r in out),
               "face_and_internal_agree": sum(r["agree"] for r in out)}
    return {"moments": out, "summary": summary}


def export(session_id: str, moments: list = None, turns: list = None) -> dict:
    """Writes logs/<session_id>/debrief.json and returns it. With the reflection's moments (and
    the session's turns), it also holds pe_vs_internal (EMAD 6)."""
    records = interviewer.read_trace(session_id)
    debrief = build_debrief(records)
    if moments and debrief.get("turns"):
        debrief["pe_vs_internal"] = compare_moments(moments, turns or [], records)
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
    found += debrief.get("trust", []) + debrief.get("fit", {}).get("po_evidence", [])
    ok = all((c["turn"], c["rule"], c["trigger"]) in logged for c in found)
    ok = ok and all((c["turn"], c["rule"]) in {(t, r) for t, r, _ in logged} for c in debrief.get("counterfactual", []))
    return ok
