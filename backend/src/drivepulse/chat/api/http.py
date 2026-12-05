"""Local HTTP contract; detached jobs and persisted SSE events, no reasoning channel."""
import asyncio
from contextlib import asynccontextmanager
import json
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.applications import Starlette
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import JSONResponse, Response, StreamingResponse
from starlette.routing import Route
from .context import Selection
from .store import ChatError, ACTIVE
from .budgets import BudgetExceeded


class Json(JSONResponse):
    def render(self, content):
        return json.dumps(content, default=str, ensure_ascii=False, allow_nan=False).encode('utf-8')


class Body(BaseModel):
    model_config = ConfigDict(extra='forbid')


class NewChat(Body):
    title: str = Field(default='New chat', min_length=1, max_length=200)
    auto_title: bool = False


class Submit(Body):
    request_id: UUID
    text: str = Field(min_length=1, max_length=8192)
    context: list[Selection] = Field(default_factory=list, max_length=10)

    @field_validator('text')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('Question must not be blank')
        return value


class Retry(Body):
    request_id: UUID


async def body(request, model):
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 65536:
            raise ChatError('request_too_large', 413)
    return model.model_validate_json(bytes(data))


def public(value):
    if isinstance(value, list):
        return [public(v) for v in value]
    if isinstance(value, dict):
        result = {k: public(v) for k, v in value.items() if k != 'trace'}
        if 'status' in result:
            result['incomplete'] = result['status'] != 'completed'
        return result
    return value


def create_app(service, *, upload_service=None, origins=('http://localhost:3000', 'http://127.0.0.1:3000')):
    if not origins or any(o == '*' or not o.startswith(('http://','https://')) for o in origins):
        raise ValueError('Explicit browser origins required; no wildcards')

    @asynccontextmanager
    async def lifespan(app):
        try:
            await service.start()
            if upload_service is not None: await upload_service.start()
            yield
        finally:
            if upload_service is not None: await upload_service.close()
            await service.close()

    async def configuration(request):
        return Json({'provider_mode': service.provider_mode})

    async def drives(request):
        from .catalog import drive_summaries
        if service.store.workspace=='uploads': raise ChatError('not_found',404)
        q = request.query_params
        return Json(await asyncio.to_thread(drive_summaries, service.evidence.backend,
            limit=int(q.get('limit','20')), cursor=q.get('cursor'), flagged=q.get('flagged'),
            query=q.get('q',''), drive_id=q.get('drive_id')))

    async def source(request):
        from .catalog import inspect_source
        a = await asyncio.to_thread(service.store.attempt, UUID(request.path_params['id']))
        index = int(request.path_params['index'])
        if not 0 <= index < len(a['sources']):
            raise ChatError('source_unavailable',404)
        inspect = getattr(service.evidence,'inspect',None)
        return Json(await asyncio.to_thread(inspect,a['sources'][index]) if inspect else await asyncio.to_thread(inspect_source, service.evidence, a['sources'][index]))

    async def chats(request):
        if request.method == 'GET':
            return Json(await asyncio.to_thread(service.store.list))
        item = await body(request, NewChat)
        if not item.title.strip():
            raise ChatError('invalid_request', 422)
        return Json(await asyncio.to_thread(service.store.create, item.title,
                                          auto_title=item.auto_title and service.titles is not None), status_code=201)

    async def chat(request):
        ident = UUID(request.path_params['id'])
        if request.method == 'DELETE':
            await service.delete(ident)
            return Response(status_code=204)
        return Json(public(await asyncio.to_thread(service.store.read, ident)))

    async def submit(request):
        if service.store.workspace=='uploads':
            from drivepulse.uploads.http import UploadSubmit
            item = await body(request, UploadSubmit)
        else:
            item = await body(request, Submit)
        a = await service.submit(UUID(request.path_params['id']), item.request_id, item.text, item.context)
        return Json(public(a), status_code=202)

    async def attempt(request):
        return Json(public(await asyncio.to_thread(service.store.attempt, UUID(request.path_params['id']))))

    async def stop(request):
        return Json(public(await service.stop(UUID(request.path_params['id']))))

    async def retry(request):
        item = await body(request, Retry)
        return Json(public(await service.retry(UUID(request.path_params['id']), item.request_id)), status_code=202)

    async def events(request):
        ident = UUID(request.path_params['id'])
        cursor = int(request.headers.get('last-event-id', request.query_params.get('after', '0')))
        snapshot = await asyncio.to_thread(service.store.attempt, ident)
        all_events = await asyncio.to_thread(service.store.events, ident, 0)
        if cursor < 0 or cursor > all_events[-1]['seq']:
            raise ChatError('invalid_event_cursor', 422)

        async def generate():
            nonlocal cursor
            while True:
                if await request.is_disconnected():
                    return
                try:
                    snapshot = await asyncio.to_thread(service.store.attempt, ident)
                    batch = await asyncio.to_thread(service.store.events, ident, cursor)
                except ChatError:
                    yield 'event: deleted\ndata: {}\n\n'
                    return
                for e in batch:
                    cursor = e['seq']
                    yield f"id: {cursor}\nevent: {e['kind']}\ndata: {json.dumps(e['data'], ensure_ascii=False)}\n\n"
                if any(e['kind'] == 'terminal' for e in batch):
                    return
                if snapshot['status'] not in ACTIVE:
                    if not batch:
                        yield f"id: {cursor}\nevent: snapshot\ndata: {json.dumps(public(snapshot), default=str, ensure_ascii=False)}\n\n"
                    return
                if not batch:
                    yield ': keepalive\n\n'
                await asyncio.sleep(.05)
        return StreamingResponse(generate(), media_type='text/event-stream',
            headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})

    async def error(request, exc):
        if isinstance(exc, BudgetExceeded):
            return Json({'error': {'code': exc.code, 'message': 'Conversation exceeds context limits; start a new chat. Existing history remains readable.'}}, status_code=413)
        if isinstance(exc, ChatError):
            return Json({'error': {'code': exc.code, 'message': exc.message}}, status_code=exc.status)
        return Json({'error': {'code': 'invalid_request', 'message': 'Invalid request fields or identifier'}}, status_code=422)

    app = Starlette(routes=[Route('/configuration', configuration), Route('/drives', drives),
        Route('/attempts/{id}/sources/{index}', source), Route('/conversations', chats, methods=['GET','POST']),
        Route('/conversations/{id}', chat, methods=['GET','DELETE']),
        Route('/conversations/{id}/messages', submit, methods=['POST']),
        Route('/attempts/{id}', attempt), Route('/attempts/{id}/events', events),
        Route('/attempts/{id}/stop', stop, methods=['POST']), Route('/attempts/{id}/retry', retry, methods=['POST'])],
        lifespan=lifespan, exception_handlers={ChatError: error, BudgetExceeded: error,
                                             ValidationError: error, ValueError: error})
    if service.store.workspace=='uploads':
        from drivepulse.uploads.http import add_report_routes
        add_report_routes(app,service)
    if upload_service is not None:
        from starlette.routing import Mount
        app.routes.append(Mount('/uploads',app=create_app(upload_service,origins=origins)))
    app.add_middleware(ProviderGuard, mode=service.provider_mode)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost','127.0.0.1','[::1]'])
    app.add_middleware(CORSMiddleware, allow_origins=list(origins), allow_methods=['GET','POST','DELETE'],
                       allow_headers=['Content-Type','Last-Event-ID','X-DrivePulse-Mode'])

    # CORS alone does not reject disallowed simple requests, so reject them here.
    app.add_middleware(OriginGuard, origins=origins)
    return app


class OriginGuard:
    def __init__(self, app, origins):
        self.app, self.origins = app, origins

    async def __call__(self, scope, receive, send):
        from starlette.datastructures import Headers
        origin = Headers(scope=scope).get('origin') if scope['type'] == 'http' else None
        if origin and origin not in self.origins:
            await Json({'error': {'code': 'origin_not_allowed', 'message': 'Browser origin not allowed'}}, status_code=403)(scope, receive, send)
        else:
            await self.app(scope, receive, send)


class ProviderGuard:
    """A browser must never silently switch to a different provider after a restart."""
    def __init__(self, app, mode):
        self.app, self.mode = app, mode

    async def __call__(self, scope, receive, send):
        from starlette.datastructures import Headers
        requested = Headers(scope=scope).get('x-drivepulse-mode') if scope['type']=='http' else None
        if requested and requested != self.mode:
            await Json({'error':{'code':'provider_mode_mismatch',
                'message':'The requested provider does not match this backend. Restart with matching explicit provider settings.'}},status_code=409)(scope,receive,send)
        else:
            await self.app(scope,receive,send)
