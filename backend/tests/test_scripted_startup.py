"""CLI scripted selection requires no provider key and cannot construct a real SDK."""
from types import SimpleNamespace
import pytest
from drivepulse.chat.api import __main__ as cli


def test_keyless_scripted_startup_uses_only_local_provider(monkeypatch):
    captured={}
    for key,value in {'DRIVEPULSE_CHAT_PROVIDER':'scripted','DRIVEPULSE_DATABASE_URL':'private-test-placeholder',
                      'DRIVEPULSE_SOURCE_ID':'test','DRIVEPULSE_DEMO_DATE':'2026-05-15',
                      'DRIVEPULSE_ALERT_STREAM_ID':'saved-stream'}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.delenv('ANTHROPIC_API_KEY',raising=False)
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX',raising=False)
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX_ID',raising=False)
    from drivepulse.mcp import postgres
    monkeypatch.setattr(postgres,'PostgresBackend',lambda *a,**kw: SimpleNamespace())
    def forbidden(*a,**kw):
        pytest.fail('Scripted startup constructed a live provider')
    monkeypatch.setattr(cli,'AnthropicProvider',forbidden)
    def service(url,backend,factory,evidence,**kw):
        captured.update(provider=factory(),options=kw)
        return SimpleNamespace()
    monkeypatch.setattr(cli,'ChatService',service)
    monkeypatch.setattr(cli,'create_app',lambda *a,**kw: object())
    import uvicorn
    monkeypatch.setattr(uvicorn,'run',lambda *a,**kw: None)
    cli.main()
    from drivepulse.chat.api.scripted import ScriptedProvider
    assert isinstance(captured['provider'],ScriptedProvider)
    assert captured['options']['provider_mode']=='scripted'
    assert captured['options']['model']=='scripted-local'


def test_invalid_mode_cannot_silently_fall_back(monkeypatch):
    monkeypatch.setenv('DRIVEPULSE_CHAT_PROVIDER','scripted-typo')
    with pytest.raises(SystemExit,match='must be scripted or anthropic'):
        cli.main()
