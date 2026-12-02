"""BM25 storage, guarded retrieval and persistent chat sources, without model calls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

import httpx
from mcp import Client
import numpy as np
import psycopg
import pytest

from drivepulse.knowledge.bm25 import BM25, BM25Index, INDEX_VERSION, RETRIEVAL, ingest
from drivepulse.knowledge.configuration import DEFAULT_INDEX_ID, configured_index, load_index
from drivepulse.knowledge.corpus import HARDWARE, digest, reviewed_corpus
from drivepulse.knowledge.backend import RetrievalBackend
from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.server import build_server
from drivepulse.storage.database import connect

CORPUS = Path(__file__).resolve().parents[2] / 'knowledge'


@pytest.fixture(scope='module')
def prepared(knowledge_database):
    counts = ingest(CORPUS, knowledge_database)
    return knowledge_database, BM25Index(knowledge_database), counts


def clone(prepared, identity):
    with connect(prepared[0]) as conn:
        conn.execute('INSERT INTO knowledge_indexes SELECT %s,record,sha256,chunk_count FROM knowledge_indexes WHERE index_id=%s', (identity, DEFAULT_INDEX_ID))
        conn.execute('INSERT INTO knowledge_chunks SELECT %s,chunk_id,record,sha256,embedding,embedding_sha256 FROM knowledge_chunks WHERE index_id=%s', (identity, DEFAULT_INDEX_ID))
    return BM25Index(prepared[0], index_id=identity)


def test_model_free_configuration_and_runtime(prepared, monkeypatch):
    import drivepulse.knowledge.embedding as embeddings
    monkeypatch.setattr(embeddings, 'Embedder', lambda *a: pytest.fail('BM25 loaded an embedding model'))
    assert configured_index({'DRIVEPULSE_DATABASE_URL': prepared[0], 'DRIVEPULSE_KNOWLEDGE_INDEX_ID': DEFAULT_INDEX_ID}) == (prepared[0], DEFAULT_INDEX_ID, None)
    index = load_index(prepared[0], DEFAULT_INDEX_ID, '/nonexistent/model')
    assert isinstance(index, BM25Index) and not hasattr(index, 'embedder')
    assert index.search('SHAP raw log odds').results
    index.close()


def test_repeat_import_preserves_all_records_and_has_no_vectors(prepared):
    assert prepared[2] == {'sources': 7, 'chunks': 41, 'inserted': 41, 'unchanged': 0}
    with connect(prepared[0]) as conn:
        before = conn.execute('SELECT * FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id', (DEFAULT_INDEX_ID,)).fetchall()
    assert all(r['embedding'] is None and r['embedding_sha256'] is None for r in before)
    assert ingest(CORPUS, prepared[0])['inserted'] == 0
    with connect(prepared[0]) as conn:
        assert before == conn.execute('SELECT * FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id', (DEFAULT_INDEX_ID,)).fetchall()


def test_atomic_preparation_rolls_back_partial_records(knowledge_database, monkeypatch):
    import drivepulse.knowledge.bm25 as module
    original = module.connect
    class Interrupted:
        def __init__(self, conn): self.conn, self.inserted = conn, 0
        def execute(self, statement, params=None):
            if statement.startswith('INSERT INTO knowledge_chunks'):
                self.inserted += 1
                if self.inserted == 4: raise RuntimeError('Injected interrupted preparation')
            return self.conn.execute(statement, params)
    @contextmanager
    def interrupted(url):
        with original(url) as conn: yield Interrupted(conn)
    monkeypatch.setattr(module, 'connect', interrupted)
    with pytest.raises(RuntimeError, match='Injected'):
        ingest(CORPUS, knowledge_database, index_id='interrupted-bm25')
    with connect(knowledge_database) as conn:
        assert conn.execute("SELECT count(*) AS n FROM knowledge_indexes WHERE index_id='interrupted-bm25'").fetchone()['n'] == 0
        assert conn.execute("SELECT count(*) AS n FROM knowledge_chunks WHERE index_id='interrupted-bm25'").fetchone()['n'] == 0


def test_concurrent_identical_imports_are_repeat_safe(knowledge_database):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ingest(CORPUS, knowledge_database, index_id='concurrent-bm25'), range(2)))
    assert sorted(r['inserted'] for r in results) == [0, 41]


def test_existing_vector_index_is_not_overwritten(prepared):
    from drivepulse.knowledge.index import ingest as vector_ingest, KnowledgeIndex
    class Fixed:
        metadata = {'model_id': 'test-unit-vector', 'dimensions': 2}
        def encode(self, texts): return np.tile([1., 0.], (len(texts), 1))
        def close(self): pass
    identity = 'preserved-vector'
    vector_ingest(CORPUS, prepared[0], Fixed(), index_id=identity)
    with connect(prepared[0]) as conn:
        before = conn.execute('SELECT * FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id', (identity,)).fetchall()
    with pytest.raises(ValueError, match='Conflicting immutable'):
        ingest(CORPUS, prepared[0], index_id=identity)
    assert len(KnowledgeIndex(prepared[0], Fixed(), index_id=identity)._rows()) == 41
    with connect(prepared[0]) as conn:
        assert before == conn.execute('SELECT * FROM knowledge_chunks WHERE index_id=%s ORDER BY chunk_id', (identity,)).fetchall()
    with pytest.raises(ValueError, match='Legacy MiniLM retrieval requires'):
        load_index(prepared[0], identity)


@pytest.mark.parametrize('corruption', ['text', 'configuration', 'count', 'vectors'])
def test_corruption_is_not_silently_accepted(prepared, corruption):
    identity = 'bad-bm25-' + corruption
    index = clone(prepared, identity)
    with connect(prepared[0]) as conn:
        if corruption == 'text':
            conn.execute("UPDATE knowledge_chunks SET record=jsonb_set(record,'{text}','\"corrupt\"') WHERE index_id=%s", (identity,))
        elif corruption == 'configuration':
            conn.execute("UPDATE knowledge_indexes SET record=record || '{\"extra\":true}' WHERE index_id=%s", (identity,))
        elif corruption == 'count':
            conn.execute('DELETE FROM knowledge_chunks WHERE index_id=%s AND chunk_id=(SELECT min(chunk_id) FROM knowledge_chunks WHERE index_id=%s)', (identity, identity))
        else:
            conn.execute("UPDATE knowledge_chunks SET embedding=%s,embedding_sha256=%s WHERE index_id=%s", (b'1234', 'a'*64, identity))
    with pytest.raises(ValueError, match='checksum|count|embeddings'):
        index.search('SMART raw units')


def test_half_an_embedding_pair_is_rejected_by_postgres(prepared):
    with pytest.raises(psycopg.errors.CheckViolation):
        with connect(prepared[0]) as conn:
            conn.execute('UPDATE knowledge_chunks SET embedding=%s WHERE index_id=%s', (b'1234', DEFAULT_INDEX_ID))


def test_same_configuration_is_required_even_with_a_valid_checksum(prepared):
    identity = 'changed-bm25-profile'
    clone(prepared, identity)
    with connect(prepared[0]) as conn:
        from psycopg.types.json import Jsonb
        record = conn.execute('SELECT record FROM knowledge_indexes WHERE index_id=%s', (identity,)).fetchone()['record']
        record['retrieval']['minimum_score'] = 0
        conn.execute('UPDATE knowledge_indexes SET record=%s,sha256=%s WHERE index_id=%s', (Jsonb(record), digest(record), identity))
    with pytest.raises(ValueError, match='Incompatible BM25'):
        load_index(prepared[0], identity)


@pytest.mark.parametrize('query,model', [
    ('Provide details for MG09', None), ('Explain SMART 250 raw', None),
    ('Give details for MG07 and MG08', None), ('Give Samsung NVMe specifications', None),
    ('MG08 capacity', HARDWARE[0]), ('Capacity', 'Unknown model'),
])
def test_hardware_and_identifier_guards(prepared, query, model):
    result = prepared[1].search(query, 5, model)
    assert result.no_relevant_results and not result.results


@pytest.mark.parametrize('query', ['SMART 197', 'What is SMART 197?', 'smart_197_pending_sectors_raw units'])
def test_concise_identifier_queries_resolve_the_requested_attribute(prepared, query):
    result = prepared[1].search(query, 1)
    assert result.results[0].chunk_id == 'drivepulse-feature-dictionary-v1:smart-197'


def test_overview_returns_manufacturer_sources_and_no_prediction_substitute(prepared):
    response = prepared[1].search('Provide details for mg07', 3)
    assert {p.chunk_id for p in response.results} == {
        'toshiba-mg07-manual-r02:model-table', 'toshiba-mg07-manual-r02:ambient-temperature', 'toshiba-mg07-manual-r02:workload'}
    assert all(p.hardware == [HARDWARE[0]] for p in response.results)


def test_topic_words_do_not_remove_the_shap_reference_contract(prepared):
    query = 'Which exact version and snapshot must accompany a saved feature explanation?'
    assert prepared[1].search(query).results[0].chunk_id == 'drivepulse-shap-contract-v1:exact-references'


@pytest.mark.parametrize('query', ['What is the current purchase price of an MG07 disk?',
                                  'What mounting screw torque in Nm is specified for MG07?'])
def test_missing_facts_return_explicit_empty_evidence(prepared, query):
    result = prepared[1].search(query)
    assert not result.results and result.no_relevant_results and 'bm25_cutoff' in result.reason


@pytest.mark.parametrize('top_k', [0, 11, True, 1.5])
def test_result_limits_are_enforced(prepared, top_k):
    with pytest.raises(ValueError, match='top_k'): prepared[1].search('SHAP raw log odds', top_k)


@pytest.mark.parametrize('query', ['', ' ', 'x'*513])
def test_query_limits_are_enforced(prepared, query):
    with pytest.raises(ValueError, match='query'): prepared[1].search(query)


def test_all_41_citations_remain_exact_and_resolvable(prepared):
    _, chunks, _ = reviewed_corpus(CORPUS)
    for chunk in chunks:
        assert prepared[1].resolve(chunk['chunk_id']) == chunk
    with pytest.raises(ValueError, match='Unknown citation'): prepared[1].resolve('invented')


def test_cli_preparation_search_and_resolution_need_no_model_directory(knowledge_database, tmp_path):
    env = os.environ.copy()
    for key in ['ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'DRIVEPULSE_EMBEDDING_DIR', 'DRIVEPULSE_KNOWLEDGE_INDEX', 'DRIVEPULSE_KNOWLEDGE_RETRIEVER']:
        env.pop(key, None)
    env.update(DRIVEPULSE_DATABASE_URL=knowledge_database, DRIVEPULSE_KNOWLEDGE_INDEX_ID='bm25-cli', PYTHONIOENCODING='utf-8')
    def command(operation, *args):
        completed = subprocess.run([sys.executable, '-m', 'drivepulse.knowledge', operation, '--corpus', str(CORPUS), *args],
                                   env=env, capture_output=True, text=True, timeout=30)
        assert completed.returncode == 0, completed.stderr
        return json.loads(completed.stdout)
    assert command('ingest')['inserted'] == 41
    assert command('ingest')['inserted'] == 0
    result = command('search', '--query', 'Provide details for MG07', '--top-k', '3')
    assert len(result['results']) == 3
    resolved = command('resolve', '--chunk-id', result['results'][0]['chunk_id'])
    assert resolved['text'] == result['results'][0]['passage']


async def test_mcp_and_http_chat_persist_inspectable_document_sources(prepared):
    from drivepulse.chat.api.context import EvidenceContext
    from drivepulse.chat.api.http import create_app
    from drivepulse.chat.api.service import ChatService
    from test_chat_api import FakeStream, terminal
    from fakes import reply, text, tool_use
    index = prepared[1]
    backend = RetrievalBackend(SampleBackend(), index)
    async with Client(build_server(backend)) as client:
        result = await client.call_tool('search_knowledge', {'query': 'Provide details for MG07', 'top_k': 3})
    assert not result.is_error and len(result.structured_content['results']) == 3
    fake = FakeStream([([], reply(tool_use('documents', 'search_knowledge', query='Provide details for MG07', top_k=3))),
                       (['Stored documentation is available.'], reply(text('Stored documentation is available.')))])
    service = ChatService(prepared[0], backend, lambda: fake, EvidenceContext(backend, index),
                          model='scripted-local', provider_mode='scripted')
    app = create_app(service)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://localhost') as client:
            chat = (await client.post('/conversations', json={})).json()['id']
            response = await client.post(f'/conversations/{chat}/messages', json={'request_id': str(uuid4()), 'text': 'Provide details for MG07', 'context': []})
            assert response.status_code == 202
            attempt = await terminal(client, response.json()['id'])
            assert attempt['status'] == 'completed' and len(attempt['sources']) == 3
            source = (await client.get(f"/attempts/{attempt['id']}/sources/0")).json()
            assert source['reference']['kind'] == 'document'
            assert source['body'] == index.resolve(attempt['sources'][0]['chunk_id'])['text']
            events = (await client.get(f"/attempts/{attempt['id']}/events")).text
            assert 'event: text_delta' in events and 'event: terminal' in events
            reopened = (await client.get('/conversations/' + chat)).json()
            assert reopened['messages'][0]['attempts'][0]['sources'] == attempt['sources']
    assert fake.closed
