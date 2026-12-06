"""Generation ownership is independent of streaming clients."""
import asyncio
import json
import logging
from pydantic import TypeAdapter
from drivepulse.config import Settings
from mcp import Client
from drivepulse.chat.agent import run_agent, anthropic_tools
from drivepulse.chat.prompts import SYSTEM_PROMPT
from drivepulse.mcp.server import build_server
from drivepulse.storage.database import connect, migrate
from .store import ChatStore, ChatError, ACTIVE
from .budgets import Limits, BudgetExceeded
from .tool_results import compact_json, oversize_error
from .titles import TitleUnavailable, fallback_title, title_request


logger = logging.getLogger(__name__)


class ChatService:
    def __init__(self, url, backend, provider_factory, evidence, *, limits=None, model='claude-haiku-5-5', effort=None, provider_mode='anthropic', workspace='research', server_builder=build_server, system_prompt=SYSTEM_PROMPT, titles=None):
        field = Settings.model_fields['llm_effort']
        self.effort = TypeAdapter(field.annotation).validate_python(field.default if effort is None else effort)
        if provider_mode not in ('anthropic', 'scripted'):
            raise ValueError('Unknown provider mode')
        self.provider_mode = provider_mode
        self.store = ChatStore(url,workspace)
        self.server_builder,self.system_prompt=server_builder,system_prompt
        self.backend, self.provider_factory, self.evidence = backend, provider_factory, evidence
        self.limits, self.model = limits or Limits(), model
        self.jobs = {}
        self.titles = titles if provider_mode == 'anthropic' else None
        self.title_jobs = {}
        self.lock = None
        self.dispatcher = None

    async def start(self):
        await asyncio.to_thread(migrate, self.store.url)
        self.lock = await asyncio.to_thread(connect, self.store.url)
        self.lock.autocommit = True
        row = await asyncio.to_thread(self.lock.execute, 'SELECT pg_try_advisory_lock(%s) AS acquired', (7017019 if self.store.workspace=='research' else 7017069,))
        if not row.fetchone()['acquired']:
            self.lock.close(); self.lock = None
            raise RuntimeError('Another local chat coordinator is already running')
        await asyncio.to_thread(self.store.recover)
        async with Client(self.server_builder(self.backend)) as client:
            self.tools = anthropic_tools((await client.list_tools()).tools)
        self.dispatcher = asyncio.create_task(self.dispatch())

    async def dispatch(self):
        def queued_rows():
            with connect(self.store.url) as c:
                return c.execute("SELECT a.* FROM chat_attempts a JOIN chat_conversations c ON c.id=a.conversation_id WHERE c.workspace=%s AND a.status='queued'",(self.store.workspace,)).fetchall()
        while True:
            queued = await asyncio.to_thread(queued_rows)
            for a in queued:
                self.launch(a)
            await asyncio.sleep(.1)

    async def close(self):
        if self.dispatcher:
            self.dispatcher.cancel()
            await asyncio.gather(self.dispatcher, return_exceptions=True)
        tasks = [task for _, task in self.jobs.values()] + list(self.title_jobs.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self.lock:
            await asyncio.to_thread(self.lock.close)
            self.lock = None

    def preflight(self, messages):
        self.limits.check(messages, self.tools, self.system_prompt, preflight=True)

    async def submit(self, chat, request_id, text, selections):
        context = await asyncio.to_thread(self.evidence.validate, selections)
        attempt = await asyncio.to_thread(self.store.submit, chat, request_id, text, context, self.preflight)
        self.launch(attempt)
        return attempt

    async def retry(self, parent, request_id):
        from .context import Selection
        previous = await asyncio.to_thread(self.store.attempt, parent)
        chat = await asyncio.to_thread(self.store.read, previous['conversation_id'])
        message = next(m for m in chat['messages'] if m['id'] == previous['message_id'])
        keys = ('dataset_id','drive_id','date','prediction_id','snapshot_id')
        if hasattr(self.evidence, 'restore'):
            validated = await asyncio.to_thread(self.evidence.restore,message['context'])
        else:
            validated = await asyncio.to_thread(self.evidence.validate,
                [Selection(**{k:c[k] for k in keys}) for c in message['context']])
        if validated != message['context']:
            raise ChatError('invalid_context', 422)
        a = await asyncio.to_thread(self.store.retry, parent, request_id, self.preflight)
        self.launch(a)
        return a

    def launch(self, a):
        if a['status'] == 'queued' and a['id'] not in self.jobs:
            task = asyncio.create_task(self.run(a))
            self.jobs[a['id']] = (a['conversation_id'], task)
            task.add_done_callback(lambda _, key=a['id']: self.jobs.pop(key, None))

    async def stop(self, attempt):
        await asyncio.to_thread(self.store.attempt, attempt)
        await asyncio.to_thread(self.store.terminal, attempt, 'stopped', 'explicit_stop')
        job = self.jobs.get(attempt)
        if job:
            job[1].cancel()
        return await asyncio.to_thread(self.store.attempt, attempt)

    async def delete(self, chat):
        # Delete commits before cancellation; late writes/claims find no row.
        await asyncio.to_thread(self.store.delete, chat)
        tasks = [task for cid, task in self.jobs.values() if cid == chat]
        for task in tasks:
            task.cancel()
        title_job = self.title_jobs.get(chat)
        if title_job:
            title_job.cancel()
            tasks.append(title_job)
        await asyncio.gather(*tasks, return_exceptions=True)

    def start_title(self, chat):
        if self.titles is None or chat in self.title_jobs:
            return
        job = asyncio.create_task(self.generate_title(chat))
        self.title_jobs[chat] = job
        job.add_done_callback(lambda _: self.title_jobs.pop(chat, None))

    async def generate_title(self, chat):
        first = await asyncio.to_thread(self.store.claim_title, chat)
        if not first:
            return
        workspace = self.store.workspace
        title = fallback_title(workspace, first['context'])
        fallback_reason = 'cancelled'
        try:
            request = title_request(self.model, first['text'], workspace, first['context'])
            title = await self.titles.generate(self.provider_factory, request)
            fallback_reason = None
        except TitleUnavailable as error:
            fallback_reason = str(error)
        except TimeoutError:
            fallback_reason = 'timeout'
        except BudgetExceeded:
            fallback_reason = 'budget_unavailable'
        except Exception:
            fallback_reason = 'provider_error'
        finally:
            await asyncio.to_thread(self.store.finish_title, chat, title, generated=fallback_reason is None)
            if fallback_reason is not None:
                logger.warning('chat_title_fallback workspace=%s reason=%s', workspace, fallback_reason)

    async def run(self, a):
        if self.titles is None:
            await self.answer(a)
        else:
            async with self.titles.answering():
                completed = await self.answer(a)
            if completed:
                self.start_title(a['conversation_id'])

    async def answer(self, a):
        provider = None
        known = {'input_tokens': 0, 'output_tokens': 0, 'model_calls': 0, 'partial': True}
        if self.provider_mode == 'scripted':
            known.update(input_tokens=None, output_tokens=None, usage_kind='scripted_unavailable')
        trace = []
        written = 0
        visible_written = False
        tool_bytes = 0

        async def emit(text):
            nonlocal written, visible_written
            if written + len(text.encode('utf-8')) > self.limits.output_bytes:
                raise BudgetExceeded('output_limit')
            for start in range(0, len(text), 2048):
                part = text[start:start + 2048]
                accepted = await asyncio.to_thread(self.store.event, a['id'], 'text_delta', {'text': part}, text=part)
                if not accepted:
                    raise asyncio.CancelledError
            written += len(text.encode('utf-8'))
            visible_written = visible_written or bool(text)

        async def reset_text():
            nonlocal visible_written
            if not await asyncio.to_thread(self.store.event, a['id'], 'text_reset', {}):
                raise asyncio.CancelledError
            visible_written = False

        async def usage(result):
            known.update(input_tokens=result.input_tokens, output_tokens=result.output_tokens,
                         model_calls=result.model_calls, partial=True)
            if self.provider_mode == 'scripted':
                known.update(input_tokens=None, output_tokens=None, usage_kind='scripted_unavailable')
            await asyncio.to_thread(self.store.event, a['id'], 'usage', known.copy(), usage=known.copy())

        async def tool(call):
            nonlocal tool_bytes
            # Prepare the LLM-facing copy before counting bytes or adding model context.
            # MCP/source records remain full fidelity and independently inspectable.
            original_bytes = len(call.result.encode('utf-8'))
            call.result = compact_json(call.result, call.name)
            compact_bytes = len(call.result.encode('utf-8'))
            rejected = compact_bytes > self.limits.tool_bytes
            if rejected:
                call.result = oversize_error(call.name)
                call.is_error = True
            length = len(call.result.encode('utf-8'))
            arguments = call.arguments
            if rejected and len(json.dumps(arguments).encode('utf-8')) > 1024:
                arguments = {'omitted': True, 'reason': 'rejected request arguments exceed trace bound'}
            entry = {'name': call.name[:128] if rejected else call.name, 'arguments': arguments, 'is_error': call.is_error, 'bytes': length}
            if rejected:
                entry.update(rejection='tool_result_too_large', original_bytes=original_bytes, compact_bytes=compact_bytes)
                if len(call.name) > 128:
                    entry['name_truncated'] = True
            trace.append(entry)
            if rejected and not await asyncio.to_thread(self.store.record_trace, a['id'], list(trace)):
                raise asyncio.CancelledError
            # An impossibly small configured limit may not even hold a useful error.
            if length > self.limits.tool_bytes:
                raise BudgetExceeded('tool_result_limit')
            if tool_bytes + length > self.limits.evidence:
                raise BudgetExceeded('evidence_limit')
            tool_bytes += length
            for citation in await asyncio.to_thread(self.evidence.citations, call):
                if not await asyncio.to_thread(self.store.event, a['id'], 'citation', citation, citation=citation):
                    raise asyncio.CancelledError
                # Evidence only becomes reusable after byte checks and durable delivery.
                if citation.get('kind') == 'fleet_search':
                    allowed.extend(citation['discoveries'])

        try:
            if not await asyncio.to_thread(self.store.event, a['id'], 'started', {'status': 'running'}, status='running'):
                return
            history = await asyncio.to_thread(self.store.request_history, a)
            conversation = await asyncio.to_thread(self.store.read, a['conversation_id'])
            message = next(m for m in conversation['messages'] if m['id'] == a['message_id'])
            # Context comes from validated selections and already-delivered discovery pages.
            # Generated prose, guessed IDs and rejected/oversized tool results grant nothing.
            allowed = [c for m in conversation['messages'] if m['ordinal'] <= message['ordinal'] for c in m['context']]
            for m in conversation['messages']:
                if m['ordinal'] <= message['ordinal']:
                    for previous in m['attempts']:
                        for citation in previous['sources']:
                            if citation.get('kind') == 'fleet_search':
                                allowed.extend(await asyncio.to_thread(self.evidence.discovery_contexts, citation))
            provider = self.provider_factory()
            if self.provider_mode == 'scripted':
                provider.attempt_number = a['attempt_number']
            async with Client(self.server_builder(self.backend)) as client:
                result = await asyncio.wait_for(run_agent('', client=None, provider=provider, mcp_client=client,
                    model=self.model, effort=self.effort, system=self.system_prompt, max_tokens=self.limits.output,
                    output_budget=self.limits.output, max_tool_calls=self.limits.tool_calls,
                    initial_messages=history, on_text=emit, on_text_reset=reset_text, on_tool=tool, on_usage=usage,
                    before_call=lambda messages, tools, system: self.limits.check(messages, tools, system),
                    tool_arguments=lambda name, args: self.evidence.check_tool(name, args, allowed)), self.limits.seconds)
            if not result.answer.strip() and not result.limit_reached:
                raise BudgetExceeded('empty_provider_answer')
            if not visible_written and result.answer:
                await emit(result.answer)
            known['partial'] = False
            status = 'incomplete' if result.limit_reached or result.stop_reason != 'end_turn' else 'completed'
            saved = await asyncio.to_thread(self.store.terminal, a['id'], status, result.stop_reason, usage=known, trace=trace)
            return saved and status == 'completed' and conversation['title_state'] == 'provisional'
        except asyncio.CancelledError:
            await asyncio.to_thread(self.store.terminal, a['id'], 'interrupted', 'backend_shutdown', usage=known, trace=trace)
        except (BudgetExceeded, asyncio.TimeoutError) as error:
            code = error.code if isinstance(error, BudgetExceeded) else 'duration_limit'
            await asyncio.to_thread(self.store.terminal, a['id'], 'incomplete', code, usage=known, trace=trace, error=code)
        except Exception as error:
            # MCP task groups can wrap a budget exception. Preserve its public reason.
            def leaves(exc):
                children = getattr(exc, 'exceptions', ())
                return [leaf for child in children for leaf in leaves(child)] if children else [exc]
            budget = next((e for e in leaves(error) if isinstance(e, (BudgetExceeded, asyncio.TimeoutError))), None)
            code = budget.code if isinstance(budget, BudgetExceeded) else ('duration_limit' if budget else 'generation_error')
            # Provider/tool exception messages may contain credentials or raw evidence.
            await asyncio.to_thread(self.store.terminal, a['id'], 'incomplete' if budget else 'failed',
                                   code, usage=known, trace=trace, error=code)
        finally:
            if provider is not None:
                await provider.close()
