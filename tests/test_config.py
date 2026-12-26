import stat

import pytest

from aipigate.config import Config, ConfigError, Secrets, load_config, load_secrets, save_secrets


def test_the_delivered_file_has_the_default_values():
    assert load_config() == Config()


@pytest.mark.parametrize(
    "text",
    [
        "[camera",
        "[camra]\nsource = 0",
        "[camera]\nwidht = 3",
        '[gpio]\nldr_type = "other"',
        "[gpio]\nled_pin = 17",
        "[recognition]\nmin_votes = 1",
        "[recognition]\nthreshold = 0.2",
        "[liveness]\nsteps = 0",
    ],
)
def test_mistakes_are_explained(tmp_path, text):
    path = tmp_path / "config.toml"
    path.write_text(text)
    with pytest.raises(ConfigError):
        load_config(path)


def test_secrets_are_private_and_never_printed(tmp_path, monkeypatch):
    path = save_secrets(Secrets("TOKEN123", "42", "PASS456"), tmp_path / "secrets.json")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    loaded = load_secrets(path)
    assert loaded.telegram_ready and "TOKEN123" not in repr(loaded) and "PASS456" not in repr(loaded)
    monkeypatch.setenv("AIPIGATE_TELEGRAM_CHAT_ID", "99")
    assert load_secrets(path).telegram_chat_id == "99"
