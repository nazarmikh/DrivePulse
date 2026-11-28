"""Explicit PostgreSQL index identity; credentials are never included in errors."""
import re

DEFAULT_INDEX_ID = 'reviewed-bm25-v1'
LEGACY_INDEX_ID = 'reviewed-v3'
INDEX_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')


def validate_index_id(value):
    if not isinstance(value, str) or not INDEX_ID.fullmatch(value):
        raise ValueError('Knowledge index ID must contain 1..128 letters, digits, dots, underscores or hyphens; it is not a file path')
    return value


def configured_index(environ):
    """None means deliberately disabled; reject stale SQLite configuration explicitly."""
    if environ.get('DRIVEPULSE_KNOWLEDGE_INDEX'):
        raise ValueError('SQLite retrieval paths are no longer supported; migrate and ingest into PostgreSQL, then replace DRIVEPULSE_KNOWLEDGE_INDEX with DRIVEPULSE_KNOWLEDGE_INDEX_ID; see knowledge/README.md')
    index_id = environ.get('DRIVEPULSE_KNOWLEDGE_INDEX_ID')
    if not index_id:
        return None
    validate_index_id(index_id)
    url, model_dir = environ.get('DRIVEPULSE_DATABASE_URL'), environ.get('DRIVEPULSE_EMBEDDING_DIR')
    if not url:
        raise ValueError('PostgreSQL retrieval needs DRIVEPULSE_DATABASE_URL and DRIVEPULSE_KNOWLEDGE_INDEX_ID')
    return url, index_id, model_dir


def index_profile(database_url, index_id):
    from drivepulse.storage.database import connect
    from .corpus import digest
    with connect(database_url) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        row = conn.execute('SELECT record,sha256 FROM knowledge_indexes WHERE index_id=%s', (index_id,)).fetchone()
    if row is None:
        raise ValueError('Knowledge index not prepared; run migrations and explicit knowledge ingest')
    if digest(row['record']) != row['sha256']:
        raise ValueError('Stored index configuration checksum mismatch')
    return row['record'].get('index_version')


def close_index(index):
    close = getattr(index, 'close', None)
    if close is not None:
        close()
    elif getattr(index, 'embedder', None) is not None:
        index.embedder.close()


def load_index(database_url, index_id, model_dir=None):
    """Serving never migrates, ingests, downloads artifacts or silently chooses an index."""
    validate_index_id(index_id)
    if not database_url:
        raise ValueError('Set an explicit PostgreSQL database')
    embedder = None
    try:
        profile = index_profile(database_url, index_id)
        from .bm25 import BM25Index, INDEX_VERSION as BM25_VERSION
        from .index import KnowledgeIndex, INDEX_VERSION as LEGACY_VERSION
        if profile == BM25_VERSION:
            index = BM25Index(database_url, index_id=index_id)
        elif profile == LEGACY_VERSION:
            if not model_dir:
                raise ValueError('Legacy MiniLM retrieval requires DRIVEPULSE_EMBEDDING_DIR; BM25 indexes do not')
            from pathlib import Path
            from .embedding import Embedder
            embedder = Embedder(Path(model_dir).expanduser().resolve())
            index = KnowledgeIndex(database_url, embedder, index_id=index_id)
        else:
            raise ValueError('Unsupported knowledge index version')
        index._rows()  # Fail startup on incomplete/corrupt prepared evidence, without writes.
        return index
    except Exception as error:
        if embedder is not None:
            embedder.close()
        # PostgreSQL exceptions can contain private connection details.
        if isinstance(error, ValueError):
            raise ValueError(str(error)) from None
        raise ValueError('Cannot read PostgreSQL knowledge index; check the private database settings, migrations and prepared index; see knowledge/README.md') from None
