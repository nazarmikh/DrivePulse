"""Explicit PostgreSQL index identity; credentials are never included in errors."""
import re

DEFAULT_INDEX_ID = 'reviewed-v3'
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
    if not url or not model_dir:
        raise ValueError('PostgreSQL retrieval needs DRIVEPULSE_DATABASE_URL, DRIVEPULSE_KNOWLEDGE_INDEX_ID and DRIVEPULSE_EMBEDDING_DIR')
    return url, index_id, model_dir


def load_index(database_url, index_id, model_dir):
    """Serving never migrates, ingests, downloads artifacts or silently chooses an index."""
    from pathlib import Path
    from .embedding import Embedder
    from .index import KnowledgeIndex
    validate_index_id(index_id)
    if not database_url or not model_dir:
        raise ValueError('Set an explicit PostgreSQL database and prepared embedding directory')
    embedder = None
    try:
        embedder = Embedder(Path(model_dir).expanduser().resolve())
        index = KnowledgeIndex(database_url, embedder, index_id=index_id)
        index._rows()  # Fail startup on incomplete/corrupt prepared evidence, without writes.
        return index
    except Exception as error:
        if embedder is not None:
            embedder.close()
        # PostgreSQL exceptions can contain private connection details.
        if isinstance(error, ValueError):
            raise ValueError(str(error)) from None
        raise ValueError('Cannot read PostgreSQL knowledge index; check the private database settings, migrations and prepared index; see knowledge/README.md') from None
