"""Run evaluation questions through the chat service, the path a user's question takes in the product.

The direct runner sends the bare question to the agent loop. The chat service stores the conversation,
validates the selected drives, forces the tool date and snapshot from that context, compacts tool
results, and keeps the streamed text as the answer. Scoring the answer a user would actually receive
shows what the direct runner leaves out.
"""

import asyncio
import json
import re
from uuid import uuid4

from drivepulse.chat.agent import AgentResult, ToolCall
from drivepulse.chat.api.context import EvidenceContext, Selection
from drivepulse.chat.api.service import ChatService
from drivepulse.chat.api.store import ACTIVE, ChatError

from .runner import build_record

DRIVE_ID = re.compile(r"\b[0-9a-f]{64}\b")
SETTLE_SECONDS = 30  # grace on top of the service's own duration limit


class RecordingEvidence(EvidenceContext):
    """Remembers each tool result exactly as the model received it, after compaction."""

    def __init__(self, backend, knowledge=None):
        super().__init__(backend, knowledge)
        self.calls = []

    def citations(self, call):
        self.calls.append(ToolCall(call.name, dict(call.arguments), call.result, call.is_error))
        return super().citations(call)


def selections_for(question, backend, upto=None) -> list[Selection]:
    """Select the stored prediction of every drive named in the question's turns, as picking them in the workspace would.

    `upto` limits this to the first turns; the workspace keeps earlier selections attached to later messages."""
    turns = [question["prompt"], *question.get("follow_ups", [])][:upto]
    selections = []
    for drive_id in dict.fromkeys(d for turn in turns for d in DRIVE_ID.findall(turn)):
        stored = backend.failure_prediction(drive_id, None)
        if stored.found:
            selections.append(Selection(dataset_id=stored.source_id, drive_id=drive_id, date=str(stored.date),
                                        prediction_id=stored.prediction_id, snapshot_id=stored.snapshot_id))
    return selections


async def settled(service, attempt_id, timeout):
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        attempt = await asyncio.to_thread(service.store.attempt, attempt_id)
        if attempt["status"] not in ACTIVE:
            return attempt
        if asyncio.get_running_loop().time() > deadline:
            raise TimeoutError(f"attempt {attempt_id} did not finish")
        await asyncio.sleep(0.2)


async def ask(service, evidence, question, backend):
    """Submit a question, then any `follow_ups`, in one conversation.

    Returns the last stored attempt, the tool calls of that turn, the drive selections sent, and the earlier
    turns' answers and tool results (evidence the model could still see or repeat). Only the last turn is scored."""
    chat = await asyncio.to_thread(service.store.create, question["id"])
    turns = [question["prompt"], *question.get("follow_ups", [])]
    earlier, selections = [], []
    for number, turn in enumerate(turns, 1):
        selections = await asyncio.to_thread(selections_for, question, backend, number)
        evidence.calls.clear()
        attempt = await service.submit(chat["id"], str(uuid4()), turn, selections)
        final = await settled(service, attempt["id"], service.limits.seconds + SETTLE_SECONDS)
        if final["status"] != "completed" or number == len(turns):
            break
        earlier += [final["text"], *(f"{json.dumps(c.arguments)} {c.result}" for c in evidence.calls)]
    return final, list(evidence.calls), selections, earlier


def to_result(attempt, calls) -> AgentResult:
    usage = attempt["usage"] or {}
    return AgentResult(
        answer=attempt["text"],
        tool_calls=calls,
        stop_reason=attempt["stop_reason"] or attempt["status"],
        limit_reached=attempt["status"] == "incomplete",
        model_calls=usage.get("model_calls") or 0,
        input_tokens=usage.get("input_tokens") or 0,
        output_tokens=usage.get("output_tokens") or 0,
    )


async def run_through_chat(questions, *, service: ChatService, evidence: RecordingEvidence, backend,
                           model, effort, retrieval_enabled=False):
    descriptions = [tool["description"] for tool in service.tools]
    records = []
    for number, question in enumerate(questions, 1):
        try:
            attempt, calls, selections, earlier = await ask(service, evidence, question, backend)
        except ChatError as error:
            record = failed_record(question, model, effort, error.code)
        else:
            # The model also reads the selected context and the earlier turns, so they count as evidence.
            context = json.dumps([s.model_dump() for s in selections])
            turns = question.get("follow_ups", [])
            record = build_record(question, to_result(attempt, calls), model, effort, retrieval_enabled,
                                  [*descriptions, context, *turns, *earlier])
            record["turns"] = 1 + len(turns)
            record["chat"] = {"status": attempt["status"], "error_code": attempt["error_code"],
                              "selected_drives": len(selections)}
        record["path"] = "chat"
        records.append(record)
        mark = "pass" if record["tool_selection"]["passed"] else "FAIL"
        print(f"[{number}/{len(questions)}] {question['id']}: tool selection {mark}", flush=True)
    return records


def failed_record(question, model, effort, code):
    """A question the chat service refused before any model call: score it as no tools, no answer."""
    return build_record(question, AgentResult(answer="", stop_reason=code), model, effort) | {
        "chat": {"status": "refused", "error_code": code, "selected_drives": 0}}


async def run_questions_through_chat(questions, *, opened, database_url, api_key, model, effort):
    """Start a chat service on the database (it needs the coordinator lock to itself) and ask every question."""
    from drivepulse.chat.api.budgets import Limits
    from drivepulse.chat.api.provider import AnthropicProvider

    evidence_backend = getattr(opened.backend, "evidence_backend", opened.backend)
    knowledge = opened.backend.index if opened.retrieval else None
    evidence = RecordingEvidence(evidence_backend, knowledge)
    service = ChatService(database_url, opened.backend, lambda: AnthropicProvider(api_key), evidence,
                          limits=Limits(), model=model, effort=effort)
    await service.start()
    try:
        return await run_through_chat(questions, service=service, evidence=evidence, backend=evidence_backend,
                                      model=model, effort=effort, retrieval_enabled=opened.retrieval)
    finally:
        await service.close()
