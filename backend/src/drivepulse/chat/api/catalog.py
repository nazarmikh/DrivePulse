"""Bounded stored summaries and inspection of already-recorded trusted sources."""
import base64
import hashlib
import json
from drivepulse.storage.database import connect
from .store import ChatError


def drive_summaries(backend, *, limit=20, cursor=None, flagged=None, query='', drive_id=None):
    if not 1 <= limit <= 50 or len(query) > 100 or (cursor and len(cursor) > 200) or (drive_id and len(drive_id) > 200):
        raise ChatError('invalid_summary_query', 422)
    if flagged not in (None, 'true', 'false'):
        raise ChatError('invalid_summary_query', 422)
    binding = hashlib.sha256(json.dumps([backend.source_id, backend.demo_date, backend.stream_id,
        flagged, query, drive_id], separators=(',', ':')).encode()).hexdigest()[:16]
    after = None
    if cursor:
        try:
            raw = base64.b64decode(cursor + '=' * (-len(cursor) % 4), altchars=b'-_', validate=True)
            version, after, fingerprint = json.loads(raw)
            if type(version) is not int or version != 1 or not isinstance(after, str) or not 1 <= len(after) <= 200 or fingerprint != binding:
                raise ValueError()
            if base64.urlsafe_b64encode(raw).decode().rstrip('=') != cursor:
                raise ValueError()
        except (ValueError, TypeError, UnicodeError):
            raise ChatError('invalid_summary_cursor', 422) from None
    # Cursor references a member of this exact filtered population. Resolve its
    # complete sort key from immutable summary tables, without evidence loading.
    eligible = """WITH eligible AS (SELECT p.prediction_id,p.snapshot_id,
        f.drive_id COLLATE "C" AS drive_id, f.prediction_date,m.record AS metadata,d.record AS status,
        (m.record->>'serial_number') COLLATE "C" AS serial,
        CASE d.record->>'threshold_crossing' WHEN 'true' THEN 0 WHEN 'false' THEN 1 ELSE 2 END AS flag_rank
        FROM predictions p JOIN feature_snapshots f USING(snapshot_id)
        JOIN source_snapshots ss USING(snapshot_id)
        JOIN LATERAL (SELECT record FROM dataset_drive_metadata
            WHERE source_id=ss.source_id AND drive_id=f.drive_id AND observed_date<=f.prediction_date
            ORDER BY observed_date DESC LIMIT 1) m ON true
        LEFT JOIN alert_decisions d ON d.prediction_id=p.prediction_id AND d.stream_id=%s
        WHERE ss.source_id=%s AND f.prediction_date=%s::date
            AND (%s::text IS NULL OR f.drive_id=%s)
            AND (%s::text IS NULL OR d.record->>'threshold_crossing'=%s)
            AND (%s='' OR position(lower(%s) IN lower(m.record->>'serial_number'))>0
                OR position(lower(%s) IN lower(m.record->>'model'))>0)) """
    params = (backend.stream_id,backend.source_id,backend.demo_date,drive_id,drive_id,flagged,flagged,query,query,query)
    with connect(backend.repository.url) as conn:
        key = None
        if after:
            key = conn.execute(eligible + 'SELECT flag_rank,serial,drive_id FROM eligible WHERE drive_id=%s', (*params,after)).fetchone()
            if key is None:
                raise ChatError('invalid_summary_cursor',422)
        continuation = 'WHERE (flag_rank,serial,drive_id)>(%s,%s COLLATE "C",%s COLLATE "C") ' if key else ''
        extra = (key['flag_rank'],key['serial'],key['drive_id']) if key else ()
        rows = conn.execute(eligible + 'SELECT * FROM eligible ' + continuation +
            'ORDER BY flag_rank,serial,drive_id LIMIT %s', (*params,*extra,limit+1)).fetchall()
    items = [{'dataset_id':backend.source_id,'drive_id':row['drive_id'],'date':row['prediction_date'].isoformat(),
              'prediction_id':row['prediction_id'],'snapshot_id':row['snapshot_id'],
              'serial':row['serial'],'model':row['metadata']['model'],
              'threshold_crossing':None if row['status'] is None else row['status'].get('threshold_crossing'),
              'emitted_research_alert':None if row['status'] is None else row['status'].get('emitted_research_alert')}
             for row in rows[:limit]]
    next_cursor = None
    if len(rows)>limit:
        next_cursor=base64.urlsafe_b64encode(json.dumps([1,items[-1]['drive_id'],binding],separators=(',', ':')).encode()).decode().rstrip('=')
        if len(next_cursor)>200:
            raise ChatError('invalid_summary_cursor',422)
    return {'items':items,'next_cursor':next_cursor,'context_date':backend.demo_date,'selection_limit':10}


def inspect_source(evidence, citation):
    if citation.get('kind') == 'fleet_search':
        try:
            value = evidence.replay_fleet(citation)
        except (ValueError, KeyError, TypeError):
            raise ChatError('source_unavailable', 404) from None
        return {'title':'Fleet discovery · stored evidence',
                'body':json.dumps(value.model_dump(),ensure_ascii=False,indent=2),'reference':citation}
    if citation['kind'] == 'document':
        return {'title':citation['title'],'body':citation['excerpt'],'reference':citation}
    backend=evidence.backend
    if citation.get('source_id', backend.source_id) != backend.source_id:
        raise ChatError('source_unavailable', 404)
    if citation['kind'] == 'model_metadata' and citation.get('tool') == 'get_model_features':
        value = backend.model_features()
        if not value.found or value.model_version != citation['model_version'] or value.pipeline_version != citation['pipeline_version']:
            raise ChatError('source_unavailable', 404)
        return {'title': 'Model input features', 'body': json.dumps(value.model_dump(), ensure_ascii=False, indent=2), 'reference': citation}
    if citation['kind'] == 'model_metadata':
        value = backend.model_performance(citation.get('drive_model'))
        if not value.found or value.model_version != citation['model_version'] or value.research_policy_id != citation.get('research_policy_id'):
            raise ChatError('source_unavailable', 404)
        return {'title': 'Model scope and limitations', 'body': json.dumps(value.model_dump(), ensure_ascii=False, indent=2), 'reference': citation}
    stored=backend.repository.prediction(citation['drive_id'],citation.get('date',backend.demo_date),
        source_id=backend.source_id,stream_id=backend.stream_id,
        prediction_id=citation['prediction_id'],snapshot_id=citation['snapshot_id'])
    if not stored:
        raise ChatError('source_unavailable',404)
    p=stored['prediction']
    for key in ('model_sha256','pipeline_version','snapshot_sha256'):
        expected=stored['snapshot'].get(key) if key=='snapshot_sha256' else p.get(key)
        if key in citation and citation[key]!=expected:
            raise ChatError('source_unavailable',404)
    tool = citation.get('tool', 'get_prediction')
    parameters = citation.get('parameters', {})
    args = (p['drive_id'], p['prediction_date'])
    if tool == 'get_prediction':
        value = backend.failure_prediction(*args, snapshot_id=p['snapshot_id'])
        title = 'Prediction · uncalibrated score'
    elif tool == 'explain_prediction':
        if 'top_n' not in parameters:
            raise ChatError('source_parameters_unavailable', 409, 'This older source did not retain its requested contributor count. Its exact original result cannot be reconstructed.')
        value = backend.explain_prediction(*args, top_n=parameters['top_n'], snapshot_id=p['snapshot_id'])
        title = 'Feature contributions · raw log-odds'
    elif tool == 'get_smart_history':
        if not {'attributes','days'} <= parameters.keys():
            raise ChatError('source_parameters_unavailable', 409, 'This older source did not retain its requested attributes and window. Its exact original result cannot be reconstructed.')
        value = backend.smart_history(p['drive_id'], parameters['attributes'], parameters['days'], date=p['prediction_date'], snapshot_id=p['snapshot_id'])
        title = 'SMART history · stored raw measurements'
    elif tool == 'get_drive_evidence':
        value = backend.drive_evidence(*args, snapshot_id=p['snapshot_id'])
        title = 'Drive metadata and observed notes'
    else:
        raise ChatError('source_unavailable', 404)
    return {'title':title,
            'body':json.dumps(value.model_dump(),ensure_ascii=False,indent=2),'reference':citation}
