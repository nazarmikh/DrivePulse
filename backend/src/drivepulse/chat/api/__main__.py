"""Loopback-only local chat service. Provider calls require an explicitly configured key."""
import os
from .service import ChatService
from .http import create_app
from .context import EvidenceContext
from .provider import AnthropicProvider
from .budgets import Limits


def load_knowledge(index_path, model_dir=None):
    """Resolve explicit paths without creating, replacing or migrating user indexes."""
    from pathlib import Path
    from drivepulse.knowledge.index import KnowledgeIndex
    from drivepulse.knowledge.embedding import Embedder
    path = Path(index_path).expanduser().resolve()
    model = Path(model_dir).expanduser().resolve() if model_dir else path.parent / 'model'
    if not path.is_file():
        raise SystemExit(f'Knowledge index missing: {path}; prepare index-v3.sqlite3 using knowledge/README.md')
    embedder = None
    try:
        embedder = Embedder(model)
        return KnowledgeIndex(path, embedder)
    except Exception as error:
        if embedder is not None:
            embedder.close()
        raise SystemExit(f'Cannot load knowledge index {path} with embeddings {model}: {error}; see knowledge/README.md') from error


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
    if os.environ.get('DRIVEPULSE_KNOWLEDGE_INDEX'):
        from drivepulse.knowledge.backend import RetrievalBackend
        knowledge = load_knowledge(os.environ['DRIVEPULSE_KNOWLEDGE_INDEX'], os.environ.get('DRIVEPULSE_EMBEDDING_DIR'))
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
    service = ChatService(os.environ[required[0]], tools,
        factory, EvidenceContext(backend, knowledge),
        limits=limits, model='scripted-local' if mode == 'scripted' else os.environ.get('LLM_MODEL','claude-haiku-5-5'),
        effort=os.environ.get('LLM_EFFORT'), provider_mode=mode)
    app = create_app(service, origins=tuple(os.environ.get('DRIVEPULSE_CHAT_ORIGINS','http://localhost:3000,http://127.0.0.1:3000').split(',')))
    uvicorn.run(app, host='127.0.0.1', port=int(os.environ.get('DRIVEPULSE_CHAT_PORT','8000')))


if __name__ == '__main__':
    main()
