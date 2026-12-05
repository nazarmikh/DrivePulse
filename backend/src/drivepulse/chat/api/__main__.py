"""Loopback-only local chat service. Provider calls require an explicitly configured key."""
import os
from .service import ChatService
from .http import create_app
from .context import EvidenceContext
from .provider import AnthropicProvider
from .budgets import Limits
from .titles import ChatTitles


def load_knowledge(database_url, index_id, model_dir=None):
    """Read a prepared PostgreSQL index without migrating or altering it."""
    from drivepulse.knowledge.configuration import load_index
    try:
        return load_index(database_url, index_id, model_dir)
    except ValueError as error:
        raise SystemExit(str(error)) from None


def main():
    import uvicorn
    from drivepulse.mcp.postgres import PostgresBackend
    required = ['DRIVEPULSE_DATABASE_URL','DRIVEPULSE_SOURCE_ID','DRIVEPULSE_DEMO_DATE','DRIVEPULSE_ALERT_STREAM_ID']
    mode = os.environ.get('DRIVEPULSE_CHAT_PROVIDER', 'anthropic')
    if mode not in ('scripted', 'anthropic'):
        raise SystemExit('DRIVEPULSE_CHAT_PROVIDER must be scripted or anthropic')
    if mode == 'anthropic':
        required.append('ANTHROPIC_API_KEY')
    if any(not os.environ.get(k) for k in required):
        raise SystemExit('Set explicit local database, source/date/stream and provider configuration')
    backend = PostgresBackend(os.environ[required[0]], source_id=os.environ[required[1]],
        demo_date=os.environ[required[2]], stream_id=os.environ[required[3]])
    knowledge = None
    from drivepulse.knowledge.configuration import configured_index
    try:
        knowledge_settings = configured_index(os.environ)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    if knowledge_settings:
        from drivepulse.knowledge.backend import RetrievalBackend
        knowledge = load_knowledge(*knowledge_settings)
        tools = RetrievalBackend(backend, knowledge)
    else:
        tools = backend
    limits = Limits(**{field: (float if field == 'seconds' else int)(os.environ.get('DRIVEPULSE_CHAT_'+field.upper(), default))
                       for field, default in vars(Limits()).items()})
    if mode == 'scripted':
        from .scripted import ScriptedProvider
        scenario = os.environ.get('DRIVEPULSE_SCRIPT_SCENARIO', 'normal')
        from .scripted import SCENARIOS
        if scenario not in SCENARIOS:
            raise SystemExit('Unknown DRIVEPULSE_SCRIPT_SCENARIO')
        factory = lambda: ScriptedProvider(scenario)
    else:
        # AnthropicProvider always enforces the shared project allowance itself,
        # including callers outside this CLI (for example the chat evaluation path).
        factory = lambda: AnthropicProvider(os.environ['ANTHROPIC_API_KEY'])
    titles = ChatTitles() if mode == 'anthropic' else None
    service = ChatService(os.environ[required[0]], tools,
        factory, EvidenceContext(backend, knowledge),
        limits=limits, model='scripted-local' if mode == 'scripted' else os.environ.get('LLM_MODEL','claude-haiku-5-5'),
        effort=os.environ.get('LLM_EFFORT'), provider_mode=mode, titles=titles)
    from drivepulse.uploads.factory import uploaded_service
    upload_factory=factory
    if mode=='scripted':
        from drivepulse.uploads.scripted import UploadedScriptedProvider
        upload_factory=lambda: UploadedScriptedProvider(scenario)
    upload = uploaded_service(os.environ[required[0]],upload_factory,knowledge=knowledge,limits=limits,
        model='scripted-local' if mode=='scripted' else os.environ.get('LLM_MODEL','claude-haiku-5-5'),
        effort=os.environ.get('LLM_EFFORT'),provider_mode=mode,titles=titles)
    app = create_app(service, upload_service=upload, origins=tuple(os.environ.get('DRIVEPULSE_CHAT_ORIGINS','http://localhost:3000,http://127.0.0.1:3000').split(',')))
    try:
        uvicorn.run(app, host='127.0.0.1', port=int(os.environ.get('DRIVEPULSE_CHAT_PORT','8000')))
    finally:
        if knowledge is not None:
            from drivepulse.knowledge.configuration import close_index
            close_index(knowledge)


if __name__ == '__main__':
    main()
