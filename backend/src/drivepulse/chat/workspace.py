"""Explicit local live-workspace setup. Preparation/check never call the LLM."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[4]


class WorkspaceError(ValueError):
    pass


def configuration(path):
    path = Path(path).resolve()
    if not path.is_file():
        raise WorkspaceError('Create backend/.env from backend/.env.live.example first')
    values = {k:v for k,v in dotenv_values(path, interpolate=False).items() if v is not None}
    from drivepulse.knowledge.configuration import configured_index
    try:
        configured_index(values)
    except ValueError as error:
        raise WorkspaceError(str(error)) from None
    required = ('DRIVEPULSE_DATABASE_URL','DRIVEPULSE_KNOWLEDGE_INDEX_ID')
    if any(not values.get(k) for k in required):
        raise WorkspaceError('Set an explicit database and knowledge index ID')
    from psycopg.conninfo import conninfo_to_dict
    host = conninfo_to_dict(values['DRIVEPULSE_DATABASE_URL']).get('host')
    if host not in ('127.0.0.1','localhost','::1'):
        raise WorkspaceError('The presentation workspace requires a loopback PostgreSQL database')
    if values.get('LLM_MODEL','claude-haiku-5-5') != 'claude-haiku-5-5':
        raise WorkspaceError('The acceptance budget is priced for claude-haiku-5-5 only')
    for k in ('DRIVEPULSE_EMBEDDING_DIR',):
        if not values.get(k):
            continue
        p = Path(values[k]).expanduser()
        values[k] = str((path.parent/p).resolve() if not p.is_absolute() else p.resolve())
    from drivepulse.chat.api.spending import project_ledger_path
    values['DRIVEPULSE_SPEND_LEDGER'] = str(project_ledger_path())
    values['DRIVEPULSE_SPEND_LIMIT_USD'] = '2'
    return values


def context(values):
    from drivepulse.storage.repository import PredictionRepository
    from drivepulse.prediction.demo import DATASET_ID, DEMO_DATE
    repository = PredictionRepository(values['DRIVEPULSE_DATABASE_URL'])
    dataset = repository.dataset(DATASET_ID)
    if dataset is None:
        raise WorkspaceError('Demo not imported; run prepare first')
    # Read the exact persisted policy stream, not a hard-coded ID or a new cooldown.
    from drivepulse.storage.database import connect
    with connect(repository.url) as c:
        streams = c.execute('SELECT stream_id FROM alert_streams WHERE source_id=%s',(DATASET_ID,)).fetchall()
    if len(streams) != 1:
        raise WorkspaceError('Expected one exact saved demo alert stream')
    return dict(DRIVEPULSE_SOURCE_ID=DATASET_ID,DRIVEPULSE_DEMO_DATE=str(DEMO_DATE),DRIVEPULSE_ALERT_STREAM_ID=streams[0]['stream_id'])


def check(values):
    from drivepulse.storage.database import connect
    refs = context(values)
    with connect(values['DRIVEPULSE_DATABASE_URL']) as c:
        row = c.execute("""SELECT count(*) AS predictions, count(e.explanation_id) AS explanations
            FROM predictions p JOIN feature_snapshots f USING(snapshot_id)
            JOIN source_snapshots ss USING(snapshot_id) LEFT JOIN prediction_explanations e USING(prediction_id)
            WHERE ss.source_id=%s AND f.prediction_date=%s""",(refs['DRIVEPULSE_SOURCE_ID'],refs['DRIVEPULSE_DEMO_DATE'])).fetchone()
    if row['predictions'] != 266 or row['explanations'] != 266:
        raise WorkspaceError('Expected 266 predictions and 266 stored explanations; run prepare first')
    from drivepulse.chat.api.__main__ import load_knowledge
    from drivepulse.knowledge.corpus import reviewed_corpus
    index = load_knowledge(values['DRIVEPULSE_DATABASE_URL'],values['DRIVEPULSE_KNOWLEDGE_INDEX_ID'],values.get('DRIVEPULSE_EMBEDDING_DIR'))
    try:
        _,chunks,fingerprint = reviewed_corpus(ROOT/'knowledge')
        if index.configuration['corpus_sha256'] != fingerprint or len(index._rows()) != len(chunks):
            raise WorkspaceError('Retrieval index differs from the current reviewed corpus; build a new version')
        if not index.search('SHAP raw log odds',3).results:
            raise WorkspaceError('Reviewed-document retrieval returned no readiness evidence')
    finally:
        from drivepulse.knowledge.configuration import close_index
        close_index(index)
    from drivepulse.chat.api.spending import SpendingLedger
    ledger = SpendingLedger(values['DRIVEPULSE_SPEND_LEDGER'],values.get('DRIVEPULSE_SPEND_LIMIT_USD','2'))
    return dict(**row,passages=len(chunks),api_key_present=bool(values.get('ANTHROPIC_API_KEY','').strip()),budget=ledger.status())


def prepare(values):
    from drivepulse.storage.database import migrate
    from drivepulse.storage.repository import PredictionRepository
    from drivepulse.prediction.demo import DATASET_ROOT
    migrate(values['DRIVEPULSE_DATABASE_URL'])
    result = PredictionRepository(values['DRIVEPULSE_DATABASE_URL']).import_demo(DATASET_ROOT)
    from drivepulse.prediction.explanations import prepare as explain
    explanations = explain(values['DRIVEPULSE_DATABASE_URL'])
    # Preparation is explicit and isolated from provider configuration.
    env = os.environ.copy()
    env.pop('ANTHROPIC_API_KEY',None)
    env.pop('DRIVEPULSE_KNOWLEDGE_INDEX',None)
    env['DRIVEPULSE_DATABASE_URL'] = values['DRIVEPULSE_DATABASE_URL']
    command = [sys.executable,'-m','drivepulse.knowledge','ingest','--corpus',str(ROOT/'knowledge'),
               '--index-id',values['DRIVEPULSE_KNOWLEDGE_INDEX_ID'],
               '--retriever',values.get('DRIVEPULSE_KNOWLEDGE_RETRIEVER','bm25')]
    if values.get('DRIVEPULSE_EMBEDDING_DIR'):
        command += ['--model-dir',values['DRIVEPULSE_EMBEDDING_DIR']]
    result_index = subprocess.run(command,env=env,capture_output=True,text=True)
    if result_index.returncode:
        raise WorkspaceError('Knowledge preparation failed; verify migrations and use a new versioned index ID; legacy MiniLM also needs prepared model files')
    return dict(imported=result,explanations=explanations,index=json.loads(result_index.stdout))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['prepare','check','serve','frontend','budget'])
    parser.add_argument('--env-file',default=str(ROOT/'backend/.env'))
    parser.add_argument('--live',action='store_true',help='Explicitly allow a live-provider server; startup sends no request')
    args = parser.parse_args(argv)
    try:
        values = configuration(args.env_file)
        if args.command == 'prepare':
            print(json.dumps(prepare(values),default=str,indent=2))
        elif args.command == 'check':
            print(json.dumps(check(values),indent=2))
        elif args.command == 'budget':
            from drivepulse.chat.api.spending import SpendingLedger
            print(json.dumps(SpendingLedger(values['DRIVEPULSE_SPEND_LEDGER'],values.get('DRIVEPULSE_SPEND_LIMIT_USD','2')).status(),indent=2))
        elif args.command == 'frontend':
            # The browser receives only non-secret connection/mode settings.
            print(json.dumps(dict(NEXT_PUBLIC_DRIVEPULSE_API_URL='http://127.0.0.1:'+values.get('DRIVEPULSE_CHAT_PORT','8002'),
                                  NEXT_PUBLIC_DRIVEPULSE_PROVIDER='anthropic',NEXT_PUBLIC_DRIVEPULSE_FIXTURES='0',
                                  PORT=values.get('DRIVEPULSE_FRONTEND_PORT','3002'))))
        else:
            if not args.live:
                raise WorkspaceError('Live startup requires --live; the scripted launcher remains keyless')
            if not values.get('ANTHROPIC_API_KEY','').strip():
                raise WorkspaceError('Add ANTHROPIC_API_KEY privately in backend/.env; do not paste it into chat')
            readiness = check(values)
            if readiness['budget']['blocked']:
                raise WorkspaceError('An earlier paid call has unresolved usage; reconcile the existing ledger before continuing')
            os.environ.update(values,**context(values),DRIVEPULSE_CHAT_PROVIDER='anthropic')
            from drivepulse.chat.api.__main__ import main as serve
            serve()
    except Exception as error:
        # Database/provider exceptions may contain credentials; never echo them.
        if isinstance(error, WorkspaceError):
            raise SystemExit(str(error)) from None
        raise SystemExit('Local preparation failed. Check Docker, private configuration and dependencies; no credentials are printed.') from None


if __name__ == '__main__':
    main()
