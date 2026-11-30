"""
conversation_flow.py -- the Live-mode turn state machine: which step comes
next in a turn. Kept apart from engine_worker.py's polling loop so it can
be tested with a fake website and a fake robot.

engine_worker calls advance() for the session's current turn (the first
one by order that isn't done/skipped). advance() runs that turn as far as
it can go without the researcher: it speaks, listens (blocking, up to
~3.5 min), processes, and stops at awaiting_approval / awaiting_feedback,
at done / skipped, or when it sets engine_error.

The website's Retry button only clears engine_error (plan decision P5); the
next advance() re-runs the turn's current status, so every handler must be
safe to run twice.

See docs/superpowers/specs/2026-11-04-autonomous-robot-conversation-design.md
("Turn flow", "Error handling").
"""

import contextvars
import time
from concurrent.futures import ThreadPoolExecutor

from engine import acknowledgement
from engine import debrief
from engine import emotion_classifier
from connectors import supabase_client as db
import config
from connectors import furhat_client
from engine import hebrew_gender
from engine import interviewer
from engine import reflection_table
from connectors import llm_client
from engine import small_talk
from engine.worker_common import WORKER_ID, log, now, timed

PBDI_CATEGORY = "Behavioral (PBDI)"
# The per-turn PE question was asked after each reaction until 2026-11-19, when
# perspective-taking moved to the end, into the friend debrief
# (docs/superpowers/specs/2026-11-19-move-pe-to-end-design.md). Kept only so the
# dialogue history of earlier sessions still reads right.
PE_QUESTION = "שמת לב איך הגבתי? מה לדעתך עבר עליי?"
NOT_HEARD_LINE = "סליחה, לא שמעתי. אפשר לחזור?"
FINISHED = ("done", "skipped")
WAITING_FOR_RESEARCHER = ("awaiting_approval", "awaiting_feedback")
HISTORY_TURNS = 10  # spec: the small-talk prompt sees the last 10 turns

_robot_wait_started = {}  # turn id -> monotonic time the robot was first seen down
_heard = {}  # (turn id, "answer") -> text heard but not yet saved: a failed save must not lose it


class RobotDown(Exception):
    """The bridge stopped answering in the middle of a step."""


class Stopped(Exception):
    """The researcher skipped this turn mid-way (2026-11-19): the website already marked it
    skipped and the robot was told to stop; the flow drops the turn without writing to it."""


_stopped = set()      # turn ids the researcher skipped mid-way (set by engine_worker's stop watcher)
_current = {"id": None}  # the turn advance() is running now


def request_stop(turn_id) -> None:
    """Called from the stop-watcher thread when the website sends a stop for a turn."""
    if turn_id:
        _stopped.add(turn_id)


def _check_stopped() -> None:
    if _current["id"] in _stopped:
        raise Stopped()


def _order(turn: dict) -> float:
    return turn.get("order") or 0


def current_turn(turns: list):
    """The first turn by order that isn't done or skipped. Turns run strictly in order."""
    for turn in sorted(turns, key=_order):
        if turn.get("status") not in FINISHED:
            return turn
    return None


def advance(turn: dict, session: dict, turns: list, robot_connected: bool, propose) -> bool:
    """Run one Live turn as far as it goes without the researcher. True if it finished."""
    if turn.get("status") in FINISHED:
        _stopped.discard(turn["id"])  # a stop that arrived after the turn ended
    if turn.get("engine_error") or turn.get("status") in WAITING_FOR_RESEARCHER:
        return False
    if not robot_connected:
        _wait_for_robot(turn)
        return False
    _robot_wait_started.pop(turn["id"], None)
    _current["id"] = turn["id"]
    try:
        while turn and not turn.get("engine_error") and turn.get("status") not in FINISHED + WAITING_FOR_RESEARCHER:
            handler = _HANDLERS.get(turn.get("status"))
            if handler is None:
                status = turn.get("status")
                log(f"Turn {turn.get('order')}: unexpected status {status}")
                _update(turn, engine_error=f"unexpected status: {status}")
                return False
            turn = handler(turn, session, turns, propose)
    except RobotDown:
        _update(turn, engine_error="robot disconnected")
        log(f"Turn {turn.get('order')}: robot stopped answering")
        return False
    except Stopped:
        log(f"Turn {turn.get('order')}: skipped by the researcher mid-turn")
        _stopped.discard(turn["id"])
        _heard.pop((turn["id"], "answer"), None)
        return True  # the website already marked it skipped: the next turn starts
    finally:
        _current["id"] = None
    return bool(turn) and turn.get("status") in FINISHED


def _wait_for_robot(turn: dict) -> None:
    started = _robot_wait_started.setdefault(turn["id"], time.monotonic())
    if time.monotonic() - started >= config.ROBOT_WAIT_SECONDS:
        _update(turn, engine_error="robot disconnected")
        _robot_wait_started.pop(turn["id"], None)
        log(f"Turn {turn.get('order')}: robot not reachable for {config.ROBOT_WAIT_SECONDS:.0f}s")


def _update(turn: dict, **fields) -> dict:
    if turn["id"] in _stopped:  # never overwrite the website's skip
        raise Stopped()
    start = time.perf_counter()
    db.update_record("Turn", turn["id"], fields)
    took = time.perf_counter() - start
    if took > 1.0:  # a website write is normally ~0.5 s
        log(f"⏱ Turn {turn.get('order')}: slow website write: {took:.1f}s")
    return {**turn, **fields}


def _say(text: str, session: dict, gestures: bool = True) -> None:
    if not furhat_client.say(text, language=session.get("language"), gestures=gestures,
                             gender=session.get("robot_gender"),
                             listener_gender=session.get("participant_gender"))["sent"]:
        _check_stopped()
        raise RobotDown()
    _check_stopped()


def _skip(turn: dict, reason: str) -> dict:
    log(f"Turn {turn.get('order')}: skipped ({reason})")
    return _update(turn, status="skipped", skipped=True, skip_reason=reason)


def _question_to_say(turn: dict, session: dict) -> str:
    """Question-bank text has slash forms ("ספר/י"); say the participant's form (plan decision P2).
    Generated small-talk lines are already in the right form."""
    text = turn.get("question_text", "")
    return text if turn.get("generated_by_engine") else hebrew_gender.render(text, session.get("participant_gender"))


def _position(turn: dict, turns: list) -> tuple:
    same_phase = [t for t in sorted(turns, key=_order) if t.get("phase") == turn.get("phase")]
    ids = [t["id"] for t in same_phase]
    return (ids.index(turn["id"]) + 1 if turn["id"] in ids else 1), max(len(ids), 1)


def _small_talk_log(turn: dict) -> list:
    """Every line of a small-talk turn's conversation (robot opening, answers, follow-ups)."""
    return turn.get("small_talk_log") or [{"speaker": "robot", "text": turn.get("question_text", "")}]


def _pending_follow_up(turn: dict):
    """The robot's follow-up line when it was decided but not yet answered, else None."""
    log_ = turn.get("small_talk_log") or []
    return log_[-1]["text"] if len(log_) > 1 and log_[-1]["speaker"] == "robot" else None


def _line_to_say(turn: dict, session: dict) -> str:
    return _pending_follow_up(turn) or _question_to_say(turn, session)


def dialogue_history(turns: list, turn: dict) -> list:
    """What was said before this turn (last HISTORY_TURNS turns), for the small-talk prompt."""
    earlier = [t for t in sorted(turns, key=_order) if _order(t) < _order(turn)][-HISTORY_TURNS:]
    lines = []
    for t in earlier:
        if t.get("small_talk_log"):
            lines.extend(line for line in t["small_talk_log"] if line.get("text"))
            if t.get("robot_line") and not any(line.get("text") == t["robot_line"] for line in t["small_talk_log"]):
                lines.append({"speaker": "robot", "text": t["robot_line"]})  # a Main turn with follow-ups
            continue
        feedback = (t.get("final_feedback") or t.get("proposed_feedback")) if t.get("status") == "done" else None
        for speaker, text in (("robot", t.get("question_text")),
                              ("participant", t.get("participant_answer")),
                              ("robot", t.get("robot_line")),
                              ("robot", PE_QUESTION if t.get("participant_pe_answer") else None),
                              ("participant", t.get("participant_pe_answer")),
                              ("robot", feedback)):
            if text:
                lines.append({"speaker": speaker, "text": text})
    return lines


def _listen_for(repeat_line: str, session: dict, backchannel: bool = True) -> tuple:
    """(text, None), or (None, skip_reason). On silence the robot repeats repeat_line once;
    on unrecognized speech it asks the participant to repeat once (spec "Error handling")."""
    repeated = asked_again = False
    while True:
        heard = furhat_client.listen(backchannel=backchannel)
        if heard.get("status") == "stopped":
            raise Stopped()
        _check_stopped()
        text = (heard.get("text") or "").strip()
        if heard.get("status") == "ok" and text:
            return text, None
        if heard.get("status") == "no_speech":
            if repeated:
                return None, "no_answer"
            repeated = True
            _say(repeat_line, session, gestures=backchannel)
        else:
            if not furhat_client.health_check():
                raise RobotDown()
            if asked_again:
                return None, "no_recognition"
            asked_again = True
            _say(NOT_HEARD_LINE, session, gestures=backchannel)


# ── Status handlers: each does one step and returns the updated turn ──────

def _start(turn, session, turns, propose):
    """queued (or awaiting_answer, plan decision P7): claim the turn."""
    if not db.claim("Turn", turn["id"], turn["status"],
                     {"status": "robot_speaking", "claimed_by": WORKER_ID, "claimed_at": now()}):
        return None  # another worker has it
    return {**turn, "status": "robot_speaking", "claimed_by": WORKER_ID}


def _speak(turn, session, turns, propose):
    """robot_speaking: the question (generated for small talk), a small-talk follow-up, or, after
    the answer, the acknowledgement."""
    follow_up = _pending_follow_up(turn)
    if follow_up:
        _say(follow_up, session)
        return _update(turn, status="listening")
    if turn.get("participant_answer"):
        _say(turn["robot_line"], session)
        return _update(turn, status="done", done_at=now())
    if _is_scripted_opening(turn):
        return _speak_scripted(turn, session, turns)
    if turn.get("phase") == "Debrief" and not turn.get("question_text"):
        return _speak_debrief_opener(turn, session)
    if turn.get("generated_by_engine") and not turn.get("question_text"):
        position, total = _position(turn, turns)
        line = small_talk.generate_line(turn.get("phase"), position, total, turn.get("expects_answer") is not False,
                                        dialogue_history(turns, turn), session.get("language", "he"),
                                        session.get("participant_gender"), session.get("robot_gender"),
                                        session.get("participant_name"), session.get("id"))
        turn = _update(turn, question_text=line, engine_model=llm_client.current_model("lines"))
    _say(_question_to_say(turn, session), session)
    if turn.get("expects_answer") is False:
        return _update(turn, status="done", done_at=now())
    return _update(turn, status="listening")


def _is_scripted_opening(turn: dict) -> bool:
    """A line of the fixed opening script (website plan, 2026-11-17): said word for word."""
    return (turn.get("phase") == "Opening" and not turn.get("generated_by_engine")
            and bool(turn.get("question_text")))


def _speak_scripted(turn, session, turns):
    """A scripted opening line: a short generated reaction to the last answer (not on the
    first line), then the script question word for word. The line is saved before it is
    said, so a re-run says the same words again."""
    log_ = turn.get("small_talk_log") or []
    if log_ and log_[0]["speaker"] == "robot":
        line = log_[0]["text"]
    else:
        question = _question_to_say(turn, session)
        position, _ = _position(turn, turns)
        reaction = None
        if position > 1:
            reaction = small_talk.bridge(dialogue_history(turns, turn), session.get("language", "he"),
                                         session.get("participant_gender"), session.get("robot_gender"),
                                         session.get("participant_name"), session.get("id"))
        if reaction and reaction[-1] not in ".!?":
            reaction += "."  # the question stays its own sentence, so its prepared audio is found
        line = f"{reaction} {question}" if reaction else question
        turn = _update(turn, small_talk_log=[{"speaker": "robot", "text": line}],
                       engine_model=llm_client.current_model("lines"))
    _say(line, session)
    return _update(turn, status="listening")


def _friend_gender(session: dict):
    """The friend's grammatical gender: its own voice's, or -- when it keeps the interviewer's
    voice (FRIEND_VOICE empty, researcher decision 2026-11-17) -- the interviewer's."""
    if config.FRIEND_VOICE:
        return config.VOICE_GENDERS.get(config.FRIEND_VOICE)
    return session.get("robot_gender")


def _speak_debrief_opener(turn, session):
    """The debrief starts: the robot becomes the friend (once; never switched back) and asks
    how the interview went."""
    if config.FRIEND_FACE or config.FRIEND_VOICE:
        result = furhat_client.set_persona(config.FRIEND_FACE, config.FRIEND_VOICE, session.get("language"))
        if not result.get("sent"):
            log(f"Turn {turn.get('order')}: friend persona not applied ({result.get('reason')})")
    else:
        log(f"Turn {turn.get('order')}: the friend keeps the interviewer's face and voice (researcher decision 2026-11-19)")
    line = debrief.opener(session.get("language", "he"), session.get("participant_gender"), _friend_gender(session),
                          interviewer_gender=session.get("robot_gender"))
    turn = _update(turn, question_text=line, small_talk_log=[{"speaker": "robot", "text": line}],
                   engine_model=llm_client.current_model("lines"))
    _say(line, session)
    return _update(turn, status="listening")


# ── The reflection phase (2026-11-19 spec: perspective-taking happens only here) ──
# One Debrief turn; each friend line in small_talk_log is tagged so a re-run knows where
# it is: "moment" (the reacted turn it brings up), "summary", "reveal", "goodbye".
# Order: opener + open follow-ups -> every reacted moment in interview order (+ at most
# DEBRIEF_MAX_MOMENT_FOLLOW_UPS each) -> summary + extraction -> the reveal waits for the
# researcher (awaiting_feedback) -> reveal + goodbye (robot_feedback) -> done.

def _friend_args(session: dict) -> tuple:
    return session.get("language", "he"), session.get("participant_gender"), _friend_gender(session)


def _reacted_turns(turns: list) -> list:
    """The interview moments the robot reacted to, in interview order."""
    return [t for t in sorted(turns, key=_order)
            if t.get("phase") == "Main" and t.get("target_emotion") and t.get("status") == "done"]


def _debrief_wrapped(turn: dict) -> bool:
    """The friend already summarised: only the extraction / reveal / goodbye may be left."""
    return any(line.get("summary") for line in turn.get("small_talk_log") or [])


def _debrief_reply(turn, session, turns):
    """After the candidate told something: the friend's next line."""
    if _debrief_wrapped(turn):
        return _wrap_up(turn, session, turns, turn["small_talk_log"])
    convo = _small_talk_log(turn) + [{"speaker": "participant", "text": turn["participant_answer"]}]
    return _debrief_next(turn, session, turns, convo)


def _debrief_next(turn, session, turns, convo):
    """The next friend line (a follow-up, or the next reacted moment), or the wrap-up. Also
    after silence: then there is no follow-up, the friend moves on."""
    robot = [line for line in convo if line["speaker"] == "robot"]
    current = robot[-1].get("moment") if robot else None
    answered = convo[-1]["speaker"] == "participant"
    if current is None:
        may_follow_up = len(robot) - 1 < config.DEBRIEF_MAX_FOLLOW_UPS
    else:
        may_follow_up = sum(1 for line in robot if line.get("moment") == current) - 1 \
            < config.DEBRIEF_MAX_MOMENT_FOLLOW_UPS
    if answered and may_follow_up:
        line = debrief.follow_up(convo, *_friend_args(session), interviewer_gender=session.get("robot_gender"))
        if line:
            return _friend_asks(turn, convo, line, current)
    raised = {line.get("moment") for line in robot}
    for t in _reacted_turns(turns):
        if t.get("order") not in raised:
            line = debrief.moment_question(_question_to_say(t, session), t.get("participant_answer", ""), convo,
                                           *_friend_args(session), interviewer_gender=session.get("robot_gender"))
            return _friend_asks(turn, convo, line, t.get("order"))
    return _wrap_up(turn, session, turns, convo)


def _friend_asks(turn, convo, line, moment):
    tagged = {"speaker": "robot", "text": line, **({"moment": moment} if moment is not None else {})}
    return _update(turn, small_talk_log=convo + [tagged], engine_model=llm_client.current_model("lines"),
                   status="robot_speaking")


def _wrap_up(turn, session, turns, convo):
    """The summary (said once), then the moments extracted and graded from the conversation so
    far -- before the reveal, so the reveal never counts as an answer. A re-run after a failed
    extraction only extracts again."""
    if not _debrief_wrapped(turn):
        if not any(line["speaker"] == "participant" for line in convo):
            return _skip(turn, "no_answer")
        line = debrief.summary(convo, *_friend_args(session), interviewer_gender=session.get("robot_gender"))
        convo = convo + [{"speaker": "robot", "text": line, "summary": True}]
        turn = _update(turn, small_talk_log=convo)
        _say(line, session)
    else:
        convo = turn["small_talk_log"]
    try:
        moments = _with_one_retry(lambda: debrief.extract_moments(convo, turns))
    except Exception as e:
        return _fail(turn, e)
    log(f"Turn {turn.get('order')}: debrief moments: {len(moments)}")
    turn = _update(turn, debrief_moments=moments, engine_model=llm_client.current_model("judgment"))
    _background.submit(contextvars.copy_context().run, _reflection_table, turn["id"], session["id"], moments, turns)
    reacted = _reacted_turns(turns)
    if not reacted:
        return _goodbye(turn, session)
    line = debrief.reveal([{"question": _question_to_say(t, session), "answer": t.get("participant_answer", ""),
                            "emotion": t["target_emotion"], "trigger": t.get("emotion_trigger", "")}
                           for t in reacted], *_friend_args(session), interviewer_gender=session.get("robot_gender"))
    return _update(turn, proposed_feedback=line, engine_responded_at=now(), status="awaiting_feedback")


def _reflection_table(turn_id, session_id, moments, turns):
    """The researcher's reflection table, on the Debrief turn (researcher request 2026-11-25:
    shown on the website). Runs in the background while the reveal waits for Approve; a failure
    is only logged (the table can still be built with python -m scripts.perspective)."""
    try:
        with timed("reflection table"):
            lexicon = reflection_table.load_lexicon()
            rows = reflection_table.build_rows(moments, turns, interviewer.read_trace(session_id), lexicon)
            reflection_table.save_lexicon(lexicon)
        db.update_record("Turn", turn_id, {"reflection_table": reflection_table.display_rows(rows)})
    except Exception as e:
        log(f"Reflection table skipped: {type(e).__name__}: {e}")


def _goodbye(turn, session):
    convo = _small_talk_log(turn)
    if not any(line.get("goodbye") for line in convo):
        bye = debrief.goodbye(convo, *_friend_args(session), interviewer_gender=session.get("robot_gender"))
        turn = _update(turn, small_talk_log=convo + [{"speaker": "robot", "text": bye, "goodbye": True}])
        _say(bye, session)
    return _update(turn, status="done", done_at=now())


def _reveal(turn, session):
    """robot_feedback on the Debrief turn (the researcher approved the reveal): say it, then goodbye."""
    convo = _small_talk_log(turn)
    if not any(line.get("reveal") for line in convo):
        text = turn.get("final_feedback") or turn.get("proposed_feedback", "")
        turn = _update(turn, small_talk_log=convo + [{"speaker": "robot", "text": text, "reveal": True}])
        _say(text, session)
    return _goodbye(turn, session)


def _listen_answer(turn, session, turns, propose):
    """listening: the participant's answer."""
    if turn.get("phase") == "Debrief" and _debrief_wrapped(turn):  # Retry after a failed extraction
        return _wrap_up(turn, session, turns, turn["small_talk_log"])
    key = (turn["id"], "answer")
    if key in _heard:  # a retry after a failed save: don't ask the participant again
        text, skip_reason = _heard[key], None
    else:
        text, skip_reason = _listen_for(_line_to_say(turn, session), session)
    if skip_reason and turn.get("phase") == "Debrief":
        return _debrief_next(turn, session, turns, _small_talk_log(turn))  # no answer: the friend moves on
    if skip_reason and _pending_follow_up(turn) and turn.get("phase") == "Main":
        # no reply to a follow-up probe: move on with what they said so far
        silent = _small_talk_log(turn) + [{"speaker": "participant", "text": "", "silent": True}]
        return _update(turn, small_talk_log=silent, status="engine_processing")
    if skip_reason and _pending_follow_up(turn):
        return _update(turn, status="done", done_at=now())  # no reply to a follow-up: just move on
    if skip_reason:
        return _skip(turn, skip_reason)
    _heard[key] = text
    log(f"Turn {turn.get('order')}: heard answer: {text}")
    saved = _update(turn, participant_answer=text, answer_submitted_at=now(), status="engine_processing")
    _heard.pop(key, None)
    return saved


def _with_one_retry(call):
    """Spec "Error handling": an LLM step is retried once before the researcher sees engine_error."""
    try:
        return call()
    except Exception:
        return call()


def _fail(turn: dict, error: Exception) -> dict:
    log(f"Turn {turn.get('order')}: {type(error).__name__}: {error}")
    return _update(turn, engine_error=f"{type(error).__name__}: {error}")


def _process(turn, session, turns, propose):
    """engine_processing, timed: everything between the answer and the next line or the proposal."""
    with timed(f"Turn {turn.get('order')}: engine thinking (total)"):
        return _process_steps(turn, session, turns, propose)


def _process_steps(turn, session, turns, propose):
    """engine_processing: after a debrief or small-talk answer (the next line is the reply);
    after a Main answer (PBDI proposal for approval, or a content-only acknowledgement)."""
    if turn.get("phase") == "Debrief":
        return _debrief_reply(turn, session, turns)
    if turn.get("generated_by_engine") or _is_scripted_opening(turn):
        extra = {}
        if _interviewer_thinks(turn):  # a scripted opening answer (researcher decision 2026-11-29)
            convo = _small_talk_log(turn) + [{"speaker": "participant", "text": turn["participant_answer"]}]
            probe = _think(turn, session, convo)
            if probe:
                return _update(turn, small_talk_log=convo + [probe], status="robot_speaking")
            extra = {"emotion_process": _emotion_process(session, turn)}
        return _small_talk_reply(turn, session, turns, extra)
    early = None
    if turn.get("phase") == "Main":
        convo = _main_convo(turn, session)
        if turn.get("category") == PBDI_CATEGORY:  # the classifier runs while the appraisal does
            early = _classify_early(turn, _joined_answer(convo), _emotions_shown(turns, turn))
        if _interviewer_thinks(turn):
            turn, asks = _interviewer_layer(turn, session, convo)
            if asks:
                return turn  # the follow-up probe is said next; the early pick is dropped
    if turn.get("category") == PBDI_CATEGORY:
        return _propose(turn, session, propose, _emotions_shown(turns, turn), early)
    with timed(f"Turn {turn.get('order')}: acknowledgement"):
        ack = acknowledgement.acknowledge(turn.get("question_text", ""), turn["participant_answer"],
                                          session.get("language", "he"), session.get("participant_gender"),
                                          session.get("robot_gender"))
    _tone_check(session, turn, ack["line"])
    return _update(turn, robot_line=ack["line"], guardrail_flag=ack["guardrail_flag"],
                   guardrail_reason=ack["guardrail_reason"], engine_model=llm_client.current_model("lines"),
                   emotion_process=_emotion_process(session, turn), status="robot_speaking")


# Two threads: the emotion classifier of a PBDI answer runs here while the appraisal runs on the
# main thread (researcher decision 2026-11-25: ~3 s less silence, same emotion picks).
_classifier_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="classifier")
# One thread for work nobody waits on (the reflection table).
_background = ThreadPoolExecutor(max_workers=1, thread_name_prefix="background")

# Trace fields the website doesn't need (ids, and what the turn already shows).
_TRACE_HIDDEN = ("key", "turn_id", "persona", "question", "decided_at", "decision", "score", "consistency_ok")


def _emotion_process(session, turn, classifier=None) -> dict:
    """How the emotion was chosen, for the website (researcher request 2026-11-25): this turn's
    interviewer-layer records (one per answer part) and, for a PBDI answer, the classifier's pick."""
    try:
        records = [{k: v for k, v in r.items() if k not in _TRACE_HIDDEN}
                   for r in interviewer.read_trace(session["id"]) if r.get("turn_id") == turn["id"] and "state" in r]
    except Exception as e:
        log(f"Turn {turn.get('order')}: emotion process trace unreadable: {e}")
        records = []
    process = {"interviewer": records}
    if classifier:
        process["classifier"] = classifier
    return process


def _classify_early(turn, answer: str, shown: list):
    """Start the emotion classifier now and return its Future. copy_context: the thread keeps the
    session's model choice (llm_client.model_override is a context variable)."""
    question, label = turn.get("question_text", ""), f"Turn {turn.get('order')}: emotion classifier (alongside appraisal)"

    def classify():
        with timed(label):
            return emotion_classifier.classify_emotion(question, answer, shown)

    return _classifier_pool.submit(contextvars.copy_context().run, classify)


def _main_convo(turn, session) -> list:
    """A Main question's exchange so far (question, answers, probes), the newest answer last."""
    convo = _small_talk_log(turn) if turn.get("small_talk_log") else \
        [{"speaker": "robot", "text": _question_to_say(turn, session)}]
    if convo[-1]["speaker"] == "robot":
        convo = convo + [{"speaker": "participant", "text": turn.get("participant_answer", "")}]
    return convo


def _joined_answer(convo: list) -> str:
    """Every part of the candidate's answer (before and after probes), joined."""
    return " ".join(line["text"] for line in convo if line["speaker"] == "participant" and line.get("text"))


def _interviewer_thinks(turn: dict) -> bool:
    """The interviewer's thoughts (appraisal + rules) run on every Main answer and on the scripted
    opening (researcher decision 2026-11-29), never on small talk such as "מה שלומך"
    (config.NO_THOUGHTS_PHRASES), the Closing or the friend debrief."""
    if turn.get("phase") != "Main" and not _is_scripted_opening(turn):
        return False
    question = turn.get("question_text") or ""
    return not any(phrase in question for phrase in config.NO_THOUGHTS_PHRASES)


def _think(turn, session, convo):
    """The interviewer layer on the newest answer in convo (docs/emotion_layer_plan.md): its state
    and private note are logged; for missing CONTENT it returns the follow-up probe line to say
    next (at most 3 per question, decision C3), else None. It never stops the interview."""
    new_answer = convo[-1]["speaker"] == "participant" and convo[-1].get("text") and not convo[-1].get("silent")
    if not new_answer:
        return None
    asked = [line["probe"] for line in convo if line.get("probe")]
    try:
        with timed(f"Turn {turn.get('order')}: appraisal + rules"):
            record = interviewer.process_answer(session, turn, turn.get("question_text", ""), convo, asked)
    except Exception as e:
        log(f"Turn {turn.get('order')}: interviewer layer skipped: {type(e).__name__}: {e}")
        return None
    if record.get("probe_text"):
        return {"speaker": "robot", "text": record["probe_text"], "probe": record["probe"]}
    return None


def _interviewer_layer(turn, session, convo):
    """A Main answer through the interviewer layer. Returns (turn, True) when a probe is to be
    said next, else (turn with the full answer -- every part joined, False)."""
    probe = _think(turn, session, convo)
    if probe:
        return _update(turn, small_talk_log=convo + [probe], status="robot_speaking"), True
    fields = {"participant_answer": _joined_answer(convo)}
    if len(convo) > 2:
        fields["small_talk_log"] = convo
    return _update(turn, **fields), False


def _tone_check(session, turn, reply):
    """[DESIGN] the robot's line against the interviewer's logged emotions; a mismatch is logged."""
    try:
        interviewer.check_reply(session["id"], turn["id"], reply)
    except Exception as e:
        log(f"Turn {turn.get('order')}: tone check skipped: {e}")


def _emotions_shown(turns: list, turn: dict) -> list:
    """The last 2 emotions proposed on earlier turns (fewer if fewer exist), so the
    classifier can vary its pick."""
    shown = [t["target_emotion"] for t in sorted(turns, key=_order)
             if _order(t) < _order(turn) and t.get("target_emotion")]
    return shown[-2:]


def _small_talk_reply(turn, session, turns, extra=None):
    """After a small-talk answer: a follow-up question (the robot says it next), or move on.
    extra: more fields to save with it (the interviewer's process on an opening answer)."""
    extra = extra or {}
    convo = _small_talk_log(turn) + [{"speaker": "participant", "text": turn["participant_answer"]}]
    position, total = _position(turn, turns)
    follow_ups = sum(1 for line in convo if line["speaker"] == "robot") - 1
    ready_to_start = (turn.get("phase") == "Opening" and position == total  # the generated "ready to start?"
                      and not _is_scripted_opening(turn))
    may_continue = follow_ups < config.SMALL_TALK_MAX_FOLLOW_UPS and not ready_to_start
    line = None
    if may_continue:
        line = small_talk.follow_up(turn.get("phase"), dialogue_history(turns, turn) + convo,
                                    session.get("language", "he"), session.get("participant_gender"),
                                    session.get("robot_gender"), session.get("participant_name"),
                                    session.get("id"))
    if line:
        return _update(turn, small_talk_log=convo + [{"speaker": "robot", "text": line}],
                       engine_model=llm_client.current_model("lines"), status="robot_speaking", **extra)
    return _update(turn, small_talk_log=convo, status="done", done_at=now(), **extra)


def _propose(turn, session, propose, used_emotions, early=None):
    """PBDI: emotion + reply, then wait for the researcher's Approve. early: the classifier's
    Future started alongside the appraisal; if it failed, the proposal classifies again."""
    extra = {}
    if early is not None:
        try:
            extra["reaction"] = early.result()
        except Exception as e:
            log(f"Turn {turn.get('order')}: early emotion pick failed, classifying again: {type(e).__name__}: {e}")
    try:
        proposal = _with_one_retry(
            lambda: propose(turn.get("question_text", ""), turn["participant_answer"], session.get("mode"),
                            used_emotions=used_emotions, language=session.get("language", "he"),
                            participant_gender=session.get("participant_gender"),
                            robot_gender=session.get("robot_gender"), **extra))
    except Exception as e:  # after one retry: engine_error, and the researcher's Retry re-runs this step
        return _fail(turn, e)
    log(f"Turn {turn.get('order')}: proposed {proposal.get('target_emotion')} ({proposal.get('intensity')})")
    model = llm_client.current_model("judgment")
    process = _emotion_process(session, turn, {
        "emotion": proposal.get("target_emotion"), "intensity": proposal.get("intensity"),
        "trigger": proposal.get("emotion_trigger", ""), "valence": proposal.get("valence"),
        "arousal": proposal.get("arousal"), "avoided": list(used_emotions), "model": model})
    return _update(turn, **proposal, emotion_process=process, engine_model=model, engine_error="",
                   engine_responded_at=now(), status="awaiting_approval")


def _react(turn, session, turns, propose):
    """robot_reacting (set by the researcher's Approve): emotion + reply, then the turn ends.
    No PE question any more: perspective-taking happens in the debrief (2026-11-19 spec)."""
    done = db.list_records("RobotCommand", {"turn": turn["id"], "type": "say_with_gesture", "status": "done"}, limit=1)
    if done:  # Retry after the reaction already played: never repeat it (P5), just close the turn
        return _update(turn, robot_line=done[0]["text"], status="done", done_at=now())
    text = turn.get("final_reply") or turn.get("proposed_reply", "")
    count = len(db.list_records("RobotCommand", {"session": session["id"]}, limit=1000))
    cmd = db.create_record("RobotCommand", {
        "session": session["id"], "turn": turn["id"], "sequence": count + 1,
        "type": "say_with_gesture", "text": text, "emotion": turn.get("target_emotion"),
        "intensity": turn.get("intensity"), "language": session.get("language", "he"),
        "status": "sent", "sent_at": now(),
    })
    with timed(f"Turn {turn.get('order')}: robot reaction (face + speech)"):
        result = furhat_client.react(turn["target_emotion"], int(turn["intensity"]), text=text,
                                     language=session.get("language"), gender=session.get("robot_gender"),
                                     listener_gender=session.get("participant_gender"))
    if not result["sent"]:
        db.update_record("RobotCommand", cmd["id"], {"status": "error", "error_message": result["reason"]})
        raise RobotDown()
    db.update_record("RobotCommand", cmd["id"], {"status": "done", "completed_at": now()})
    return _update(turn, robot_line=text, status="done", done_at=now())


def _give_feedback(turn, session, turns, propose):
    """robot_feedback (set by the researcher's Approve): the friend's reveal on the Debrief turn;
    on a turn from before 2026-11-19, the robot's per-turn feedback."""
    if turn.get("phase") == "Debrief":
        return _reveal(turn, session)
    _say(turn.get("final_feedback") or turn.get("proposed_feedback", ""), session)
    return _update(turn, status="done", done_at=now())


_HANDLERS = {
    "queued": _start,
    "awaiting_answer": _start,
    "robot_speaking": _speak,
    "listening": _listen_answer,
    "engine_processing": _process,
    "robot_reacting": _react,
    "robot_feedback": _give_feedback,
}
