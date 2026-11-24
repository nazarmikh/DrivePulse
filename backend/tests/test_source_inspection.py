"""Exact stored citation dispatch; no model or explanation computation."""
import json
from types import SimpleNamespace
import pytest
from drivepulse.chat.api.catalog import inspect_source
from drivepulse.chat.api.context import EvidenceContext
from drivepulse.chat.api.store import ChatError


def backend():
    stored = {'prediction': {'drive_id': 'd', 'prediction_date': '2026-05-15', 'snapshot_id': 's'}, 'snapshot': {}}
    calls = []
    def explain(*args, **kwargs):
        calls.append((args, kwargs))
        return SimpleNamespace(model_dump=lambda: {'features': [{'feature': 'smart_197_raw', 'shap_value': 1.2}]})
    return SimpleNamespace(source_id='source', stream_id='stream', demo_date='2026-05-15',
        repository=SimpleNamespace(prediction=lambda *a, **kw: stored), explain_prediction=explain), calls


def test_shap_source_opens_requested_stored_contributions():
    b, calls = backend()
    citation = dict(kind='stored_evidence', source_id='source', drive_id='d', prediction_id='p', snapshot_id='s',
        tool='explain_prediction', parameters={'top_n': 3})
    result = inspect_source(EvidenceContext(b), citation)
    assert calls == [(('d', '2026-05-15'), {'top_n': 3, 'snapshot_id': 's'})]
    assert 'Feature contributions' in result['title']
    assert json.loads(result['body'])['features'][0]['shap_value'] == 1.2
    assert result['reference'] == citation


def test_old_shap_source_does_not_silently_substitute_a_prediction():
    b, calls = backend()
    citation = dict(kind='stored_evidence', source_id='source', drive_id='d', prediction_id='p', snapshot_id='s', tool='explain_prediction')
    with pytest.raises(ChatError, match='original result cannot be reconstructed'):
        inspect_source(EvidenceContext(b), citation)
    assert calls == []


@pytest.mark.parametrize('name,args,expected', [
    ('explain_prediction', {'top_n': '3'}, {'top_n': 3}),
    ('get_smart_history', {'attributes': ['197'], 'days': '14'}, {'attributes': [197], 'days': 14}),
])
def test_successful_tool_citations_normalize_replay_numbers(name, args, expected):
    from drivepulse.chat.agent import ToolCall
    result = json.dumps({'found': True, 'prediction_id': 'p', 'snapshot_id': 's', 'as_of_date': '2026-05-15'})
    citation = EvidenceContext(None).citations(ToolCall(name, args, result))[0]
    assert citation['parameters'] == expected
    assert citation['date'] == '2026-05-15'


def test_shap_citation_keeps_server_dataset_when_result_omits_source_id():
    from drivepulse.chat.agent import ToolCall
    b, _ = backend()
    result = json.dumps({'found': True, 'drive_id': 'd', 'prediction_id': 'p', 'snapshot_id': 's', 'date': '2026-05-15'})
    citation = EvidenceContext(b).citations(ToolCall('explain_prediction', {'top_n': 3}, result))[0]
    assert citation['source_id'] == 'source'
    assert 'features' in json.loads(inspect_source(EvidenceContext(b), citation)['body'])


def test_legacy_shap_without_source_id_is_resolved_only_in_server_dataset():
    b, calls = backend()
    citation = dict(kind='stored_evidence', drive_id='d', prediction_id='p', snapshot_id='s', tool='explain_prediction', parameters={'top_n': 3})
    assert 'features' in json.loads(inspect_source(EvidenceContext(b), citation)['body'])
    with pytest.raises(ChatError):
        inspect_source(EvidenceContext(b), dict(citation, source_id='another-dataset'))



def test_model_metadata_citation_opens_matching_versioned_policy():
    from drivepulse.chat.agent import ToolCall
    value = SimpleNamespace(found=True, model_version='model-v1', research_policy_id='policy-v1',
        model_dump=lambda: {'found': True, 'model_version': 'model-v1', 'limitations': ['uncalibrated']})
    b = SimpleNamespace(source_id='source', model_performance=lambda model: value)
    result = json.dumps({'found': True, 'model_version': 'model-v1', 'research_policy_id': 'policy-v1'})
    citation = EvidenceContext(b).citations(ToolCall('get_model_performance', {}, result))[0]
    assert citation['kind'] == 'model_metadata'
    inspected = inspect_source(EvidenceContext(b), citation)
    assert json.loads(inspected['body'])['limitations'] == ['uncalibrated']
    for changed in ({'model_version': 'different'}, {'research_policy_id': 'different'}, {'source_id': 'different'}):
        with pytest.raises(ChatError): inspect_source(EvidenceContext(b), dict(citation, **changed))
