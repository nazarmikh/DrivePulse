"""Bounded deterministic discovery over stored evidence; no model or outcome access."""
import base64
from collections import Counter, defaultdict
from datetime import date, timedelta
import hashlib
import json
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schemas import FleetSearch

FAMILIES = ('TOSHIBA MG07ACA14TA', 'TOSHIBA MG08ACA16TA')
MAX_POPULATION = 1000


def connect(url):
    from drivepulse.storage.database import connect as connection
    return connection(url)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


class SmartChange(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    attribute_id: int = Field(ge=1, le=255)
    direction: Literal['increased', 'decreased', 'unchanged', 'any'] = 'any'


class FleetQuery(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    drive_model: str | None = None
    flagged: Literal['any', 'flagged', 'unflagged', 'unknown'] = 'any'
    history: Literal['any', 'complete', 'incomplete'] = 'any'
    days: int = Field(default=30, ge=1, le=30)
    smart_changes: list[SmartChange] = Field(default_factory=list, max_length=2)
    order: Literal['score_desc', 'score_asc', 'change_desc', 'change_asc', 'serial'] = 'score_desc'
    limit: int = Field(default=5, ge=1, le=5)
    cursor: str | None = Field(default=None, max_length=1024)

    @model_validator(mode='after')
    def supported(self):
        if self.drive_model is not None and self.drive_model not in FAMILIES:
            raise ValueError('Unsupported hardware family; use an exact supported model name')
        if len({c.attribute_id for c in self.smart_changes}) != len(self.smart_changes):
            raise ValueError('SMART criteria must have distinct attribute IDs')
        if self.order.startswith('change_') and not self.smart_changes:
            raise ValueError('Change ordering requires a specified SMART attribute; it uses the first criterion')
        if self.smart_changes and self.days < 2:
            raise ValueError('Changes require at least two calendar days')
        return self


def parameters(**kwargs):
    return FleetQuery(**kwargs).model_dump()


def encode_cursor(value):
    return base64.urlsafe_b64encode(json.dumps(value, separators=(',', ':')).encode()).decode().rstrip('=')


def decode_cursor(value, binding, sizes):
    if value is None:
        return {family: 0 for family in sizes}
    try:
        raw = base64.b64decode(value + '=' * (-len(value) % 4), altchars=b'-_', validate=True)
        version, fingerprint, offsets = json.loads(raw)
        if (type(version) is not int or version != 1 or fingerprint != binding
            or not isinstance(offsets, dict) or offsets.keys() != sizes.keys()
            or any(type(n) is not int or not 0 <= n <= sizes[f] for f, n in offsets.items())
            or encode_cursor([version, fingerprint, offsets]) != value):
            raise ValueError()
        return offsets
    except (ValueError, TypeError, UnicodeError):
        raise ValueError('Invalid fleet cursor or changed criteria/population; restart the search') from None


def _number(value):
    if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
        raise ValueError('Stored SMART value is not a finite number or NULL')
    return value


def discover(backend, query):
    q = FleetQuery.model_validate(query)
    dataset = backend.dataset
    if dataset is None:
        return FleetSearch(available=False, reason='Fleet discovery requires a configured fixed-date dataset')
    end = date.fromisoformat(backend.demo_date)
    start = end - timedelta(days=q.days - 1)
    if start < dataset['visible_start'] or end > dataset['visible_end']:
        raise ValueError('Requested calendar window is outside the visible dataset; warm-up is excluded')
    # Bound work before loading telemetry; all joins are scoped to source/date/stream.
    with connect(backend.repository.url) as conn:
        conn.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY')
        rows = conn.execute('''SELECT p.record AS prediction,
            jsonb_build_object('snapshot_id',f.snapshot_id,'snapshot_sha256',f.snapshot_sha256) AS snapshot,
            m.record AS metadata, d.record AS decision FROM predictions p
            JOIN feature_snapshots f USING(snapshot_id) JOIN source_snapshots ss USING(snapshot_id)
            LEFT JOIN dataset_drive_metadata m ON m.source_id=ss.source_id AND m.drive_id=f.drive_id AND m.observed_date<=f.prediction_date
            LEFT JOIN alert_decisions d ON d.prediction_id=p.prediction_id AND d.stream_id=%s
            WHERE ss.source_id=%s AND f.prediction_date=%s::date
            ORDER BY f.drive_id,p.prediction_id LIMIT %s''',
            (backend.stream_id, backend.source_id, backend.demo_date, MAX_POPULATION+1)).fetchall()
        if len(rows) > MAX_POPULATION:
            raise ValueError('Configured population exceeds the bounded fleet-discovery capacity')
        ids = [r['prediction']['drive_id'] for r in rows]
        if len(ids) != len(set(ids)):
            raise ValueError('Ambiguous prediction versions in the fleet; select a single stored model context')
        observations = conn.execute('''SELECT drive_id,observation_date,record FROM telemetry
            WHERE source_id=%s AND drive_id=ANY(%s) AND observation_scope='visible'
            AND observation_date BETWEEN %s AND %s ORDER BY drive_id,observation_date''',
            (backend.source_id, ids, start, end)).fetchall()
    histories = defaultdict(dict)
    available = set()
    for observation in observations:
        histories[observation['drive_id']][observation['observation_date']] = observation['record']
        for key in observation['record']:
            if key.startswith('smart_') and key.endswith('_raw') and key[6:-4].isdigit():
                available.add(int(key[6:-4]))
    if any(c.attribute_id not in available for c in q.smart_changes):
        raise ValueError('Requested SMART attribute is unavailable in the visible population/window')
    # Bind pagination to the entire observed population as well as exact filter settings.
    population_hash = digest({'rows': rows, 'telemetry': [(o['drive_id'], o['observation_date'].isoformat(), o['record']) for o in observations]})
    criteria = q.model_dump(exclude={'cursor'})
    binding = digest([backend.source_id, backend.demo_date, backend.stream_id, criteria, population_hash])
    families = [q.drive_model] if q.drive_model else list(FAMILIES)
    populations = Counter()
    matches = {family: [] for family in families}
    unavailable = Counter()
    for row in rows:
        p, snapshot, metadata, decision = (row[k] for k in ('prediction', 'snapshot', 'metadata', 'decision'))
        if metadata is None or metadata.get('model') not in FAMILIES:
            raise ValueError('Fleet hardware metadata is missing or unsupported')
        family = metadata['model']
        if family not in families:
            continue
        populations[family] += 1
        score = _number(p['uncalibrated_score'])
        if score is None or not 0 <= score <= 1:
            raise ValueError('Invalid stored model score')
        flag = None if decision is None else decision.get('threshold_crossing')
        if flag is not None and type(flag) is not bool:
            raise ValueError('Invalid saved flag status')
        history = histories[p['drive_id']]
        missing = q.days - len(history)
        for condition in q.smart_changes:
            for reading in history.values():
                _number(reading.get(f'smart_{condition.attribute_id}_raw'))
        missing_values = {c.attribute_id: sum(history.get(start+timedelta(days=n), {}).get(f'smart_{c.attribute_id}_raw') is None for n in range(q.days)) for c in q.smart_changes}
        complete = missing == 0 and not any(missing_values.values())
        changes = []
        for condition in q.smart_changes:
            key = f'smart_{condition.attribute_id}_raw'
            before = _number(history.get(start, {}).get(key))
            after = _number(history.get(end, {}).get(key))
            if before is not None and after is not None:
                changes.append({'attribute_id': condition.attribute_id, 'before': before, 'after': after,
                                'delta': after-before, 'missing_values': missing_values[condition.attribute_id]})
        if q.flagged != 'any' and {'flagged': True, 'unflagged': False, 'unknown': None}[q.flagged] is not flag:
            continue
        if q.history != 'any' and complete != (q.history == 'complete'):
            continue
        if len(changes) != len(q.smart_changes):
            unavailable[family] += 1
            continue
        if any((c.direction == 'increased' and v['delta'] <= 0)
               or (c.direction == 'decreased' and v['delta'] >= 0)
               or (c.direction == 'unchanged' and v['delta'] != 0)
               for c, v in zip(q.smart_changes, changes)):
            continue
        matches[family].append({'dataset_id': backend.source_id, 'drive_id': p['drive_id'], 'date': backend.demo_date,
            'prediction_id': p['prediction_id'], 'snapshot_id': snapshot['snapshot_id'], 'serial': metadata['serial_number'],
            'uncalibrated_score': score, 'threshold': None if decision is None else decision.get('threshold'),
            'threshold_crossing': flag, 'observed_days': len(history), 'missing_days': missing,
            'history_complete': complete, 'changes': changes})
    sizes = {family: len(items) for family, items in matches.items()}
    offsets = decode_cursor(q.cursor, binding, sizes)
    groups = []
    following = {}
    for family, items in matches.items():
        def key(item):
            if q.order.startswith('score_'):
                primary = item['uncalibrated_score'] * (-1 if q.order.endswith('desc') else 1)
            elif q.order.startswith('change_'):
                primary = item['changes'][0]['delta'] * (-1 if q.order.endswith('desc') else 1)
            else:
                primary = 0
            return primary, item['serial'], item['drive_id'], item['prediction_id']
        items.sort(key=key)
        flags = Counter(item['threshold_crossing'] for item in items)
        offset = offsets[family]
        following[family] = min(offset+q.limit, len(items))
        groups.append({'drive_model': family, 'population_count': populations[family], 'matching_count': len(items),
            'flagged_count': flags[True], 'unflagged_count': flags[False], 'unknown_flag_count': flags[None],
            'incomplete_history_count': sum(not i['history_complete'] for i in items),
            'unavailable_change_count': unavailable[family], 'items': items[offset:offset+q.limit]})
    cursor = encode_cursor([1, binding, following]) if any(following[f] < sizes[f] for f in sizes) else None
    return FleetSearch(available=True, source_id=backend.source_id, date=backend.demo_date, stream_id=backend.stream_id,
        window_start=start.isoformat(), window_end=end.isoformat(), expected_days=q.days, criteria=criteria,
        population_count=sum(populations.values()), matching_count=sum(sizes.values()), groups=groups,
        next_cursor=cursor, population_sha256=population_hash)
