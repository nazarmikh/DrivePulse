"""The evaluation's chat path: questions go through the real chat service with a scripted provider."""
import json
import pytest
from drivepulse.chat.api.service import ChatService
from drivepulse.evaluation.chat_path import RecordingEvidence, run_through_chat, selections_for
from fakes import reply, text, tool_use
from test_chat_api import FakeStream, database, selected  # noqa: F401 (database is a fixture)


def question(drive_id, **fields):
    return {"id": "chat-01", "category": "single_tool", "prompt": f"What is the risk score for drive {drive_id}?",
            "expected_tools": ["get_prediction"], "forbidden_tools": [], **fields}


def test_selection_follows_the_drives_named_in_the_question(database):
    drive_id = selected(database)[0]["drive_id"]
    [selection] = selections_for(question(drive_id), database[1])
    assert selection.drive_id == drive_id and selection.date == "2026-05-15"
    assert selections_for({"prompt": "What does SMART 197 mean?"}, database[1]) == []
    assert selections_for(question("0" * 64), database[1]) == []  # unknown drives cannot be selected


async def test_answer_and_tool_results_are_what_the_chat_service_produced(database):
    drive_id = selected(database)[0]["drive_id"]
    fake = FakeStream([
        ([], reply(tool_use("c1", "get_prediction", drive_id=drive_id))),
        (["Checking. ", "The stored score is shown."], reply(text("The stored score is shown."), tokens=(20, 6))),
    ])
    evidence = RecordingEvidence(database[1])
    service = ChatService(database[0], database[1], lambda: fake, evidence, model="test-model")
    await service.start()
    try:
        [record] = await run_through_chat([question(drive_id)], service=service, evidence=evidence,
                                          backend=database[1], model="test-model", effort="low")
    finally:
        await service.close()
    assert record["path"] == "chat" and record["chat"]["status"] == "completed"
    assert record["chat"]["selected_drives"] == 1
    assert record["tool_selection"]["passed"]
    # Narration before a tool call is part of the stored answer, which is what a user reads.
    assert record["answer"] == "Checking. The stored score is shown."
    [call] = record["tool_calls"]
    assert call["arguments"]["date"] == "2026-05-15" and call["arguments"]["snapshot_id"]  # forced from the context
    assert "uncalibrated_score" in json.loads(call["result"])
    assert record["usage"]["input_tokens"] == 20 + 10 and record["usage"]["model_calls"] == 2


async def test_follow_up_turns_share_a_conversation_and_only_the_last_turn_is_scored(database):
    drive_id = selected(database)[0]["drive_id"]
    fake = FakeStream([
        (["First answer."], reply(text("First answer."))),
        ([], reply(tool_use("c1", "get_prediction", drive_id=drive_id))),
        (["Second answer."], reply(text("Second answer."))),
    ])
    evidence = RecordingEvidence(database[1])
    service = ChatService(database[0], database[1], lambda: fake, evidence, model="test-model")
    await service.start()
    try:
        [record] = await run_through_chat(
            [question(drive_id, follow_ups=["And its score today?"])], service=service, evidence=evidence,
            backend=database[1], model="test-model", effort="low")
    finally:
        await service.close()
    assert record["turns"] == 2 and record["answer"] == "Second answer."
    assert [c["name"] for c in record["tool_calls"]] == ["get_prediction"]  # the first turn's calls are not carried over
    # The second request replays the first exchange: the user message as JSON, then the stored answer.
    replayed = [m["content"] for m in fake.requests[1]["messages"]]
    assert json.loads(replayed[0])["text"].startswith("What is the risk score")
    assert json.loads(replayed[1])["text"] == "First answer."
    assert json.loads(replayed[2])["text"] == "And its score today?"
