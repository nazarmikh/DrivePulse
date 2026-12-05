"""CI must reject misleading green runs and prevent paid network requests."""
from pathlib import Path
import importlib.util
import socket
import xml.etree.ElementTree as ET
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('condition', ['skip', 'missing', 'missing_chat_api', 'misnamed_chat_api', 'failure', 'error', 'empty'])
def test_ci_rejects_incomplete_reports(tmp_path, condition):
    report = ET.Element('testsuites')
    suite = ET.SubElement(report, 'testsuite')
    modules = ['test_postgres_predictions', 'test_demo_package', 'test_stored_explanations',
               'test_agent', 'test_evaluation', 'test_chat_api', 'test_knowledge_retrieval', 'test_knowledge_coverage', 'test_knowledge_postgres', 'test_bm25_retrieval', 'test_fleet_discovery', 'test_uploaded_reports', 'test_uploaded_report_edges', 'test_chat_titles']
    if condition == 'missing': modules.pop()
    if condition in ('missing_chat_api', 'misnamed_chat_api'): modules.remove('test_chat_api')
    if condition == 'misnamed_chat_api': modules.append('test_chat_api_optional')
    if condition == 'empty': modules = []
    for name in modules:
        case = ET.SubElement(suite, 'testcase', classname=name, name='executed')
        if condition == 'skip': ET.SubElement(case, 'skipped')
        if condition == 'failure': ET.SubElement(case, 'failure')
        if condition == 'error': ET.SubElement(case, 'error')
    path = tmp_path / 'report.xml'
    ET.ElementTree(report).write(path)
    with pytest.raises(ValueError, match='test_chat_api' if 'chat_api' in condition else None):
        load('check_backend').check_report(path)


@pytest.mark.parametrize('extra_cases', [0, 4])
def test_ci_accepts_complete_reports(tmp_path, extra_cases):
    report = ET.Element('testsuites')
    suite = ET.SubElement(report, 'testsuite')
    for name in ['test_postgres_predictions', 'test_demo_package', 'test_stored_explanations',
                 'test_agent', 'test_evaluation', 'test_chat_api', 'test_knowledge_retrieval', 'test_knowledge_coverage', 'test_knowledge_postgres', 'test_bm25_retrieval', 'test_fleet_discovery', 'test_uploaded_reports', 'test_uploaded_report_edges', 'test_chat_titles']:
        ET.SubElement(suite, 'testcase', classname=name, name='executed')
    path = tmp_path / 'report.xml'
    ET.ElementTree(report).write(path)
    # Accept a growing standard suite; only module coverage is fixed, never its total.
    for i in range(extra_cases):
        ET.SubElement(suite, 'testcase', classname='test_new_module', name=f'new_{i}')
    ET.ElementTree(report).write(path)
    assert load('check_backend').check_report(path) == len(suite)


def test_outbound_provider_connections_blocked(monkeypatch):
    plugin = load('drivepulse_ci_offline')
    plugin.offline_backend.__wrapped__(monkeypatch)
    with socket.socket() as sock:
        with pytest.raises(pytest.fail.Exception, match='Outbound network disabled'):
            sock.connect(('203.0.113.1', 443))
    assert plugin.local_address(('127.0.0.1', 8000))
    assert plugin.local_address(('::1', 8000))
    assert not plugin.local_address(('api.anthropic.com', 443))


@pytest.mark.parametrize('method', ['connect', 'connect_ex'])
@pytest.mark.parametrize('host', ['203.0.113.1', 'api.anthropic.com', 'api.openai.com'])
def test_outbound_guard_blocks_before_dns_or_network(monkeypatch, method, host):
    plugin = load('drivepulse_ci_offline')
    def unexpected(*args):
        raise AssertionError('Blocked traffic reached the underlying socket')
    monkeypatch.setattr(socket.socket, method, unexpected)
    plugin.offline_backend.__wrapped__(monkeypatch)
    with socket.socket() as sock:
        with pytest.raises(pytest.fail.Exception, match='Outbound network disabled'):
            getattr(sock, method)((host, 443))


@pytest.mark.parametrize('method', ['connect', 'connect_ex'])
def test_offline_guard_allows_real_loopback_roundtrip(monkeypatch, method):
    plugin = load('drivepulse_ci_offline')
    plugin.offline_backend.__wrapped__(monkeypatch)
    with socket.socket() as listener, socket.socket() as client:
        listener.settimeout(2); client.settimeout(2)
        listener.bind(('127.0.0.1', 0)); listener.listen()
        result = getattr(client, method)(listener.getsockname())
        assert result is None if method == 'connect' else result == 0
        with listener.accept()[0] as accepted:
            accepted.settimeout(2)
            client.sendall(b'local streaming fixture')
            assert accepted.recv(64) == b'local streaming fixture'
            accepted.sendall(b'permitted')
            assert client.recv(64) == b'permitted'
