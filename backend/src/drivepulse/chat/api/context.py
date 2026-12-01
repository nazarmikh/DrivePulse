"""Exact server-owned selected context and citations, separate from generated prose."""
import json
from pydantic import BaseModel, ConfigDict, Field
from .store import ChatError


class Selection(BaseModel):
    model_config = ConfigDict(extra='forbid')
    dataset_id: str = Field(min_length=1, max_length=200)
    drive_id: str = Field(min_length=1, max_length=200)
    date: str = Field(pattern=r'^\d{4}-\d{2}-\d{2}$')
    prediction_id: str = Field(min_length=1, max_length=200)
    snapshot_id: str = Field(min_length=1, max_length=200)


class EvidenceContext:
    def __init__(self, backend, knowledge=None):
        self.backend, self.knowledge = backend, knowledge

    def validate(self, selected):
        result = []
        if len({s.drive_id for s in selected}) != len(selected):
            raise ChatError('invalid_context', 422)
        for s in selected:
            if s.dataset_id != self.backend.source_id or not self.backend.dataset:
                raise ChatError('invalid_context', 422)
            try:
                day = self.backend._date(s.date)
                stored = self.backend.repository.prediction(s.drive_id, day, source_id=s.dataset_id,
                    stream_id=self.backend.stream_id, prediction_id=s.prediction_id, snapshot_id=s.snapshot_id)
            except ValueError:
                raise ChatError('invalid_context', 422) from None
            if stored is None:
                raise ChatError('invalid_context', 422)
            p = stored['prediction']
            result.append({**s.model_dump(), 'model_sha256': p['model_sha256'],
                           'pipeline_version': p['pipeline_version']})
        return result

    def check_tool(self, name, arguments, allowed):
        if 'drive_id' not in arguments:
            return arguments
        keys = ('dataset_id', 'drive_id', 'date', 'prediction_id', 'snapshot_id',
                'model_sha256', 'pipeline_version')
        # Deduplicate repeated selections, but retain distinct model/prediction contexts.
        contexts = {tuple(c[k] for k in keys): c for c in allowed}
        matches = [c for c in contexts.values()
                   if c['dataset_id'] == self.backend.source_id
                   and c['drive_id'] == arguments['drive_id']
                   and arguments.get('date') in (None, c['date'])
                   and arguments.get('snapshot_id') in (None, c['snapshot_id'])]
        if not matches:
            raise ValueError('Tool context is outside this conversation: no matching validated drive/date/snapshot reference')
        if len(matches) != 1:
            raise ValueError('Ambiguous conversation context: specify an exact date and snapshot_id; do not choose a snapshot implicitly')
        c = matches[0]
        return {**arguments, 'date': c['date'], 'snapshot_id': c['snapshot_id']}

    def discovery_contexts(self, citation):
        """Only server-persisted fleet citations, never generated text, grant follow-ups."""
        if citation.get('kind') != 'fleet_search':
            return []
        if citation.get('source_id') != self.backend.source_id or citation.get('stream_id') != self.backend.stream_id:
            raise ValueError('Discovery source/stream does not match this backend')
        # Replay validates criteria, ordering, page membership and immutable evidence.
        value = self.replay_fleet(citation)
        references = []
        for group in value.groups:
            for item in group.items:
                selected = Selection(**{k:getattr(item, k) for k in Selection.model_fields})
                validated = self.validate([selected])[0]
                references.append({**validated, 'serial': item.serial, 'drive_model': group.drive_model})
        if 'discoveries' in citation and citation['discoveries'] != references:
            raise ValueError('Stored discovery references do not match the verified result page')
        return references

    def replay_fleet(self, citation):
        from drivepulse.mcp.fleet import digest, parameters
        if citation.get('source_id') != self.backend.source_id or citation.get('stream_id') != self.backend.stream_id:
            raise ValueError('Fleet source/stream mismatch')
        value = self.backend.find_drives(**parameters(**citation['parameters']))
        if not value.available or digest(value.model_dump()) != citation['result_sha256']:
            raise ValueError('Fleet evidence changed or is unavailable; run a new search')
        return value

    def citations(self, call):
        if call.is_error:
            return []
        try:
            value = json.loads(call.result)
        except (ValueError, TypeError):
            return []
        if call.name == 'find_drives' and value.get('available'):
            from drivepulse.mcp.fleet import digest, parameters
            criteria = parameters(**call.arguments)
            authoritative = self.backend.find_drives(**criteria)
            if digest(value) != digest(authoritative.model_dump()):
                raise ValueError('Unresolved fleet source reference')
            citation = {'kind': 'fleet_search', 'tool': call.name, 'title': 'Fleet discovery · stored evidence',
                'source_id': self.backend.source_id, 'stream_id': self.backend.stream_id,
                'date': self.backend.demo_date, 'parameters': criteria, 'result_sha256': digest(value)}
            # Keep only exact page references in full conversation history, not raw telemetry.
            citation['discoveries'] = self.discovery_contexts(citation)
            return [citation]
        if call.name == 'search_knowledge' and self.knowledge:
            citations = []
            for p in value.get('results', []):
                c = self.knowledge.resolve(p['chunk_id'])
                if p['passage'] != c['text'] or p['source_id'] != c['source']['source_id']:
                    raise ValueError('Unresolved source reference')
                citations.append({'kind': 'document', 'chunk_id': c['chunk_id'], 'source_id': c['source']['source_id'],
                    'title': c['source']['title'], 'section': c['section'], 'page': c['page'],
                    'url': c['source']['url'], 'local_reference': c['source']['local_reference'],
                    'version': c['source']['version'], 'hardware': c['source']['hardware'],
                    'excerpt': c['text'], 'document_sha256': c['source']['document_sha256'],
                    'corpus_sha256': self.knowledge.configuration['corpus_sha256']})
            return citations
        if call.name == 'get_model_performance' and value.get('found') and getattr(self.backend, 'source_id', None):
            return [{'kind': 'model_metadata', 'tool': call.name, 'source_id': self.backend.source_id,
                'drive_model': call.arguments.get('drive_model'), 'model_version': value['model_version'],
                'research_policy_id': value.get('research_policy_id')}]
        if call.name == 'get_model_features' and value.get('found') and getattr(self.backend, 'source_id', None):
            return [{'kind': 'model_metadata', 'tool': call.name, 'source_id': self.backend.source_id,
                'model_version': value['model_version'], 'pipeline_version': value['pipeline_version']}]
        if value.get('found') and value.get('prediction_id') and value.get('snapshot_id'):
            # Persist bounded replay parameters, never model-generated labels or arbitrary arguments.
            parameters = {}
            if call.name == 'explain_prediction':
                parameters = {'top_n': int(call.arguments.get('top_n', 5))}
            elif call.name == 'get_smart_history':
                parameters = {'attributes': [int(a) for a in call.arguments['attributes']], 'days': int(call.arguments.get('days', 30))}
            citation = {'kind': 'stored_evidence', 'tool': call.name, 'parameters': parameters,
                **{k: value[k] for k in ('drive_id','source_id','prediction_id','snapshot_id','date',
                    'model_sha256','pipeline_version','snapshot_sha256') if k in value}}
            if 'source_id' not in citation and getattr(self.backend, 'source_id', None):
                citation['source_id'] = self.backend.source_id
            if 'date' not in citation and value.get('as_of_date'):
                citation['date'] = value['as_of_date']
            return [citation]
        return []
