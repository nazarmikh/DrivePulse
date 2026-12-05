"""Fail-closed local/CI backend checks. Run from backend with all extras installed."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET


def check_report(path):
    cases = ET.parse(path).findall('.//testcase')
    if not cases:
        raise ValueError('No backend tests executed')
    skipped = [c for c in cases if c.find('skipped') is not None]
    if skipped:
        raise ValueError(f'{len(skipped)} backend checks skipped; integration checks are required')
    required = ('test_postgres_predictions', 'test_demo_package', 'test_stored_explanations',
                'test_agent', 'test_evaluation', 'test_chat_api', 'test_knowledge_retrieval', 'test_knowledge_coverage', 'test_knowledge_postgres', 'test_bm25_retrieval', 'test_fleet_discovery', 'test_uploaded_reports', 'test_uploaded_report_edges', 'test_chat_titles')
    for module in required:
        if not any(c.get('classname', '').endswith(module) for c in cases):
            raise ValueError(f'Required test module did not execute: {module}')
    if any(c.find('failure') is not None or c.find('error') is not None for c in cases):
        raise ValueError('Backend test report contains failures')
    return len(cases)


def main():
    url = os.environ.get('DRIVEPULSE_TEST_DATABASE_URL', '')
    try:
        host = urlsplit(url).hostname
    except ValueError:
        host = None
    if host not in ('localhost', '127.0.0.1', '::1'):
        raise SystemExit('Set DRIVEPULSE_TEST_DATABASE_URL to a disposable loopback PostgreSQL database')
    from drivepulse.prediction.model import verify_artifacts
    from drivepulse.knowledge.corpus import reviewed_corpus
    root = Path(__file__).resolve().parents[2]
    print(f"Frozen artifacts verified: {len(verify_artifacts()['files'])}", flush=True)
    sources, chunks, fingerprint = reviewed_corpus(root / 'knowledge')
    print(f'Reviewed corpus verified: {len(sources)} sources, {len(chunks)} passages, {fingerprint}', flush=True)
    env = os.environ.copy()
    # A developer shell may contain credentials. Never forward them to this test run.
    for key in ('ANTHROPIC_API_KEY', 'OPENAI_API_KEY', 'DRIVEPULSE_DATABASE_URL',
                'DRIVEPULSE_KNOWLEDGE_INDEX', 'DRIVEPULSE_KNOWLEDGE_INDEX_ID'):
        env.pop(key, None)
    scripts = str(Path(__file__).resolve().parent)
    env['PYTHONPATH'] = scripts + os.pathsep + env.get('PYTHONPATH', '')
    env['PYTEST_DISABLE_PLUGIN_AUTOLOAD'] = '1'
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    with tempfile.TemporaryDirectory(prefix='drivepulse-checks-') as temporary:
        report = Path(temporary) / 'backend.xml'
        try:
            result = subprocess.run([sys.executable, '-m', 'pytest', '-p', 'pytest_asyncio.plugin',
                '-p', 'drivepulse_ci_offline', 'tests', '-q', '--tb=short', '--junitxml=' + str(report)],
                cwd=root / 'backend', env=env, timeout=1200)
        except subprocess.TimeoutExpired:
            raise SystemExit('Backend suite exceeded the 20-minute process timeout') from None
        if result.returncode:
            raise SystemExit(result.returncode)
        try:
            count = check_report(report)
        except (ValueError, OSError, ET.ParseError) as error:
            raise SystemExit(str(error)) from None
    print(f'Backend checks passed: {count} tests; zero skips; isolated PostgreSQL required')


if __name__ == '__main__':
    main()
