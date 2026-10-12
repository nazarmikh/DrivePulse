import pytest

from drivepulse.chat.llm import create_client
from drivepulse.config import ConfigError, Settings, load_settings

SETTING_NAMES = ["ANTHROPIC_API_KEY", "LLM_MODEL", "LLM_MAX_TOKENS", "LLM_EFFORT"]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch, tmp_path):
    for name in SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)
    # Run from an empty directory so a developer's real .env is never read.
    monkeypatch.chdir(tmp_path)


def test_defaults_use_haiku_5_5(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    settings = load_settings()
    assert settings.llm_model == "claude-haiku-5-5"
    assert settings.llm_max_tokens == 16000
    assert settings.llm_effort == "medium"


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MODEL", "claude-sonnet-5-5")
    monkeypatch.setenv("LLM_EFFORT", "high")
    settings = load_settings()
    assert settings.llm_model == "claude-sonnet-5-5"
    assert settings.llm_effort == "high"


def test_missing_key_fails_with_a_clear_message():
    with pytest.raises(ConfigError, match="ANTHROPIC_API_KEY"):
        load_settings()


def test_invalid_effort_is_rejected(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("LLM_EFFORT", "turbo")
    with pytest.raises(ConfigError, match="LLM_EFFORT"):
        load_settings()


@pytest.mark.parametrize("value", ["0", "-5", "200000"])
def test_max_tokens_must_be_in_range(monkeypatch, value):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MAX_TOKENS", value)
    with pytest.raises(ConfigError, match="LLM_MAX_TOKENS"):
        load_settings()


def test_secret_key_is_hidden_from_repr(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "super-secret-value")
    settings = load_settings()
    assert "super-secret-value" not in repr(settings)
    assert "super-secret-value" not in str(settings)


def test_key_is_read_from_a_dotenv_file(tmp_path):
    (tmp_path / ".env").write_text("ANTHROPIC_API_KEY=from-file\n")
    assert load_settings().anthropic_api_key.get_secret_value() == "from-file"


def test_client_is_built_without_calling_the_api():
    settings = Settings(anthropic_api_key="test-key")
    client = create_client(settings)
    assert client.api_key == "test-key"
