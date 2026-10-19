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

    def citations(self, call):
        if call.is_error:
            return []
        try:
            value = json.loads(call.result)
        except (ValueError, TypeError):
            return []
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
        if value.get('found') and value.get('prediction_id') and value.get('snapshot_id'):
            # Backend returns trusted exact stored identities, never prose-generated citations.
            return [{'kind': 'stored_evidence', 'tool': call.name, **{k: value[k] for k in
                ('drive_id','source_id','prediction_id','snapshot_id','date','model_sha256','pipeline_version','snapshot_sha256') if k in value}}]
        return []
