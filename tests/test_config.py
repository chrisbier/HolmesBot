import pytest

from holmesbot.config import ConfigError, Settings

VALID = {
    "XMPP_JID": "bot@example.com",
    "XMPP_PASS": "secret",
    "XMPP_ROOM": "room@conference.example.com",
    "XMPP_NICK": "Holmes",
}


def test_from_env_reads_all_values() -> None:
    settings = Settings.from_env(VALID)
    assert settings.jid == "bot@example.com"
    assert settings.password == "secret"
    assert settings.room == "room@conference.example.com"
    assert settings.nick == "Holmes"
    assert settings.log_level == "INFO"


def test_log_level_is_normalised() -> None:
    assert Settings.from_env({**VALID, "LOG_LEVEL": "debug"}).log_level == "DEBUG"


def test_invalid_log_level_rejected() -> None:
    with pytest.raises(ConfigError, match="LOG_LEVEL"):
        Settings.from_env({**VALID, "LOG_LEVEL": "loud"})


def test_all_missing_variables_reported_at_once() -> None:
    with pytest.raises(ConfigError) as exc:
        Settings.from_env({})
    for name in VALID:
        assert name in str(exc.value)


def test_blank_value_counts_as_missing() -> None:
    with pytest.raises(ConfigError, match="XMPP_NICK"):
        Settings.from_env({**VALID, "XMPP_NICK": "   "})


def test_password_not_in_repr() -> None:
    assert "secret" not in repr(Settings.from_env(VALID))
