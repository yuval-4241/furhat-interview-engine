"""
Engine worker — polls the lab website (Supabase) and does all the work
behind it (the website is frontend + DB only and never calls the Engine;
it creates every Turn and owns the LLM model list).

Live sessions are run by the robot itself through conversation_flow.py
(small talk, questions, listening, reactions, PE). Simulation and Mock keep
the typed-answer flow below.

Run by hand on experiment days only, stop with Ctrl+C:
    set -a; source .env; set +a
    python -m engine.engine_worker

See docs/superpowers/specs/2026-11-02-base44-lab-app-integration-design.md (written for the
old Base44 website; the statuses and fields are the same on Supabase).
"""

import threading
import time

import config
from connectors import supabase_client as db
from engine import conversation_flow
from engine import emotion_classifier
from connectors import furhat_client
from connectors import llm_client
from engine import llm_line
from connectors import model_registry
from engine import reaction_line
from engine.worker_common import WORKER_ID, log as _log, now as _now, timed

# RobotCommand id -> monotonic time it was first seen waiting for the robot
_robot_wait_started = {}

_personas_applied = set()  # session ids whose face/voice were already sent to the robot
_robot_was_connected = False  # last poll's robot state: a restarted skill has lost the persona


def _app_level(level: str) -> str:
    # Engine uses low/medium/high, the website Low/Medium/High
    return level.capitalize()


# ── Heartbeat ───────────────────────────────────────────────────────────────

_heartbeat_id = None  # looked up once, so each heartbeat costs one request


def send_heartbeat(robot_connected: bool) -> None:
    global _heartbeat_id
    fields = {
        "last_seen": _now(),
        "engine_version": config.ENGINE_VERSION,
        "robot_connected": robot_connected,
        "active_model": config.MODEL_DEFAULT,
    }
    if _heartbeat_id is None:
        records = db.list_records("EngineHeartbeat", {"key": "engine-main"})
        if not records:
            records = [db.create_record("EngineHeartbeat", {"key": "engine-main", **fields})]
        _heartbeat_id = records[0]["id"]
    db.update_record("EngineHeartbeat", _heartbeat_id, fields)


def heartbeat_once() -> None:
    try:
        send_heartbeat(furhat_client.health_check())
    except db.LabDBError as e:  # RateLimited too: the next beat is WORKER_HEARTBEAT_EVERY away anyway
        _log(f"Heartbeat failed: {e}")
    except Exception as e:  # the heartbeat thread must never die silently
        _log(f"Heartbeat failed: {type(e).__name__}: {e}")


def start_heartbeat_thread() -> threading.Thread:
    """Heartbeat on its own thread (plan decision P8): a /listen in the main loop blocks
    for up to ~3.5 min, and the website shows "Engine unavailable" after 60 s without one."""
    def run():
        while True:
            heartbeat_once()
            time.sleep(config.WORKER_HEARTBEAT_EVERY)

    thread = threading.Thread(target=run, name="heartbeat", daemon=True)
    thread.start()
    return thread


# ── awaiting_engine -> awaiting_approval ────────────────────────────────────

def build_proposal(question: str, answer: str, mode: str, used_emotions=(), language: str = "he",
                   participant_gender=None, robot_gender=None, reaction=None) -> dict:
    """reaction: the emotion classifier's result when it already ran (Live: alongside the appraisal)."""
    if mode == "Mock":
        emotion, intensity, trigger = "HAPPINESS", 2, ""
    else:
        if reaction is None:
            with timed("emotion classifier"):
                reaction = emotion_classifier.classify_emotion(question, answer, used_emotions)
        emotion, intensity = reaction["emotion"], reaction["intensity"]
        trigger = reaction.get("trigger", "")

    valence = emotion_classifier.derive_valence(emotion)
    arousal = emotion_classifier.derive_arousal(intensity)
    if mode == "Mock":
        reply = reaction_line.FALLBACK_LINES[llm_line.language_or_default(language)][emotion]
    else:  # the spoken reply comes from the same classified emotion as the face
        with timed("reaction line"):
            reply = reaction_line.generate(emotion, intensity, question, answer, language,
                                           participant_gender, robot_gender)
    return {
        "target_emotion": emotion,
        "intensity": intensity,
        "emotion_trigger": trigger,  # what in the answer caused it; the PE reason is graded against it
        "valence": _app_level(valence),
        "arousal": _app_level(arousal),
        "proposed_reply": reply,
        # answer key for the PE step — shown to the researcher only after the participant answers
        "pe_answer_feeling": emotion,
        "pe_answer_why": trigger,
    }


def process_turn(turn: dict, session: dict) -> None:
    if not db.claim("Turn", turn["id"], "awaiting_engine",
                     {"status": "engine_processing", "claimed_by": WORKER_ID, "claimed_at": _now()}):
        return
    try:
        earlier = sorted(db.list_records("Turn", {"session": session["id"]}, limit=200),
                         key=lambda t: t.get("order") or 0)
        used = [t["target_emotion"] for t in earlier if t["id"] != turn["id"] and t.get("target_emotion")][-2:]
        speech = speech_context(session)
        proposal = build_proposal(turn["question_text"], turn.get("participant_answer", ""), session.get("mode"),
                                  used, session.get("language", "he"), speech["participant_gender"],
                                  speech["robot_gender"])
    except Exception as e:
        # stays in engine_processing; the website shows engine_error + a Retry button
        db.update_record("Turn", turn["id"], {"engine_error": f"{type(e).__name__}: {e}"})
        _log(f"Turn {turn.get('order')}: evaluation failed: {e}")
        return
    model = llm_client.current_model("judgment")
    db.update_record("Turn", turn["id"], {
        **proposal,
        # how the emotion was chosen (website panel, 2026-11-25); no interviewer layer here
        "emotion_process": {"interviewer": [], "classifier": {
            "emotion": proposal["target_emotion"], "intensity": proposal["intensity"],
            "trigger": proposal.get("emotion_trigger", ""), "valence": proposal.get("valence"),
            "arousal": proposal.get("arousal"), "avoided": used, "model": model}},
        "engine_error": "",
        "engine_model": model,
        "status": "awaiting_approval",
        "engine_responded_at": _now(),
    })
    _log(f"Turn {turn.get('order')}: proposed {proposal['target_emotion']} ({proposal['intensity']})")


# ── robot_reacting -> done ──────────────────────────────────────────────────

def react_turn(turn: dict, session: dict) -> None:
    """Simulation/Mock: no robot, so the approved reaction just ends the turn. No PE question
    any more: perspective-taking happens in the debrief (2026-11-19 spec, Q4)."""
    db.update_record("Turn", turn["id"], {"status": "done", "done_at": _now(),
                                           "robot_line": turn.get("final_reply") or turn.get("proposed_reply", "")})


def stop_now(cmd: dict) -> None:
    """A stop from the website (Skip / end / emergency): the robot stops speaking and listening at
    once, and the flow drops that turn without writing to it (2026-11-19)."""
    conversation_flow.request_stop(cmd.get("turn"))
    result = furhat_client.stop()
    db.update_record("RobotCommand", cmd["id"], {"status": "done" if result["sent"] else "error",
                                                  "completed_at": _now(),
                                                  "error_message": "" if result["sent"] else result["reason"]})
    _log(f"Stop for turn {cmd.get('turn')}: {'sent' if result['sent'] else result['reason']}")


def handle_stops_once() -> None:
    for cmd in db.list_records("RobotCommand", {"type": "stop", "status": "pending"}, limit=20):
        stop_now(cmd)


def start_stop_thread() -> threading.Thread:
    """Stops on their own thread: the main loop is blocked while the robot speaks or listens,
    so a Skip must reach the robot from here, within ~1 s."""
    def run():
        while True:
            try:
                handle_stops_once()
            except Exception as e:  # must never die silently
                _log(f"Stop watcher: {type(e).__name__}: {e}")
            time.sleep(config.WORKER_STOP_POLL)

    thread = threading.Thread(target=run, name="stops", daemon=True)
    thread.start()
    return thread


def execute_command(cmd: dict, robot_connected: bool) -> None:
    """Send one pending RobotCommand — the Engine's own or one the website created (e.g. reading a question)."""
    if cmd.get("type") == "stop":
        stop_now(cmd)
        return
    if not robot_connected:
        started = _robot_wait_started.setdefault(cmd["id"], time.monotonic())
        if time.monotonic() - started < config.ROBOT_WAIT_SECONDS:
            return  # try again next poll
        db.update_record("RobotCommand", cmd["id"], {
            "status": "error", "error_message": "Robot not reachable for 60s"})
        _log(f"Command {cmd.get('type')}: robot not reachable — giving up")
    else:
        db.update_record("RobotCommand", cmd["id"], {"status": "sent", "sent_at": _now()})
        if cmd.get("type") == "say":
            result = furhat_client.say(cmd.get("text", ""), language=cmd.get("language"))
        else:
            result = furhat_client.react(cmd["emotion"], int(cmd["intensity"]), text=cmd.get("text"),
                                         language=cmd.get("language"))
        if result["sent"]:
            db.update_record("RobotCommand", cmd["id"], {"status": "done", "completed_at": _now()})
            _log(f"Robot: {cmd.get('type')} {cmd.get('emotion') or ''} {cmd.get('text', '')[:40]}")
        else:
            db.update_record("RobotCommand", cmd["id"], {
                "status": "error", "error_message": result["reason"]})
    _robot_wait_started.pop(cmd["id"], None)


# ── Persona ─────────────────────────────────────────────────────────────────

def _debrief_started(session: dict) -> bool:
    """The session's friend debrief has begun (its opener was generated or it moved past queued)."""
    turns = db.list_records("Turn", {"session": session["id"], "phase": "Debrief"}, limit=5)
    return any(t.get("question_text") or t.get("status") not in ("queued", "awaiting_answer") for t in turns)


def _persona_voice(session: dict) -> str:
    """The session persona's voice ('' if none or the lookup fails)."""
    if not session.get("persona"):
        return ""
    try:
        return db.get_record("Persona", session["persona"]).get("furhat_voice") or ""
    except db.RateLimited:
        raise
    except db.LabDBError:
        return ""


def apply_persona(session: dict, robot_connected: bool) -> None:
    """Send the session's Persona face + voice to the robot, once per session.

    Not marked applied while the robot is unreachable, so it is retried on a later poll."""
    if session.get("mode") != "Live" or session["id"] in _personas_applied or not robot_connected:
        return
    if _debrief_started(session) and (config.FRIEND_FACE or config.FRIEND_VOICE):
        # Once the friend appeared the robot never switches back (2026-11-17 spec): after a
        # restart or a robot reconnect, re-send the friend, not the interviewer. With no
        # FRIEND_VOICE the friend speaks in the interviewer's voice (researcher decision).
        voice = config.FRIEND_VOICE or _persona_voice(session)
        result = furhat_client.set_persona(config.FRIEND_FACE, voice, session.get("language"))
        if result["sent"] or result.get("bridge_error"):
            _personas_applied.add(session["id"])
        return
    persona = {}
    if session.get("persona"):
        try:
            persona = db.get_record("Persona", session["persona"])
        except db.RateLimited:
            raise
        except db.LabDBError as e:
            # don't retry every poll; the session just runs with the robot's current persona
            _log(f"Session {session.get('session_code')}: persona lookup failed: {e}")
            _personas_applied.add(session["id"])
            return
    result = furhat_client.set_persona(persona.get("furhat_face"), persona.get("furhat_voice"),
                                       session.get("language"))
    if not result["sent"]:
        _log(f"Session {session.get('session_code')}: persona not applied: {result['reason']}")
    if result["sent"] or result.get("bridge_error"):
        _personas_applied.add(session["id"])  # a bridge refusal (bad voice name) won't fix itself
    if result["sent"]:
        prepare_voice(session)


def prepare_voice(session: dict) -> None:
    """Have the skill synthesize the session's fixed lines now -- the opening script, the interview
    questions in the participant's form, the "didn't hear" line -- so they start at once when said
    (researcher decision 2026-11-19: a Gemini voice takes ~5 s a line). A failure only costs the
    head start, so it never stops the session."""
    try:
        context = speech_context(session)
        turns = db.list_records("Turn", {"session": session["id"]}, sort="order")
    except db.RateLimited:
        raise
    except db.LabDBError as e:
        _log(f"Session {session.get('session_code')}: no voice head start: {e}")
        return
    spoken = {**session, **context}
    texts = [conversation_flow._question_to_say(t, spoken) for t in turns
             if t.get("question_text") and not t.get("generated_by_engine") and t.get("phase") in ("Opening", "Main")]
    texts.append(conversation_flow.NOT_HEARD_LINE)
    result = furhat_client.prepare(texts, language=session.get("language"), gender=context.get("robot_gender"),
                                   listener_gender=context.get("participant_gender"))
    if result["sent"]:
        _log(f"Session {session.get('session_code')}: preparing {len(texts)} lines of speech ahead")


# ── Hebrew gender of the robot's lines ──────────────────────────────────────

_speech_context = {}  # session id -> {"participant_gender", "robot_gender", "participant_name"}

_PARTICIPANT_GENDERS = {"Male": "male", "Female": "female"}


def speech_context(session: dict) -> dict:
    """The participant's gender (Participant.gender) and the robot's (its Persona voice), for
    Hebrew wording (plan decision P2), and the participant's first name for small talk
    (plan decision P12). Looked up once per session; a lookup error is not cached, so the
    next poll tries again."""
    if session["id"] in _speech_context:
        return _speech_context[session["id"]]
    context = {"participant_gender": None, "robot_gender": None, "participant_name": None}
    # A new pilot participant (researcher decision 2026-11-25): the website saves the typed name
    # and gender on the session (the shared GUEST card has neither); they win over the card's.
    session_gender = _PARTICIPANT_GENDERS.get(session.get("participant_gender"))
    session_name = (session.get("participant_name") or "").strip() or None
    try:
        if session_gender or session_name:
            context["participant_gender"], context["participant_name"] = session_gender, session_name
        elif session.get("participant"):
            participant = db.get_record("Participant", session["participant"])
            context["participant_gender"] = _PARTICIPANT_GENDERS.get(participant.get("gender"))
            context["participant_name"] = (participant.get("first_name") or "").strip() or None
        if session.get("persona"):
            voice = db.get_record("Persona", session["persona"]).get("furhat_voice")
            context["robot_gender"] = config.VOICE_GENDERS.get(voice)
    except db.RateLimited:
        raise
    except db.LabDBError as e:
        _log(f"Session {session.get('session_code')}: participant/persona lookup failed: {e}")
        return {"participant_gender": None, "robot_gender": None, "participant_name": None}
    _speech_context[session["id"]] = context
    return context


# ── Live sessions: the robot runs the conversation (conversation_flow.py) ──

def run_live_session(session: dict, robot_connected: bool) -> None:
    """Advance the session's current turn. When it finishes, start the next one right away,
    unless the researcher paused or ended the session meanwhile (plan decision P9).
    The flow reads the Hebrew genders from the session dict (plan decision P2)."""
    session = {**session, **speech_context(session)}
    while True:
        turns = db.list_records("Turn", {"session": session["id"]}, sort="order")
        turn = conversation_flow.current_turn(turns)
        if turn is None or not conversation_flow.advance(turn, session, turns, robot_connected, build_proposal):
            return
        if db.get_record("Session", session["id"]).get("status") != "Running":
            return


# ── Main loop ───────────────────────────────────────────────────────────────

def poll_once(robot_connected: bool) -> bool:
    """One pass over all Running sessions. Returns True if any session is Running."""
    global _robot_was_connected
    sessions = {s["id"]: s for s in db.list_records("Session", {"status": "Running"})}

    if robot_connected and not _robot_was_connected and _personas_applied:
        _log("Robot is back: re-applying session personas")
        _personas_applied.clear()
    _robot_was_connected = robot_connected

    # Persona before any command, so a restarted worker re-applies it before speaking.
    for session in sessions.values():
        apply_persona(session, robot_connected)

    # Robot commands next, in order. Only for Running Live sessions — never replay a closed session's backlog.
    pending = db.list_records("RobotCommand", {"status": "pending"}, sort="sequence")
    for cmd in pending:
        session = sessions.get(cmd.get("session"))
        if session and session.get("mode") == "Live":
            try:
                execute_command(cmd, robot_connected)
            except db.RateLimited:
                raise
            except db.LabDBError as e:
                _log(f"Command {cmd.get('type')}: website error: {e}")

    handlers = {"awaiting_engine": process_turn, "robot_reacting": react_turn}
    for session in sessions.values():
        with llm_client.model_override(model_registry.model_for_session(session)):
            try:
                if session.get("mode") == "Live":
                    run_live_session(session, robot_connected)
                    continue
                turns = db.list_records("Turn", {"session": session["id"]}, sort="order")
                for turn in turns:
                    try:
                        if turn.get("status") in handlers:
                            handlers[turn["status"]](turn, session)
                    except db.RateLimited:
                        raise
                    except db.LabDBError as e:
                        _log(f"Turn {turn.get('order')}: website error: {e}")
            except db.RateLimited:
                raise
            except db.LabDBError as e:
                _log(f"Session {session.get('session_code')}: website error: {e}")
            except Exception as e:  # one broken session must not stop the others or the worker
                _log(f"Session {session.get('session_code')}: {type(e).__name__}: {e}")
    return bool(sessions)


def main() -> None:
    _log(f"Engine worker {WORKER_ID} started (Ctrl+C to stop)")
    start_heartbeat_thread()
    start_stop_thread()
    backoff = 0.0
    while True:
        active = False
        try:
            robot_connected = furhat_client.health_check()
            active = poll_once(robot_connected)
            backoff = 0.0
        except db.RateLimited:
            backoff = min(backoff * 2 or config.WORKER_BACKOFF_START, config.WORKER_BACKOFF_MAX)
            _log(f"The website says too many requests (429) — pausing {backoff:.0f}s")
            time.sleep(backoff)
            continue
        except db.LabDBError as e:
            _log(f"Website unreachable: {e}")
        time.sleep(config.WORKER_POLL_ACTIVE if active else config.WORKER_POLL_IDLE)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        _log("Engine worker stopped")
