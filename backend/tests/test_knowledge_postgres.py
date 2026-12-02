"""Storage upgrades, version isolation, atomic preparation and portable CLI setup."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock
from uuid import uuid4

import numpy as np
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
import pytest

from drivepulse.knowledge.configuration import configured_index, load_index, validate_index_id
from drivepulse.knowledge.corpus import digest
from drivepulse.knowledge.index import KnowledgeIndex, ingest, read_connection
from drivepulse.storage.database import connect, migrate
from test_knowledge_retrieval import CORPUS, prepared, embedder


def clone(prepared, index_id):
    with connect(prepared[0]) as conn:
        conn.execute("INSERT INTO knowledge_indexes SELECT %s,record,sha256,chunk_count FROM knowledge_indexes WHERE index_id='reviewed-v3'", (index_id,))
        conn.execute("INSERT INTO knowledge_chunks SELECT %s,chunk_id,record,sha256,embedding,embedding_sha256 FROM knowledge_chunks WHERE index_id='reviewed-v3'", (index_id,))
    return KnowledgeIndex(prepared[0], prepared[1].embedder, index_id=index_id)


@pytest.mark.parametrize('index_id', ['', '../index.sqlite3', 'with spaces', 'a'*129, None])
def test_file_paths_and_invalid_index_identifiers_are_rejected(index_id):
    with pytest.raises(ValueError, match='not a file path'):
        validate_index_id(index_id)


def test_optional_retrieval_rejects_stale_or_partial_configuration():
    assert configured_index({}) is None
    with pytest.raises(ValueError, match='SQLite retrieval paths'):
        configured_index({'DRIVEPULSE_KNOWLEDGE_INDEX':'old.sqlite3'})
    with pytest.raises(ValueError, match='needs DRIVEPULSE_DATABASE_URL'):
        configured_index({'DRIVEPULSE_KNOWLEDGE_INDEX_ID':'reviewed-v3'})
    settings={'DRIVEPULSE_DATABASE_URL':'private-db','DRIVEPULSE_KNOWLEDGE_INDEX_ID':'reviewed-v3','DRIVEPULSE_EMBEDDING_DIR':'prepared-model'}
    assert configured_index(settings)==('private-db','reviewed-v3','prepared-model')


def test_index_id_and_unknown_indexes_are_isolated(prepared):
    other=clone(prepared,'another-version')
    assert other.resolve('toshiba-mg07-manual-r02:model-table')==prepared[1].resolve('toshiba-mg07-manual-r02:model-table')
    with connect(prepared[0]) as conn:
        conn.execute("DELETE FROM knowledge_chunks WHERE index_id='another-version'")
    with pytest.raises(ValueError, match='passage count'):
        other.search('MG07 capacity')
    assert prepared[1].search('MG07 capacity').results
    with pytest.raises(ValueError,match='not prepared'):
        KnowledgeIndex(prepared[0],prepared[1].embedder,index_id='absent')
    with connect(prepared[0]) as conn:
        assert conn.execute("SELECT count(*) AS n FROM knowledge_indexes WHERE index_id='absent'").fetchone()['n']==0


@pytest.mark.parametrize('corruption',['passage','vector','nonfinite-vector','configuration'])
def test_integrity_checks_remain_explicit(prepared,corruption):
    index=clone(prepared,'corrupt-'+corruption)
    with connect(prepared[0]) as conn:
        if corruption=='configuration':
            conn.execute("UPDATE knowledge_indexes SET record=record || '{\"extra\":true}' WHERE index_id=%s",(index.index_id,))
        elif corruption=='passage':
            conn.execute("UPDATE knowledge_chunks SET record=jsonb_set(record,'{text}','\"corrupt\"') WHERE index_id=%s",(index.index_id,))
        else:
            vector=np.zeros(384,dtype='<f4')
            if corruption=='nonfinite-vector':vector[0]=np.nan
            blob=vector.tobytes()
            conn.execute("UPDATE knowledge_chunks SET embedding=%s,embedding_sha256=%s WHERE index_id=%s",(blob,hashlib.sha256(blob).hexdigest(),index.index_id))
    with pytest.raises(ValueError,match='checksum|Invalid stored embedding'):
        index.search('SMART raw units')


def test_partial_insertion_rolls_back_configuration_and_chunks(knowledge_database,embedder,monkeypatch):
    import drivepulse.knowledge.index as module
    original=module.connect
    class Fault:
        def __init__(self,conn):self.conn,self.count=conn,0
        def execute(self,query,params=None):
            if query.startswith('INSERT INTO knowledge_chunks'):
                self.count+=1
                if self.count==8:raise RuntimeError('Injected interruption after seven passages')
            return self.conn.execute(query,params)
    @contextmanager
    def interrupted(url):
        with original(url) as conn:yield Fault(conn)
    monkeypatch.setattr(module,'connect',interrupted)
    with pytest.raises(RuntimeError,match='after seven passages'):
        ingest(CORPUS,knowledge_database,embedder,index_id='interrupted')
    with connect(knowledge_database) as conn:
        assert conn.execute("SELECT count(*) AS n FROM knowledge_indexes WHERE index_id='interrupted'").fetchone()['n']==0
        assert conn.execute("SELECT count(*) AS n FROM knowledge_chunks WHERE index_id='interrupted'").fetchone()['n']==0


def test_concurrent_identical_preparation_serializes_to_one_import(knowledge_database,embedder):
    class FixedEmbedding:
        metadata=embedder.metadata
        def __init__(self):self.calls=0;self.lock=Lock()
        def encode(self,texts):
            with self.lock:self.calls+=1
            values=np.zeros((len(texts),384),dtype='<f4');values[:,0]=1
            return values
    worker=FixedEmbedding()
    def prepare(_):return ingest(CORPUS,knowledge_database,worker,index_id='concurrent')
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(prepare,range(2)))
    assert sorted(r['inserted'] for r in results)==[0,41]
    assert worker.calls==1
    assert len(KnowledgeIndex(knowledge_database,worker,index_id='concurrent')._rows())==41


def test_read_connections_cannot_change_index_records(prepared):
    with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
        with read_connection(prepared[0]) as conn:
            conn.execute("DELETE FROM knowledge_chunks WHERE index_id='reviewed-v3'")
    assert len(prepared[1]._rows())==41


def test_failed_runtime_load_closes_worker_and_redacts_connection_errors(monkeypatch):
    import drivepulse.knowledge.embedding as embeddings
    import drivepulse.knowledge.index as indexes
    worker=type('Worker',(),{'close':lambda self:setattr(self,'closed',True),'closed':False})()
    monkeypatch.setattr(embeddings,'Embedder',lambda _:worker)
    import drivepulse.knowledge.configuration as configuration
    monkeypatch.setattr(configuration, 'index_profile', lambda *a: indexes.INDEX_VERSION)
    def fail(*args,**kwargs):raise psycopg.OperationalError('postgresql://user:private-password@localhost')
    monkeypatch.setattr(indexes,'KnowledgeIndex',fail)
    with pytest.raises(ValueError,match='Cannot read PostgreSQL') as error:
        load_index('private-url','reviewed-v3','model')
    assert worker.closed and 'private-password' not in str(error.value)


def test_knowledge_cli_ingest_repeat_search_and_resolve(knowledge_database):
    env=os.environ.copy()
    for key in ('ANTHROPIC_API_KEY','OPENAI_API_KEY','DRIVEPULSE_KNOWLEDGE_INDEX'):
        env.pop(key,None)
    env['DRIVEPULSE_DATABASE_URL']=knowledge_database
    env['PYTHONIOENCODING']='utf-8'
    model=Path(os.environ.get('DRIVEPULSE_TEST_EMBEDDING_DIR',CORPUS/'processed/model'))
    def command(operation,*arguments):
        result=subprocess.run([sys.executable,'-m','drivepulse.knowledge',operation,'--index-id','cli-verified',
                               '--corpus',str(CORPUS),'--retriever','minilm','--model-dir',str(model),*arguments],
                              env=env,capture_output=True,text=True,encoding='utf-8',timeout=60)
        assert result.returncode==0,result.stderr
        return json.loads(result.stdout)
    assert command('ingest')['inserted']==41
    assert command('ingest')['inserted']==0
    search=command('search','--query','Provide details for mg07','--top-k','3')
    assert len(search['results'])==3
    chunk=command('resolve','--chunk-id',search['results'][0]['chunk_id'])
    assert chunk['text']==search['results'][0]['passage']


def test_additive_upgrade_preserves_chat_and_existing_migration_bytes():
    base=os.environ['DRIVEPULSE_TEST_DATABASE_URL']
    schema='upgrade_'+uuid4().hex
    with psycopg.connect(base,autocommit=True) as conn:
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
    url=make_conninfo(base,options=f'-c search_path={schema}')
    directory=Path(__import__('drivepulse.storage.database',fromlist=['migrate']).__file__).parent/'migrations'
    try:
        with connect(url) as conn:
            conn.execute('CREATE TABLE schema_migrations (name text PRIMARY KEY, sha256 text NOT NULL)')
            for path in sorted(directory.glob('00[1-4]*.sql')):
                body=path.read_bytes();conn.execute(body.decode())
                conn.execute('INSERT INTO schema_migrations VALUES (%s,%s)',(path.name,hashlib.sha256(body).hexdigest()))
            chat,message=uuid4(),uuid4()
            conn.execute("INSERT INTO chat_conversations(id,title) VALUES (%s,'Preserved conversation')",(chat,))
            conn.execute("INSERT INTO chat_messages(id,conversation_id,ordinal,request_id,text,context) VALUES (%s,%s,1,%s,'Preserved question','[]')",(message,chat,uuid4()))
            before=conn.execute('SELECT * FROM chat_messages').fetchall()
            old_migrations=conn.execute('SELECT * FROM schema_migrations ORDER BY name').fetchall()
        migrate(url);migrate(url)
        with connect(url) as conn:
            assert conn.execute('SELECT * FROM chat_messages').fetchall()==before
            assert conn.execute("SELECT * FROM schema_migrations WHERE name<'005' ORDER BY name").fetchall()==old_migrations
            assert conn.execute('SELECT count(*) AS n FROM knowledge_indexes').fetchone()['n']==0
    finally:
        with psycopg.connect(base,autocommit=True) as conn:
            conn.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(sql.Identifier(schema)))
