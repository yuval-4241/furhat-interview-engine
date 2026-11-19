"""
interviewer.py -- the interviewer emotion layer for one candidate answer
(docs/emotion_layer_plan.md): appraisal -> rules -> expression -> note -> one
JSON record in logs/<session_id>/emotion_trace.jsonl (spec section 6).

The state is rebuilt from the trace file, so a restarted worker continues
where it was; a record is keyed by (turn id, answer index), so a Retry never
writes the same answer twice.
"""

import json
from pathlib import Path

from engine import appraisal as appraisal_mod
from engine import expression
from engine import hebrew_gender
from engine import interviewer_state as ist
from prompts.appraisal_prompt import PROBES

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"


def trace_path(session_id: str) -> Path:
    return LOG_DIR / str(session_id) / "emotion_trace.jsonl"


def read_trace(session_id: str) -> list:
    path = trace_path(session_id)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _state_from(records: list, cfg: dict, persona: str) -> ist.InterviewerState:
    if not records:
        return ist.InterviewerState.initial(cfg, persona)
    last = records[-1]
    return ist.InterviewerState(state=dict(last["state"]), emotions=dict(last["emotions"]),
                                answers_seen=last.get("answers_seen", len(records)),
                                decided_at=last.get("decided_at"), decision=last.get("decision", ""))


def probe_line(kind: str, session: dict) -> str:
    lang = session.get("language") if session.get("language") in PROBES else "he"
    text = PROBES[lang][kind]
    return hebrew_gender.render(text, session.get("participant_gender")) if lang == "he" else text


def process_answer(session: dict, turn: dict, question: str, conversation: list, probes_asked: list,
                   cfg: dict = None, appraise=None) -> dict:
    """One candidate answer on a Main question. conversation: the question's exchange so far
    (robot question, answers, probes; the last line is the new answer). Returns the trace record;
    record["probe_text"] is the follow-up to ask, or "" to move on."""
    cfg = cfg or ist.load_config()
    persona = cfg["persona"]
    answer_index = sum(1 for line in conversation if line["speaker"] == "participant")
    key = f"{turn['id']}:{answer_index}"
    records = [r for r in read_trace(session["id"]) if "state" in r]  # skip tone-warning lines
    for rec in records:
        if rec.get("key") == key:  # a Retry: this answer was already processed
            return rec

    prev = _state_from(records, cfg, persona)
    exchange = "\n".join(f"{'Interviewer' if l['speaker'] == 'robot' else 'Candidate'}: {l['text']}"
                         for l in conversation if l.get("text"))
    ap = (appraise or appraisal_mod.appraise)(question, exchange, cfg)
    label = turn.get("order") if not probes_asked else f"{turn.get('order')}.{len(probes_asked)}"
    res = ist.update(prev, ap, label, probes_asked, cfg, persona)
    now = res.state
    score = ist.score(now, cfg, persona)
    mode = expression.signaling_mode(now.state, now.emotions, cfg, score)
    probe_text = probe_line(res.probe, session) if res.probe else ""
    record = {
        "key": key, "turn": label, "turn_id": turn["id"], "persona": persona,
        "question": question, "answer": conversation[-1]["text"] if conversation else "",
        "response_type": ap.get("response_form", ""), "sar": ap.get("sar", {}),
        "state": {k: round(v, 4) for k, v in now.state.items()},
        "emotions": {k: round(v, 4) for k, v in now.emotions.items()},
        "deltas": res.deltas,
        "expression": {"signaling_mode": mode, "behaviors": expression.behaviors(res.probe, now.state, cfg, mode)},
        "probe": res.probe or "", "probe_text": probe_text,
        "face_emotion_mapped": ist.face_emotion(prev, now, cfg),  # C2 mapping, not live yet
        "score": round(score, 4), "decided_at": now.decided_at, "decision": now.decision,
        "answers_seen": now.answers_seen,
        "note": expression.note(label, ap, res.deltas, res.probe, now.state, cfg),
        "consistency_ok": expression.consistency_ok(probe_text, now.emotions, cfg),
        "appraisal": ap,
    }
    path = trace_path(session["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def check_reply(session_id: str, turn_id: str, reply: str, cfg: dict = None) -> bool:
    """The tone check on the robot's next line (acknowledgement / reaction) against the latest
    logged emotions [DESIGN]. Logs a warning record when it doesn't match; never blocks."""
    cfg = cfg or ist.load_config()
    records = [r for r in read_trace(session_id) if r.get("turn_id") == turn_id and "emotions" in r]
    if not records:
        return True
    ok = expression.consistency_ok(reply, records[-1]["emotions"], cfg)
    if not ok:
        with trace_path(session_id).open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": f"{turn_id}:tone", "turn_id": turn_id, "warning": "tone_mismatch",
                                "reply": reply, "skepticism": records[-1]["emotions"]["skepticism"]},
                               ensure_ascii=False) + "\n")
    return ok
