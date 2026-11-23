"""Private Playwright launcher: explicitly disposable PostgreSQL and local TCP only.

Not an HTTP endpoint. Scenario selection belongs to the test operator.
"""
from uuid import uuid4
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import os
from pathlib import Path
import socket
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
for name in ('DRIVEPULSE_SPEND_LEDGER','DRIVEPULSE_SPEND_LIMIT_USD'):
    os.environ.pop(name,None)
url = os.environ.get('DRIVEPULSE_TEST_DATABASE_URL')
if not url:
    raise SystemExit('Set DRIVEPULSE_TEST_DATABASE_URL to a disposable test PostgreSQL database')
for key in list(os.environ):
    if key.endswith('API_KEY'):
        del os.environ[key]

from drivepulse.chat.api.provider import AnthropicProvider
def forbidden(*args, **kwargs):
    raise AssertionError('Real provider is forbidden in browser integration verification')
AnthropicProvider.__init__ = forbidden

original_connect = socket.socket.connect
def local_connect(sock, address):
    if isinstance(address, tuple) and address[0] not in ('127.0.0.1', 'localhost', '::1'):
        raise AssertionError('Remote connections are forbidden in browser integration verification')
    return original_connect(sock, address)
socket.socket.connect = local_connect

from drivepulse.storage.database import migrate
from drivepulse.storage.repository import PredictionRepository
from drivepulse.prediction.demo import DATASET_ROOT, DATASET_ID
# Each test server owns its schema; never reset an existing chat/evidence table.
schema = 'browser_' + uuid4().hex
with psycopg.connect(url, autocommit=True) as conn:
    conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(schema)))
url = make_conninfo(url, options=f'-c search_path={schema}')
migrate(url)
result = PredictionRepository(url).import_demo(DATASET_ROOT)
os.environ.update(
    DRIVEPULSE_DATABASE_URL=url, DRIVEPULSE_SOURCE_ID=DATASET_ID,
    DRIVEPULSE_DEMO_DATE='2026-05-15', DRIVEPULSE_ALERT_STREAM_ID=result['stream_id'],
    DRIVEPULSE_CHAT_PROVIDER='scripted', DRIVEPULSE_CHAT_PORT=os.environ.get('DRIVEPULSE_HTTP_TEST_API_PORT','8188'),
    DRIVEPULSE_CHAT_ORIGINS='http://127.0.0.1:'+os.environ.get('DRIVEPULSE_HTTP_TEST_FRONTEND_PORT','3190'),
    DRIVEPULSE_SCRIPT_SCENARIO=sys.argv[1] if len(sys.argv) > 1 else 'normal',
)
if len(sys.argv) > 2:
    os.environ.update(DRIVEPULSE_CHAT_CONTEXT='16000', DRIVEPULSE_CHAT_OUTPUT='2000', DRIVEPULSE_CHAT_EVIDENCE='2000')
from drivepulse.chat.api import __main__ as cli
if os.environ.get('DRIVEPULSE_HTTP_TEST_MODE') == 'anthropic':
    # Offline transport-contract test only. The real SDK remains forbidden above.
    from drivepulse.chat.api.scripted import ScriptedProvider
    scenario = os.environ['DRIVEPULSE_SCRIPT_SCENARIO']
    calls = 0
    def offline_provider(key):
        global calls
        calls += 1
        provider = ScriptedProvider(scenario)
        provider.attempt_number = calls
        return provider
    cli.AnthropicProvider = offline_provider
    os.environ.update(DRIVEPULSE_CHAT_PROVIDER='anthropic',ANTHROPIC_API_KEY='offline-contract-placeholder')
cli.main()
