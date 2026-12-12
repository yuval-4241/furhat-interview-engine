"""
interviewer.py -- the interviewer emotion layer for one candidate answer
(docs/emotion_layer_plan.md): appraisal -> rules -> expression -> note -> one
JSON record in logs/<session_id>/emotion_trace.jsonl.

The state is rebuilt from the trace file, so a restarted worker continues
where it was; a record is keyed by (turn id, answer index), so a Retry never
writes the same answer twice.
"""

import json
import re
from pathlib import Path

from engine import appraisal as appraisal_mod
from engine import expression
from engine import hebrew_gender
from engine import interviewer_state as ist
from prompts.appraisal_prompt import PROBES

LOG_DIR = Path(__file__).resolve().parent.parent / "logs"


def trace_path(session_id: str) -> Path:
    return LOG_DIR / str(session_id) / "emotion_trace.jsonl"


# Fields that traces written before 2026-12-12 hold and today's code no longer uses.
_OLD_FIELDS = ("persona", "decided_at", "decision", "score", "expression", "consistency_ok")


def _upgrade(rec: dict) -> dict:
    """An older record in today's shape: the removed fields and variables dropped, and the rule
    names without their old letter ("C.specific_details" -> "specific_details")."""
    rec = {k: v for k, v in rec.items() if k not in _OLD_FIELDS}
    rec["state"] = {k: v for k, v in rec["state"].items() if k in ist.STATE_VARS}
    rec["emotions"] = {k: v for k, v in rec.get("emotions", {}).items() if k in ist.EMOTIONS}
    for d in rec.get("deltas") or []:
        if re.match(r"^[ABCD]\.", d.get("rule", "")):
            d["rule"] = d["rule"][2:]
    return rec


def read_trace(session_id: str) -> list:
    """The session's answer records, oldest first (older traces upgraded; their tone-warning
    lines, which have no state, skipped)."""
    path = trace_path(session_id)
    if not path.exists():
        return []
    lines = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return [_upgrade(r) for r in lines if "state" in r]


def state_from(records: list, cfg: dict) -> ist.InterviewerState:
    """The interviewer's state after these records (the initial state if there are none)."""
    if not records:
        return ist.InterviewerState.initial(cfg)
    last = records[-1]
    return ist.InterviewerState(state=dict(last["state"]), emotions=dict(last["emotions"]),
                                answers_seen=last.get("answers_seen", len(records)))


def probe_line(kind: str, session: dict) -> str:
    lang = session.get("language") if session.get("language") in PROBES else "he"
    text = PROBES[lang][kind]
    return hebrew_gender.render(text, session.get("participant_gender")) if lang == "he" else text


def process_answer(session: dict, turn: dict, question: str, conversation: list, probes_asked: list,
                   cfg: dict = None, appraise=None, behavioural: bool = True) -> dict:
    """One candidate answer on a Main question. conversation: the question's exchange so far
    (robot question, answers, probes; the last line is the new answer). Returns the trace record;
    record["probe_text"] is the follow-up to ask, or "" to move on."""
    cfg = cfg or ist.load_config()
    answer_index = sum(1 for line in conversation if line["speaker"] == "participant")
    key = f"{turn['id']}:{answer_index}"
    records = read_trace(session["id"])
    for rec in records:
        if rec.get("key") == key:  # a Retry: this answer was already processed
            return rec

    prev = state_from(records, cfg)
    exchange = "\n".join(f"{'Interviewer' if l['speaker'] == 'robot' else 'Candidate'}: {l['text']}"
                         for l in conversation if l.get("text"))
    ap = (appraise or appraisal_mod.appraise)(question, exchange, cfg)
    label = turn.get("order") if not probes_asked else f"{turn.get('order')}.{len(probes_asked)}"
    res = ist.update(prev, ap, probes_asked, cfg, behavioural)
    now = res.state
    probe_text = probe_line(res.probe, session) if res.probe else ""
    record = {
        "key": key, "turn": label, "turn_id": turn["id"],
        "question": question, "answer": conversation[-1]["text"] if conversation else "",
        "response_type": ap.get("response_form", ""), "sar": ap.get("sar", {}),
        "state": {k: round(v, 4) for k, v in now.state.items()},
        "emotions": {k: round(v, 4) for k, v in now.emotions.items()},
        "deltas": res.deltas,
        "probe": res.probe or "", "probe_text": probe_text,
        "face_emotion_mapped": ist.face_emotion(prev, now, cfg),  # logged only
        "answers_seen": now.answers_seen,
        "note": expression.note(label, ap, res.deltas, res.probe),
        "appraisal": ap,
    }
    path = trace_path(session["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record
