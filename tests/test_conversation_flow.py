import pytest

from engine import conversation_flow as flow
from tests.fakes import FakeLabDB, FakeRobot, heard

Q = "ספר/י על עצמך"
Q_SAID = "ספר על עצמך"  # Q as spoken: gender unknown renders the masculine slash form
ACK = {"line": "תודה, אז למדת הנדסה. נמשיך.", "guardrail_flag": False, "guardrail_reason": ""}


@pytest.fixture
def fake(monkeypatch):
    store = FakeLabDB()
    monkeypatch.setattr(flow, "db", store)
    monkeypatch.setattr(flow, "_robot_wait_started", {})
    monkeypatch.setattr(flow, "_heard", {})
    monkeypatch.setattr(flow.small_talk, "generate_line",
                        lambda phase, position, total, expects_answer, history, language="he", *genders:
                        f"{phase} {position}/{total}")
    monkeypatch.setattr(flow.acknowledgement, "acknowledge", lambda q, a, language="he", *genders: dict(ACK))
    monkeypatch.setattr(flow.small_talk, "follow_up", lambda *a, **k: None)
    # the interviewer emotion layer: no LLM, no probe, no trace file (its own tests cover it)
    monkeypatch.setattr(flow.interviewer, "process_answer", lambda *a, **k: {"probe_text": ""})
    monkeypatch.setattr(flow.interviewer, "check_reply", lambda *a, **k: True)
    monkeypatch.setattr(flow.emotion_classifier, "classify_emotion",
                        lambda *a, **k: {"emotion": "HAPPINESS", "intensity": 2, "trigger": ""})
    # the reflection table runs in a background thread with LLM calls: record it instead
    store.reflection_calls = []
    monkeypatch.setattr(flow, "_reflection_table", lambda *a: store.reflection_calls.append(a))
    monkeypatch.setattr(flow.interviewer, "read_trace", lambda session_id: [])
    return store


_REAL_REFLECTION_TABLE = flow._reflection_table


def use_robot(monkeypatch, robot):
    monkeypatch.setattr(flow, "furhat_client", robot)
    return robot


def no_proposal(*args):
    pytest.fail("this turn must not be evaluated")


def run(store, session, turn, robot_connected=True, propose=no_proposal):
    turns = store.list_records("Turn", {"session": session["id"]}, sort="order")
    return flow.advance(store.get_record("Turn", turn["id"]), session, turns, robot_connected, propose)


def live_session(store):
    return store.add("Session", status="Running", mode="Live", language="he")


def test_current_turn_is_first_unfinished_by_order():
    turns = [{"id": "b", "order": 2, "status": "queued"},
             {"id": "a", "order": 1, "status": "done"},
             {"id": "c", "order": 3, "status": "queued"}]
    assert flow.current_turn(turns)["id"] == "b"
    assert flow.current_turn([{"id": "a", "order": 1, "status": "skipped"}]) is None


def test_small_talk_turn_walks_its_statuses(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Opening", generated_by_engine=True,
                 expects_answer=True, status="queued", question_text="")
    fake.add("Turn", session=s["id"], order=2, phase="Opening", generated_by_engine=True,
             expects_answer=True, status="queued", question_text="")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("טוב, אני דנה")]))

    assert run(fake, s, t) is True

    saved = fake.get("Turn", t["id"])
    assert fake.statuses(t["id"]) == ["robot_speaking", "listening", "engine_processing", "done"]
    assert saved["question_text"] == "Opening 1/2"
    assert saved["participant_answer"] == "טוב, אני דנה"
    assert saved["claimed_by"] == flow.WORKER_ID
    assert robot.calls == [("say", "Opening 1/2"), ("listen",)]
    assert robot.backchannels == [True]
    assert robot.speech_gestures == [True]


def opening_turns(store, session, count=2):
    return [store.add("Turn", session=session["id"], order=i, phase="Opening", generated_by_engine=True,
                      expects_answer=True, status="queued", question_text="") for i in range(1, count + 1)]


def test_small_talk_follow_up_continues_the_conversation(fake, monkeypatch):
    s = live_session(fake)
    t, _ = opening_turns(fake, s)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("אפיתי לחם"), heard("יומיים בערך")]))
    lines = ["מחמצת? כמה זמן זה לוקח?", None]
    seen = []
    monkeypatch.setattr(flow.small_talk, "follow_up",
                        lambda phase, history, *a, **k: seen.append(history) or lines.pop(0))

    assert run(fake, s, t) is True

    saved = fake.get("Turn", t["id"])
    assert fake.statuses(t["id"]) == ["robot_speaking", "listening", "engine_processing",
                                       "robot_speaking", "listening", "engine_processing", "done"]
    assert robot.calls == [("say", "Opening 1/2"), ("listen",), ("say", "מחמצת? כמה זמן זה לוקח?"), ("listen",)]
    assert saved["small_talk_log"] == [
        {"speaker": "robot", "text": "Opening 1/2"}, {"speaker": "participant", "text": "אפיתי לחם"},
        {"speaker": "robot", "text": "מחמצת? כמה זמן זה לוקח?"}, {"speaker": "participant", "text": "יומיים בערך"}]
    assert saved["question_text"] == "Opening 1/2" and saved["participant_answer"] == "יומיים בערך"
    assert seen[0][-1] == {"speaker": "participant", "text": "אפיתי לחם"}


def test_small_talk_follow_ups_are_capped(fake, monkeypatch):
    monkeypatch.setattr(flow.config, "SMALL_TALK_MAX_FOLLOW_UPS", 1)
    s = live_session(fake)
    t, _ = opening_turns(fake, s)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("א"), heard("ב")]))
    calls = []
    monkeypatch.setattr(flow.small_talk, "follow_up", lambda *a, **k: calls.append(1) or "ועוד שאלה?")

    run(fake, s, t)

    assert len(calls) == 1
    assert robot.said() == ["Opening 1/2", "ועוד שאלה?"]
    assert fake.get("Turn", t["id"])["status"] == "done"


def test_ready_to_start_turn_has_no_follow_ups(fake, monkeypatch):
    s = live_session(fake)
    _, last = opening_turns(fake, s)
    use_robot(monkeypatch, FakeRobot(heard=[heard("כן, מוכנה")]))
    monkeypatch.setattr(flow.small_talk, "follow_up", lambda *a, **k: pytest.fail("no follow-up before questions"))

    run(fake, s, last)
    assert fake.get("Turn", last["id"])["status"] == "done"


def test_silence_after_a_follow_up_ends_the_turn_not_skips(fake, monkeypatch):
    s = live_session(fake)
    t, _ = opening_turns(fake, s)
    use_robot(monkeypatch, FakeRobot(heard=[heard("אפיתי לחם")]))
    monkeypatch.setattr(flow.small_talk, "follow_up", lambda *a, **k: "איזה לחם?")

    run(fake, s, t)

    saved = fake.get("Turn", t["id"])
    assert saved["status"] == "done" and not saved.get("skipped")


def test_history_uses_the_small_talk_log():
    turns = [{"id": "a", "order": 1, "status": "done", "question_text": "היי", "participant_answer": "ב",
              "small_talk_log": [{"speaker": "robot", "text": "היי"}, {"speaker": "participant", "text": "א"},
                                 {"speaker": "robot", "text": "באמת?"}, {"speaker": "participant", "text": "ב"}]},
             {"id": "b", "order": 2, "status": "queued"}]
    assert [h["text"] for h in flow.dialogue_history(turns, turns[1])] == ["היי", "א", "באמת?", "ב"]


def test_goodbye_turn_does_not_listen(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Closing", generated_by_engine=True,
                 expects_answer=False, status="queued", question_text="")
    robot = use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, t) is True

    assert fake.statuses(t["id"]) == ["robot_speaking", "done"]
    assert robot.calls == [("say", "Closing 1/1")]


def test_main_turn_says_question_then_content_only_ack(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Background",
                 question_text=Q, status="queued")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("למדתי הנדסה")]))

    assert run(fake, s, t) is True

    saved = fake.get("Turn", t["id"])
    assert fake.statuses(t["id"]) == ["robot_speaking", "listening", "engine_processing",
                                       "robot_speaking", "done"]
    assert robot.said() == [Q_SAID, ACK["line"]]
    assert saved["robot_line"] == ACK["line"]
    assert saved["guardrail_flag"] is False
    assert saved["engine_model"]


def test_question_slash_forms_follow_participant_gender(fake, monkeypatch):
    s = fake.add("Session", status="Running", mode="Live", language="he", participant_gender="female")
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Skills",
                 question_text="ספר/י על עצמך", status="queued")
    robot = use_robot(monkeypatch, FakeRobot())

    run(fake, s, t)

    assert robot.said() == ["ספרי על עצמך", "ספרי על עצמך"]  # asked, then repeated after silence
    assert fake.get("Turn", t["id"])["question_text"] == "ספר/י על עצמך"  # the website keeps the bank text


def test_awaiting_answer_is_treated_as_queued(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Skills",
                 question_text=Q, status="awaiting_answer")
    use_robot(monkeypatch, FakeRobot(heard=[heard("כן")]))

    assert run(fake, s, t) is True
    assert fake.get("Turn", t["id"])["status"] == "done"


def test_silence_repeats_question_once_then_skips(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Skills",
                 question_text=Q, status="queued")
    robot = use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, t) is True

    saved = fake.get("Turn", t["id"])
    assert robot.calls == [("say", Q_SAID), ("listen",), ("say", Q_SAID), ("listen",)]
    assert saved["status"] == "skipped" and saved["skip_reason"] == "no_answer"
    assert saved["skipped"] is True


def test_unrecognized_speech_asks_to_repeat_once_then_skips(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Skills",
                 question_text=Q, status="queued")
    robot = use_robot(monkeypatch, FakeRobot(heard=[{"status": "failed", "text": ""},
                                                    {"status": "ok", "text": "  "}]))

    assert run(fake, s, t) is True

    assert robot.said() == [Q_SAID, flow.NOT_HEARD_LINE]
    assert fake.get("Turn", t["id"])["skip_reason"] == "no_recognition"


def test_answer_after_repeated_question_is_kept(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Skills",
                 question_text=Q, status="queued")
    use_robot(monkeypatch, FakeRobot(heard=[{"status": "no_speech", "text": ""}, heard("אני מדויקת")]))

    assert run(fake, s, t) is True
    assert fake.get("Turn", t["id"])["participant_answer"] == "אני מדויקת"


def test_robot_down_waits_then_sets_engine_error(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", question_text=Q, status="queued")
    robot = use_robot(monkeypatch, FakeRobot())
    clock = [100.0]
    monkeypatch.setattr(flow.time, "monotonic", lambda: clock[0])

    assert run(fake, s, t, robot_connected=False) is False
    assert not fake.get("Turn", t["id"]).get("engine_error")

    clock[0] += flow.config.ROBOT_WAIT_SECONDS + 1
    assert run(fake, s, t, robot_connected=False) is False

    saved = fake.get("Turn", t["id"])
    assert saved["engine_error"] == "robot disconnected"
    assert saved["status"] == "queued"
    assert robot.calls == []


def test_robot_drops_mid_step_sets_engine_error(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", question_text=Q, status="queued")
    use_robot(monkeypatch, FakeRobot(connected=False))

    assert run(fake, s, t, robot_connected=True) is False
    assert fake.get("Turn", t["id"])["engine_error"] == "robot disconnected"


def test_listen_failure_with_robot_gone_sets_engine_error(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", question_text=Q, status="listening")
    robot = use_robot(monkeypatch, FakeRobot(connected=False))

    assert run(fake, s, t) is False
    assert robot.calls == [("listen",)]
    assert fake.get("Turn", t["id"])["engine_error"] == "robot disconnected"


def test_turn_with_engine_error_waits_for_retry(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", question_text=Q,
                 status="listening", engine_error="robot disconnected")
    robot = use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, t) is False
    assert robot.calls == []


def test_resume_from_listening_listens_without_asking_again(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Skills",
                 question_text=Q, status="listening")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("עניתי")]))

    assert run(fake, s, t) is True
    assert robot.calls[0] == ("listen",)


def test_resume_from_robot_speaking_after_crash(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Opening", generated_by_engine=True,
                 expects_answer=True, status="robot_speaking", question_text="")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("היי")]))

    assert run(fake, s, t) is True
    assert robot.said() == ["Opening 1/1"]


def test_lost_claim_does_nothing(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", question_text=Q, status="queued")
    robot = use_robot(monkeypatch, FakeRobot())
    monkeypatch.setattr(fake, "claim", lambda *a: False)

    assert run(fake, s, t) is False
    assert robot.calls == []


def test_website_error_mid_step_propagates(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", question_text=Q, status="queued")
    use_robot(monkeypatch, FakeRobot())

    def broken(*a):
        raise fake.LabDBError("unknown status value")

    monkeypatch.setattr(fake, "update_record", broken)

    with pytest.raises(fake.LabDBError):
        run(fake, s, t)


def test_small_talk_gets_position_and_history(fake, monkeypatch):
    s = live_session(fake)
    fake.add("Turn", session=s["id"], order=1, phase="Opening", generated_by_engine=True,
             status="done", question_text="היי, מה שלומך?", participant_answer="טוב")
    t = fake.add("Turn", session=s["id"], order=2, phase="Opening", generated_by_engine=True,
                 expects_answer=True, status="queued", question_text="")
    seen = {}
    monkeypatch.setattr(flow.small_talk, "generate_line",
                        lambda phase, position, total, expects_answer, history, language="he", *genders:
                        seen.update(args=(phase, position, total, expects_answer), history=history) or "נחמד")
    use_robot(monkeypatch, FakeRobot(heard=[heard("כן")]))

    run(fake, s, t)

    assert seen["args"] == ("Opening", 2, 2, True)
    assert seen["history"] == [{"speaker": "robot", "text": "היי, מה שלומך?"},
                               {"speaker": "participant", "text": "טוב"}]


def test_dialogue_history_keeps_order_and_skips_empty_lines():
    turns = [
        {"order": 1, "status": "done", "question_text": "היי", "participant_answer": "שלום"},
        {"order": 2, "status": "done", "question_text": "Q2", "participant_answer": "A2", "robot_line": "R2",
         "participant_pe_answer": "PE2", "final_feedback": "FB2"},
        {"order": 3, "status": "skipped", "question_text": "Q3"},
        {"order": 4, "status": "queued", "question_text": ""},
    ]
    lines = flow.dialogue_history(turns, turns[3])
    assert [(l["speaker"], l["text"]) for l in lines] == [
        ("robot", "היי"), ("participant", "שלום"),
        ("robot", "Q2"), ("participant", "A2"), ("robot", "R2"),
        ("robot", flow.PE_QUESTION), ("participant", "PE2"), ("robot", "FB2"),
        ("robot", "Q3"),
    ]


PROPOSAL = {"target_emotion": "HAPPINESS", "intensity": 2, "proposed_reply": "איזה יופי",
            "evaluation_category": "GOOD", "pe_answer_why": "הצלחתי בפרויקט"}


def pbdi_turn(store, session, **fields):
    return store.add("Turn", session=session["id"], order=1, phase="Main", category=flow.PBDI_CATEGORY,
                     question_text="ספר/י על הצלחה", **fields)


def test_pbdi_answer_stops_for_approval(fake, monkeypatch):
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="queued")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("הצלחתי בפרויקט")]))
    calls = []

    assert run(fake, s, t, propose=lambda q, a, mode, **k: calls.append((q, a, mode)) or dict(PROPOSAL)) is False

    saved = fake.get("Turn", t["id"])
    assert fake.statuses(t["id"]) == ["robot_speaking", "listening", "engine_processing", "awaiting_approval"]
    assert calls == [("ספר/י על הצלחה", "הצלחתי בפרויקט", "Live")]
    assert saved["target_emotion"] == "HAPPINESS" and saved["engine_model"]
    assert robot.said() == ["ספר על הצלחה"]  # no acknowledgement for PBDI; spoken form is rendered


def test_pbdi_passes_the_last_two_emotions_shown(fake, monkeypatch):
    s = live_session(fake)
    fake.add("Turn", session=s["id"], order=1, phase="Main", status="done", target_emotion="HAPPINESS")
    fake.add("Turn", session=s["id"], order=2, phase="Main", status="done", target_emotion="CALM")
    fake.add("Turn", session=s["id"], order=3, phase="Main", status="skipped", target_emotion="FEAR")
    t = fake.add("Turn", session=s["id"], order=4, phase="Main", category=flow.PBDI_CATEGORY,
                 question_text="שאלה", status="engine_processing", participant_answer="תשובה")
    use_robot(monkeypatch, FakeRobot())
    seen = {}

    run(fake, s, t, propose=lambda q, a, mode, used_emotions=(), **k: seen.update(used=used_emotions, **k) or dict(PROPOSAL))

    assert seen["used"] == ["CALM", "FEAR"]
    assert seen["language"] == "he" and "robot_gender" in seen  # the reply is written in the robot's gender


def test_pbdi_classifier_runs_at_the_same_time_as_the_appraisal(fake, monkeypatch):
    """Researcher decision 2026-11-25: the emotion classifier starts together with the appraisal."""
    import threading
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="engine_processing", participant_answer="תשובה")
    use_robot(monkeypatch, FakeRobot())
    classifier_started = threading.Event()
    seen = {}

    def classify(q, a, shown):
        classifier_started.set()
        return {"emotion": "SURPRISE", "intensity": 3, "trigger": "x"}

    def appraise(*a, **k):  # waits for the classifier: only possible if both run at once
        seen["overlapped"] = classifier_started.wait(timeout=2)
        return {"probe_text": ""}

    monkeypatch.setattr(flow.emotion_classifier, "classify_emotion", classify)
    monkeypatch.setattr(flow.interviewer, "process_answer", appraise)

    run(fake, s, t, propose=lambda q, a, mode, **k: seen.update(k) or dict(PROPOSAL))

    assert seen["overlapped"] is True
    assert seen["reaction"] == {"emotion": "SURPRISE", "intensity": 3, "trigger": "x"}  # handed to the proposal


def test_pbdi_probe_drops_the_early_pick_and_classifies_the_joined_answer(fake, monkeypatch):
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="engine_processing", participant_answer="היה ויכוח")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("חילקתי את העבודה")]))
    classified, proposed = [], []
    monkeypatch.setattr(flow.emotion_classifier, "classify_emotion",
                        lambda q, a, shown: classified.append(a) or {"emotion": "HAPPINESS", "intensity": 2, "trigger": ""})
    probes = [{"probe_text": "ומה עשית?", "probe": "action"}, {"probe_text": ""}]
    monkeypatch.setattr(flow.interviewer, "process_answer", lambda *a, **k: probes.pop(0))

    run(fake, s, t, propose=lambda q, a, mode, **k: proposed.append(a) or dict(PROPOSAL))

    assert robot.said() == ["ומה עשית?"]
    assert classified == ["היה ויכוח", "היה ויכוח חילקתי את העבודה"]  # the first pick was not used
    assert proposed == ["היה ויכוח חילקתי את העבודה"]


def test_non_pbdi_answer_never_starts_the_classifier(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", category="Motivation",
                 question_text="למה אצלנו?", status="engine_processing", participant_answer="כי")
    use_robot(monkeypatch, FakeRobot())
    monkeypatch.setattr(flow.emotion_classifier, "classify_emotion",
                        lambda *a: pytest.fail("no classifier on a non-PBDI answer"))
    run(fake, s, t)
    assert fake.get("Turn", t["id"])["robot_line"] == ACK["line"]


def test_pbdi_llm_failure_retries_once_then_engine_error(fake, monkeypatch):
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="engine_processing", participant_answer="תשובה")
    use_robot(monkeypatch, FakeRobot())
    calls = []

    def boom(q, a, mode, **k):
        calls.append(1)
        raise TimeoutError("LLM down")

    assert run(fake, s, t, propose=boom) is False

    saved = fake.get("Turn", t["id"])
    assert len(calls) == 2
    assert "LLM down" in saved["engine_error"]
    assert saved["status"] == "engine_processing"


def test_pbdi_llm_failure_once_then_success(fake, monkeypatch):
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="engine_processing", participant_answer="תשובה")
    use_robot(monkeypatch, FakeRobot())
    replies = [TimeoutError("blip"), dict(PROPOSAL)]

    def flaky(q, a, mode, **k):
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    run(fake, s, t, propose=flaky)
    assert fake.get("Turn", t["id"])["status"] == "awaiting_approval"


def test_approved_reaction_then_done(fake, monkeypatch):
    """2026-11-19 spec: no PE question after the reaction; the turn ends and the next one starts."""
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="robot_reacting", participant_answer="תשובה", final_reply="איזה יופי!",
                  target_emotion="HAPPINESS", intensity=2)
    robot = use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, t) is True

    saved = fake.get("Turn", t["id"])
    assert robot.calls == [("react", "HAPPINESS", 2, "איזה יופי!")]
    assert fake.statuses(t["id"]) == ["done"]
    assert saved["robot_line"] == "איזה יופי!"
    assert not saved.get("participant_pe_answer")
    [cmd] = fake.list_records("RobotCommand", {"turn": t["id"]})
    assert cmd["status"] == "done" and cmd["emotion"] == "HAPPINESS" and cmd["text"] == "איזה יופי!"




def test_reaction_fails_when_robot_drops(fake, monkeypatch):
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="robot_reacting", final_reply="יופי", target_emotion="FEAR", intensity=3)
    use_robot(monkeypatch, FakeRobot(connected=False))

    assert run(fake, s, t) is False

    saved = fake.get("Turn", t["id"])
    assert saved["engine_error"] == "robot disconnected" and saved["status"] == "robot_reacting"
    assert fake.list_records("RobotCommand", {"turn": t["id"]})[0]["status"] == "error"






def test_waiting_for_approval_does_nothing(fake, monkeypatch):
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="awaiting_feedback")
    robot = use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, t) is False
    assert robot.calls == []


def test_retry_after_a_played_reaction_does_not_repeat_it(fake, monkeypatch):
    """The reaction played but the turn wasn't closed (e.g. a failed save): a Retry just closes it (P5)."""
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="robot_reacting", participant_answer="תשובה", final_reply="איזה יופי!",
                  target_emotion="HAPPINESS", intensity=2)
    fake.add("RobotCommand", session=s["id"], turn=t["id"], type="say_with_gesture", text="איזה יופי!",
             status="done")
    robot = use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, t) is True

    assert robot.calls == []
    saved = fake.get("Turn", t["id"])
    assert saved["status"] == "done" and saved["robot_line"] == "איזה יופי!"


def test_done_say_command_does_not_suppress_the_reaction(fake, monkeypatch):
    s = live_session(fake)
    t = pbdi_turn(fake, s, status="robot_reacting", participant_answer="תשובה", final_reply="איזה יופי!",
                  target_emotion="HAPPINESS", intensity=2)
    fake.add("RobotCommand", session=s["id"], turn=t["id"], type="say", text="קריאה", status="done")
    robot = use_robot(monkeypatch, FakeRobot())

    run(fake, s, t)

    assert robot.calls[0] == ("react", "HAPPINESS", 2, "איזה יופי!")


def _fail_next_update(monkeypatch, store, field):
    """update_record raises LabDBError once for a write that sets `field`."""
    real = store.update_record
    state = {"failed": False}

    def flaky(entity, record_id, fields):
        if field in fields and not state["failed"]:
            state["failed"] = True
            raise store.LabDBError("boom")
        return real(entity, record_id, fields)

    monkeypatch.setattr(store, "update_record", flaky)


def test_answer_survives_a_failed_save_and_is_not_asked_again(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Opening", generated_by_engine=True,
                 expects_answer=True, status="listening", question_text="שלום")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("אני דנה")]))
    _fail_next_update(monkeypatch, fake, "participant_answer")

    with pytest.raises(fake.LabDBError):
        run(fake, s, t)
    assert run(fake, s, t) is True

    assert fake.get("Turn", t["id"])["participant_answer"] == "אני דנה"
    assert robot.calls.count(("listen",)) == 1
    assert flow._heard == {}




def test_unexpected_status_sets_engine_error(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, status="awaiting_pe", question_text="Q")
    use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, t) is False

    assert fake.get("Turn", t["id"])["engine_error"] == "unexpected status: awaiting_pe"


# ── Scripted opening (2026-11-17 spec): generated bridge + fixed question ──────
SCRIPT_1 = "שלום, נעים מאוד. מה שלומך?"
SCRIPT_2 = "תוכל/י לספר לי בכמה מילים על עצמך?"
SCRIPT_2_SAID = "תוכל לספר לי בכמה מילים על עצמך?"  # gender unknown -> masculine form


def scripted_openings(store, session, texts=(SCRIPT_1, SCRIPT_2)):
    return [store.add("Turn", session=session["id"], order=i, phase="Opening", generated_by_engine=False,
                      question=f"o{i}", expects_answer=True, status="queued", question_text=text)
            for i, text in enumerate(texts, start=1)]


def test_scripted_opening_first_turn_says_question_only(fake, monkeypatch):
    s = live_session(fake)
    t, _ = scripted_openings(fake, s)
    monkeypatch.setattr(flow.small_talk, "bridge", lambda *a, **k: pytest.fail("no bridge on the first line"))
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("טוב, תודה")]))
    run(fake, s, t)
    assert robot.calls[0] == ("say", SCRIPT_1)


def test_scripted_opening_later_turn_says_bridge_then_question(fake, monkeypatch):
    s = live_session(fake)
    first, second = scripted_openings(fake, s)
    fake.update_record("Turn", first["id"], {"status": "done", "participant_answer": "היו פקקים"})
    monkeypatch.setattr(flow.small_talk, "bridge", lambda *a, **k: "פקקים זה מתיש.")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("אני מהנדסת")]))
    run(fake, s, second)
    line = "פקקים זה מתיש. " + SCRIPT_2_SAID
    assert robot.calls[0] == ("say", line)
    assert fake.get("Turn", second["id"])["small_talk_log"][0] == {"speaker": "robot", "text": line}


def test_scripted_opening_bridge_failure_says_question_only(fake, monkeypatch):
    s = live_session(fake)
    first, second = scripted_openings(fake, s)
    fake.update_record("Turn", first["id"], {"status": "done", "participant_answer": "היו פקקים"})
    monkeypatch.setattr(flow.small_talk, "bridge", lambda *a, **k: None)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("אני מהנדסת")]))
    run(fake, s, second)
    assert robot.calls[0] == ("say", SCRIPT_2_SAID)


def test_scripted_opening_rerun_reuses_spoken_line(fake, monkeypatch):
    s = live_session(fake)
    first, second = scripted_openings(fake, s)
    fake.update_record("Turn", first["id"], {"status": "done", "participant_answer": "היו פקקים"})
    spoken = "שמחה שהגעת. " + SCRIPT_2_SAID
    fake.update_record("Turn", second["id"], {"status": "robot_speaking", "claimed_by": flow.WORKER_ID,
                                              "small_talk_log": [{"speaker": "robot", "text": spoken}]})
    monkeypatch.setattr(flow.small_talk, "bridge", lambda *a, **k: pytest.fail("must reuse the spoken line"))
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("אני מהנדסת")]))
    run(fake, s, second)
    assert robot.calls[0] == ("say", spoken)


def test_scripted_opening_answer_goes_to_small_talk_not_ack(fake, monkeypatch):
    s = live_session(fake)
    (t,) = scripted_openings(fake, s, texts=(SCRIPT_1,))  # also the last opening turn
    monkeypatch.setattr(flow.acknowledgement, "acknowledge", lambda *a, **k: pytest.fail("no acknowledgement"))
    asked = []
    monkeypatch.setattr(flow.small_talk, "follow_up", lambda *a, **k: asked.append(1) or None)
    use_robot(monkeypatch, FakeRobot(heard=[heard("טוב, תודה")]))
    run(fake, s, t)
    assert asked == [1]
    saved = fake.get("Turn", t["id"])
    assert saved["status"] == "done"
    assert saved["small_talk_log"][-1] == {"speaker": "participant", "text": "טוב, תודה"}


# ── The interviewer's thoughts on Opening answers (researcher decision 2026-11-29) ──
def test_a_scripted_opening_answer_gets_the_interviewers_thoughts(fake, monkeypatch):
    s = live_session(fake)
    first, second = scripted_openings(fake, s)
    fake.update_record("Turn", first["id"], {"status": "done", "participant_answer": "טוב"})
    fake.update_record("Turn", second["id"], {"status": "listening",
                                              "small_talk_log": [{"speaker": "robot", "text": SCRIPT_2_SAID}]})
    seen = []
    monkeypatch.setattr(flow.interviewer, "process_answer",
                        lambda session, turn, question, convo, asked, **k: seen.append((question, convo[-1]["text"]))
                        or {"probe_text": ""})
    monkeypatch.setattr(flow.interviewer, "read_trace", lambda session_id: [{"turn_id": second["id"], "state": {}}])
    use_robot(monkeypatch, FakeRobot(heard=[heard("אני מהנדסת")]))
    run(fake, s, second)
    run(fake, s, second)
    saved = fake.get("Turn", second["id"])
    assert seen == [(SCRIPT_2, "אני מהנדסת")]
    assert saved["status"] == "done"
    assert saved["emotion_process"] == {"interviewer": [{"state": {}}]}
    assert saved["small_talk_log"][-1] == {"speaker": "participant", "text": "אני מהנדסת"}


@pytest.mark.parametrize("greeting", ["שלום, נעים מאוד. מה שלומך? איך הייתה הדרך לכאן?", "היי, מה קורה?"])
def test_small_talk_greetings_get_no_thoughts(fake, monkeypatch, greeting):
    s = live_session(fake)
    (t,) = scripted_openings(fake, s, texts=(greeting,))
    monkeypatch.setattr(flow.interviewer, "process_answer", lambda *a, **k: pytest.fail("no thoughts on small talk"))
    use_robot(monkeypatch, FakeRobot(heard=[heard("טוב, תודה")]))
    run(fake, s, t)
    run(fake, s, t)
    assert fake.get("Turn", t["id"])["status"] == "done"


def test_an_opening_answer_missing_content_gets_a_probe_then_small_talk(fake, monkeypatch):
    s = live_session(fake)
    (t,) = scripted_openings(fake, s, texts=(SCRIPT_2,))
    probes = iter([{"probe_text": "תוכל לספר לי על פעם אחת ספציפית?", "probe": "example"}, {"probe_text": ""}])
    asked_seen = []
    monkeypatch.setattr(flow.interviewer, "process_answer",
                        lambda session, turn, question, convo, asked, **k: asked_seen.append(list(asked))
                        or next(probes))
    follow_ups = []
    monkeypatch.setattr(flow.small_talk, "follow_up", lambda *a, **k: follow_ups.append(1) or None)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("אני אחראית"), heard("פעם סיימתי פרויקט לבד")]))
    for _ in range(6):
        if fake.get("Turn", t["id"])["status"] == "done":
            break
        run(fake, s, t)
    saved = fake.get("Turn", t["id"])
    assert robot.said() == [SCRIPT_2_SAID, "תוכל לספר לי על פעם אחת ספציפית?"]
    assert asked_seen == [[], ["example"]]
    assert follow_ups == [1]  # back to the opening's small talk after the probe
    assert saved["status"] == "done"
    assert [line.get("probe") for line in saved["small_talk_log"]] == [None, None, "example", None]


def test_closing_and_generated_opening_answers_get_no_thoughts(fake, monkeypatch):
    s = live_session(fake)
    monkeypatch.setattr(flow.interviewer, "process_answer", lambda *a, **k: pytest.fail("no thoughts here"))
    closing = fake.add("Turn", session=s["id"], order=9, phase="Closing", generated_by_engine=True,
                       status="engine_processing", question_text="יש לך שאלות אליי?", participant_answer="לא")
    opening = fake.add("Turn", session=s["id"], order=1, phase="Opening", generated_by_engine=True,
                       status="engine_processing", question_text="את מוכנה להתחיל?", participant_answer="כן")
    use_robot(monkeypatch, FakeRobot())
    for t in (closing, opening):
        run(fake, s, t)
        assert fake.get("Turn", t["id"])["status"] == "done"


def test_unscripted_opening_unchanged(fake, monkeypatch):
    s = live_session(fake)
    t, _ = opening_turns(fake, s)
    monkeypatch.setattr(flow.small_talk, "bridge", lambda *a, **k: pytest.fail("no bridge for generated lines"))
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("טוב")]))
    run(fake, s, t)
    assert robot.calls[0] == ("say", "Opening 1/2")







# ── Friend debrief (2026-11-17 spec) ─────────────────────────────────────────
def debrief_turn(store, session, order=20):
    return store.add("Turn", session=session["id"], order=order, phase="Debrief", generated_by_engine=True,
                     expects_answer=True, status="queued", question_text="")


@pytest.fixture
def friend(monkeypatch):
    monkeypatch.setattr(flow.config, "FRIEND_FACE", "FriendFace")
    monkeypatch.setattr(flow.config, "FRIEND_VOICE", "he-IL-Chirp3-HD-Aoede")
    monkeypatch.setattr(flow.debrief, "opener", lambda *a, **k: "היי! איך היה הראיון?")
    monkeypatch.setattr(flow.debrief, "goodbye", lambda *a, **k: "יאללה, נתראה!")
    monkeypatch.setattr(flow.debrief, "summary", lambda *a, **k: "סיכום.")
    monkeypatch.setattr(flow.debrief, "moment_question", lambda question, *a, **k: f"רגע: {question}")
    monkeypatch.setattr(flow.debrief, "reveal", lambda moments, *a, **k: "חשיפה: " + ",".join(m["emotion"] for m in moments))
    monkeypatch.setattr(flow.debrief, "extract_moments", lambda story, turns: [{"turn_order": 3}])


def test_debrief_switches_to_friend_then_asks(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: None)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("היה בסדר")]))
    run(fake, s, t)
    assert robot.calls[0] == ("persona", "FriendFace", "he-IL-Chirp3-HD-Aoede")
    assert robot.calls[1] == ("say", "היי! איך היה הראיון?")


def test_debrief_without_friend_config_still_runs(fake, monkeypatch, friend):
    monkeypatch.setattr(flow.config, "FRIEND_FACE", "")
    monkeypatch.setattr(flow.config, "FRIEND_VOICE", "")
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: None)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("היה בסדר")]))
    run(fake, s, t)
    assert not [c for c in robot.calls if c[0] == "persona"]
    assert robot.calls[0] == ("say", "היי! איך היה הראיון?")
    assert fake.get("Turn", t["id"])["status"] == "done"


def test_debrief_follow_ups_capped_at_two(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: "ומה קרה אז?")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("סיפרתי על הפרויקט"), heard("הוא שאל עוד"),
                                                   heard("ואז נגמר")]))
    for _ in range(4):
        if fake.get("Turn", t["id"])["status"] == "done":
            break
        run(fake, s, t)
    saved = fake.get("Turn", t["id"])
    assert robot.said().count("ומה קרה אז?") == 2
    assert robot.said()[-1] == "יאללה, נתראה!"
    assert saved["debrief_moments"] == [{"turn_order": 3}]
    assert saved["status"] == "done"


def test_debrief_silence_skips_without_extraction(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "extract_moments", lambda *a: pytest.fail("nothing to extract"))
    use_robot(monkeypatch, FakeRobot(heard=[]))
    run(fake, s, t)
    saved = fake.get("Turn", t["id"])
    assert saved["status"] == "skipped" and saved["skip_reason"] == "no_answer"


def test_debrief_silence_after_follow_up_still_closes_and_extracts(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: "ומה קרה אז?")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("סיפרתי על הפרויקט")]))  # then silence
    for _ in range(4):
        if fake.get("Turn", t["id"])["status"] in ("done", "skipped"):
            break
        run(fake, s, t)
    saved = fake.get("Turn", t["id"])
    assert saved["status"] == "done" and saved["debrief_moments"] == [{"turn_order": 3}]
    assert robot.said()[-1] == "יאללה, נתראה!"


def test_debrief_retry_after_failed_extraction_does_not_replay(fake, monkeypatch, friend):
    """Final review #1: goodbye said, extraction fails twice -> engine_error; the researcher's
    Retry must only re-run the extraction: no second goodbye, no new follow-up, no duplicate answer."""
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: None)

    def boom(story, turns):
        raise TimeoutError("LLM down")

    monkeypatch.setattr(flow.debrief, "extract_moments", boom)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("סיפרתי על הפרויקט")]))
    run(fake, s, t)
    assert "LLM down" in fake.get("Turn", t["id"])["engine_error"]
    log_before = fake.get("Turn", t["id"])["small_talk_log"]

    fake.update_record("Turn", t["id"], {"engine_error": ""})  # the researcher's Retry
    stories = []
    monkeypatch.setattr(flow.debrief, "extract_moments", lambda story, turns: stories.append(story) or [])
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: pytest.fail("no new question after the goodbye"))
    run(fake, s, t)
    saved = fake.get("Turn", t["id"])
    assert robot.said().count("סיכום.") == 1 and robot.said().count("יאללה, נתראה!") == 1
    assert saved["small_talk_log"][:len(log_before)] == log_before
    assert stories == [log_before] and saved["status"] == "done"


def test_debrief_retry_after_silence_close_does_not_listen_again(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: "ומה קרה אז?")

    def boom(story, turns):
        raise TimeoutError("LLM down")

    monkeypatch.setattr(flow.debrief, "extract_moments", boom)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("סיפרתי על הפרויקט")]))  # then silence
    for _ in range(4):
        if fake.get("Turn", t["id"]).get("engine_error"):
            break
        run(fake, s, t)
    fake.update_record("Turn", t["id"], {"engine_error": ""})
    listens = len([c for c in robot.calls if c[0] == "listen"])
    monkeypatch.setattr(flow.debrief, "extract_moments", lambda story, turns: [])
    run(fake, s, t)
    assert len([c for c in robot.calls if c[0] == "listen"]) == listens  # no new listen
    assert robot.said().count("סיכום.") == 1 and robot.said().count("יאללה, נתראה!") == 1
    assert fake.get("Turn", t["id"])["status"] == "done"


def test_friend_keeps_the_interviewers_voice_and_gender(fake, monkeypatch, friend):
    """Researcher decision 2026-11-17: the friend has its own face but the interviewer's voice
    (FRIEND_VOICE empty) -- so it also speaks in the interviewer's grammatical gender."""
    monkeypatch.setattr(flow.config, "FRIEND_VOICE", "")
    s = {**live_session(fake), "robot_gender": "female"}  # speech context, as engine_worker adds it
    t = debrief_turn(fake, s)
    seen = {}
    monkeypatch.setattr(flow.debrief, "opener",
                        lambda language, pg, friend_gender, **k: seen.update(g=friend_gender) or "היי!")
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: None)
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("היה בסדר")]))
    run(fake, s, t)
    assert robot.calls[0] == ("persona", "FriendFace", "")
    assert seen["g"] == "female"


def test_emotions_shown_passes_whatever_exists_when_fewer_than_two():
    earlier = {"order": 1, "target_emotion": "CALM"}
    no_emotion = {"order": 2}  # small talk / acknowledgement turn: no emotion
    now_turn = {"order": 3}
    assert flow._emotions_shown([earlier, no_emotion, now_turn], now_turn) == ["CALM"]
    assert flow._emotions_shown([now_turn], now_turn) == []


def test_the_robot_speaks_with_both_genders(monkeypatch):
    seen = {}
    monkeypatch.setattr(flow.furhat_client, "say", lambda text, **k: seen.update(k) or {"sent": True})
    flow._say("מה שלומך?", {"language": "he", "robot_gender": "female", "participant_gender": "male"})
    assert seen["gender"] == "female" and seen["listener_gender"] == "male"



def test_no_per_turn_pe_status_is_handled():
    """2026-11-19 spec (Q4): pe_listening is gone; robot_feedback stays for the debrief's reveal."""
    assert "pe_listening" not in flow._HANDLERS



# ── The reflection phase (2026-11-19 spec) ───────────────────────────────────
SILENCE = {"status": "no_speech", "text": ""}


def reacted_turn(store, session, order, emotion, question):
    return store.add("Turn", session=session["id"], order=order, phase="Main", status="done",
                     category=flow.PBDI_CATEGORY, question_text=question, participant_answer=f"תשובה {order}",
                     target_emotion=emotion, intensity=2, emotion_trigger=f"cause {order}")


def run_until(store, session, turn, statuses=("done", "skipped", "awaiting_feedback"), max_runs=10):
    for _ in range(max_runs):
        if store.get("Turn", turn["id"])["status"] in statuses or store.get("Turn", turn["id"]).get("engine_error"):
            return
        run(store, session, turn)


def test_reflection_goes_through_every_reaction_in_order_then_waits_for_the_reveal(fake, monkeypatch, friend):
    s = live_session(fake)
    reacted_turn(fake, s, 8, "HAPPINESS", "שאלה ב")
    reacted_turn(fake, s, 5, "SURPRISE", "שאלה א")
    fake.add("Turn", session=s["id"], order=6, phase="Main", status="done", question_text="בלי תגובה")
    t = debrief_turn(fake, s)
    stories = []
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: None)
    monkeypatch.setattr(flow.debrief, "extract_moments", lambda story, turns: stories.append(story) or [{"turn_order": 5}])
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("היה בסדר"), heard("הוא הופתע"), heard("הוא שמח")]))

    run_until(fake, s, t)

    saved = fake.get("Turn", t["id"])
    assert robot.said() == ["היי! איך היה הראיון?", "רגע: שאלה א", "רגע: שאלה ב", "סיכום."]
    assert saved["status"] == "awaiting_feedback"  # the reveal waits for the researcher (Q6)
    assert saved["proposed_feedback"] == "חשיפה: SURPRISE,HAPPINESS"
    assert saved["debrief_moments"] == [{"turn_order": 5}]
    assert [line.get("moment") for line in saved["small_talk_log"] if line["speaker"] == "robot"] == [None, 5, 8, None]
    assert stories[0][-1] == {"speaker": "robot", "text": "סיכום.", "summary": True}  # graded before the reveal


def test_each_moment_gets_at_most_one_follow_up(fake, monkeypatch, friend):
    s = live_session(fake)
    reacted_turn(fake, s, 5, "SURPRISE", "שאלה א")
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: "ספרי עוד?")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("טוב"), heard("ועוד"), heard("ועוד"),
                                                   heard("הוא הופתע"), heard("כי"), heard("סוף")]))

    run_until(fake, s, t)

    said = robot.said()
    moment_at = said.index("רגע: שאלה א")
    assert said[1:moment_at] == ["ספרי עוד?", "ספרי עוד?"]  # the open part: DEBRIEF_MAX_FOLLOW_UPS
    assert said[moment_at + 1:] == ["ספרי עוד?", "סיכום."]  # DEBRIEF_MAX_MOMENT_FOLLOW_UPS = 1


def test_a_silent_opener_still_goes_through_the_moments(fake, monkeypatch, friend):
    s = live_session(fake)
    reacted_turn(fake, s, 5, "SURPRISE", "שאלה א")
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: None)
    robot = use_robot(monkeypatch, FakeRobot(heard=[SILENCE, SILENCE, heard("הוא הופתע")]))  # opener: silence twice

    run_until(fake, s, t)

    assert "רגע: שאלה א" in robot.said()
    assert fake.get("Turn", t["id"])["status"] == "awaiting_feedback"


def test_approved_reveal_is_said_then_goodbye_then_done(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    log_ = [{"speaker": "robot", "text": "היי!"}, {"speaker": "participant", "text": "טוב"},
            {"speaker": "robot", "text": "סיכום.", "summary": True}]
    fake.update_record("Turn", t["id"], {"status": "robot_feedback", "small_talk_log": log_,
                                         "proposed_feedback": "הצעה", "final_feedback": "הוא הופתע כי…",
                                         "debrief_moments": [{"turn_order": 5}]})
    robot = use_robot(monkeypatch, FakeRobot())

    assert run(fake, s, fake.get("Turn", t["id"])) is True

    saved = fake.get("Turn", t["id"])
    assert robot.said() == ["הוא הופתע כי…", "יאללה, נתראה!"]
    assert saved["status"] == "done" and saved["debrief_moments"] == [{"turn_order": 5}]
    assert saved["small_talk_log"][-2:] == [{"speaker": "robot", "text": "הוא הופתע כי…", "reveal": True},
                                             {"speaker": "robot", "text": "יאללה, נתראה!", "goodbye": True}]


def test_retry_after_the_reveal_does_not_say_it_again(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    log_ = [{"speaker": "robot", "text": "סיכום.", "summary": True},
            {"speaker": "robot", "text": "הוא הופתע.", "reveal": True}]
    fake.update_record("Turn", t["id"], {"status": "robot_feedback", "small_talk_log": log_,
                                         "final_feedback": "הוא הופתע."})
    robot = use_robot(monkeypatch, FakeRobot())
    run(fake, s, fake.get("Turn", t["id"]))
    assert robot.said() == ["יאללה, נתראה!"]


def test_a_bridge_without_a_full_stop_still_ends_its_sentence(fake, monkeypatch):
    """The script question must stay its own sentence, so its prepared audio is found (2026-11-19)."""
    s = live_session(fake)
    fake.add("Turn", session=s["id"], order=1, phase="Opening", status="done", question_text="שלום.")
    t = fake.add("Turn", session=s["id"], order=2, phase="Opening", generated_by_engine=False,
                 expects_answer=True, status="queued", question_text="מה שלומך?")
    monkeypatch.setattr(flow.small_talk, "bridge", lambda *a, **k: "פקקים זה מתיש")
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("טוב")]))
    run(fake, s, t)
    assert robot.calls[0] == ("say", "פקקים זה מתיש. מה שלומך?")


# ── Interviewer emotion layer: follow-up probes on Main questions (2026-11-19) ──
def test_a_main_answer_missing_content_gets_a_probe_then_moves_on_with_the_full_answer(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=4, phase="Main", status="listening", question_text="ספר/י על תקלה")
    probes = iter([{"probe_text": "ומה את עשית שם, בעצמך?", "probe": "action"}, {"probe_text": ""}])
    seen = []
    monkeypatch.setattr(flow.interviewer, "process_answer",
                        lambda session, turn, question, convo, asked, **k: seen.append((list(asked), convo[-1]["text"]))
                        or next(probes))
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("הייתה השבתה"), heard("הפעלתי מחדש את השרת")]))
    run(fake, s, t)
    saved = fake.get("Turn", t["id"])
    assert robot.said() == ["ומה את עשית שם, בעצמך?", ACK["line"]]
    assert seen == [([], "הייתה השבתה"), (["action"], "הפעלתי מחדש את השרת")]
    assert saved["participant_answer"] == "הייתה השבתה הפעלתי מחדש את השרת"
    assert saved["status"] == "done"
    assert [line.get("probe") for line in saved["small_talk_log"]] == [None, None, "action", None]


def test_silence_after_a_probe_moves_on_with_what_was_said(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=4, phase="Main", status="listening", question_text="ספר/י על תקלה")
    monkeypatch.setattr(flow.interviewer, "process_answer",
                        lambda *a, **k: {"probe_text": "ואיך זה נגמר בסוף?", "probe": "result"})
    robot = use_robot(monkeypatch, FakeRobot(heard=[heard("הייתה השבתה")]))  # then silence
    for _ in range(3):
        if fake.get("Turn", t["id"])["status"] == "done":
            break
        run(fake, s, t)
    saved = fake.get("Turn", t["id"])
    assert saved["status"] == "done" and saved["participant_answer"] == "הייתה השבתה"
    assert robot.said()[-1] == ACK["line"]


# ── Skipping a turn mid-way (researcher, 2026-11-19) ─────────────────────────
class StoppedListen(FakeRobot):
    """The robot was stopped by the researcher while listening."""
    def listen(self, backchannel=True):
        self.calls.append(("listen",))
        return {"status": "stopped", "text": ""}


def test_a_turn_stopped_while_listening_is_left_as_the_website_skipped_it(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=3, phase="Main", status="listening", question_text="שאלה")
    fake.update_record("Turn", t["id"], {"status": "skipped", "skip_reason": "researcher"})  # the website's Skip
    flow.request_stop(t["id"])
    robot = use_robot(monkeypatch, StoppedListen())
    turns = fake.list_records("Turn", {"session": s["id"]})
    # the flow was already listening when the website skipped the turn
    assert flow.advance({**t, "status": "listening"}, s, turns, True, no_proposal) is True  # moves on
    saved = fake.get("Turn", t["id"])
    assert saved["status"] == "skipped" and saved["skip_reason"] == "researcher"  # not overwritten
    assert ("say", flow.NOT_HEARD_LINE) not in robot.calls  # no "didn't hear, please repeat"
    assert t["id"] not in flow._stopped


def test_a_stop_during_processing_never_overwrites_the_skip(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=3, phase="Main", status="engine_processing",
                 question_text="שאלה", participant_answer="תשובה")
    fake.update_record("Turn", t["id"], {"status": "skipped", "skip_reason": "researcher"})
    flow.request_stop(t["id"])
    use_robot(monkeypatch, FakeRobot())
    turns = fake.list_records("Turn", {"session": s["id"]})
    flow.advance({**t, "status": "engine_processing"}, s, turns, True, no_proposal)
    assert fake.get("Turn", t["id"])["status"] == "skipped"


# ── What the website shows (researcher request 2026-11-25) ─────────────────

def test_pbdi_proposal_saves_how_the_emotion_was_chosen(fake, monkeypatch):
    s = live_session(fake)
    fake.add("Turn", session=s["id"], order=1, phase="Main", status="done", target_emotion="CALM")
    t = fake.add("Turn", session=s["id"], order=2, phase="Main", category=flow.PBDI_CATEGORY,
                 question_text="שאלה", status="engine_processing", participant_answer="תשובה")
    trace = [{"turn_id": t["id"], "key": "k", "state": {"trust": 0.5}, "deltas": [{"var": "interest"}], "note": "N"},
             {"turn_id": "other", "state": {}},
             {"turn_id": t["id"], "reply": "tone check, no state"}]
    monkeypatch.setattr(flow.interviewer, "read_trace", lambda session_id: trace)
    use_robot(monkeypatch, FakeRobot())

    run(fake, s, t, propose=lambda *a, **k: {**PROPOSAL, "emotion_trigger": "סיפר/ה על הצלחה"})

    process = fake.get("Turn", t["id"])["emotion_process"]
    assert process["interviewer"] == [{"state": {"trust": 0.5}, "deltas": [{"var": "interest"}], "note": "N"}]
    assert process["classifier"]["emotion"] == PROPOSAL["target_emotion"]
    assert process["classifier"]["trigger"] == "סיפר/ה על הצלחה"
    assert process["classifier"]["avoided"] == ["CALM"] and process["classifier"]["model"]


def test_non_pbdi_answer_saves_the_interviewer_process(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=1, phase="Main", question_text="שאלה",
                 status="engine_processing", participant_answer="תשובה")
    monkeypatch.setattr(flow.interviewer, "read_trace", lambda session_id: [{"turn_id": t["id"], "state": {}}])
    use_robot(monkeypatch, FakeRobot())
    run(fake, s, t)
    assert fake.get("Turn", t["id"])["emotion_process"] == {"interviewer": [{"state": {}}]}


def test_debrief_starts_the_reflection_table_after_the_moments(fake, monkeypatch, friend):
    s = live_session(fake)
    t = debrief_turn(fake, s)
    monkeypatch.setattr(flow.debrief, "follow_up", lambda *a, **k: None)
    use_robot(monkeypatch, FakeRobot(heard=[heard("היה בסדר")]))
    for _ in range(3):
        if fake.reflection_calls:
            break
        run(fake, s, t)
    flow._background.submit(lambda: None).result()  # wait for the background thread
    turn_id, session_id, moments, turns = fake.reflection_calls[0]
    assert (turn_id, session_id, moments) == (t["id"], s["id"], [{"turn_order": 3}])


def test_reflection_table_is_written_to_the_debrief_turn(fake, monkeypatch):
    s = live_session(fake)
    t = fake.add("Turn", session=s["id"], order=9, phase="Debrief", status="engine_processing")
    rt = flow.reflection_table
    monkeypatch.setattr(rt, "load_lexicon", lambda: {})
    monkeypatch.setattr(rt, "save_lexicon", lambda lexicon: None)
    monkeypatch.setattr(rt, "build_rows", lambda moments, turns, records, lexicon: [
        {"turn": 3, "robot_emotion": "HAPPINESS", "words_point_to": "", "internal_emotion": "trust"}])

    _REAL_REFLECTION_TABLE(t["id"], s["id"], [{"turn_order": 3}], [])

    row = fake.get("Turn", t["id"])["reflection_table"][0]
    assert row["turn"] == 3 and "HAPPINESS" in row["robot_emotion"] and row["robot_emotion"] != "HAPPINESS"


def test_reflection_table_failure_is_only_logged(fake, monkeypatch):
    monkeypatch.setattr(flow.reflection_table, "load_lexicon", lambda: 1 / 0)
    _REAL_REFLECTION_TABLE("t1", "s1", [], [])  # must not raise
