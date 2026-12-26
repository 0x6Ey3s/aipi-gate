import importlib.util
import json
import urllib.error
import urllib.request

import pytest

from aipigate.config import ROOT, DisplayConfig
from aipigate.display import Display, DisplayServer
from aipigate.remote import RemoteControl, sign


def test_valid_order_works_once():
    remote = RemoteControl("secret")
    nonce = remote.new_nonce()
    signature = sign("secret", nonce, "disarm")
    assert remote.refusal("disarm", nonce, signature) is None
    assert "replayed" in remote.refusal("disarm", nonce, signature)


@pytest.mark.parametrize("signature", ["", "0" * 64, "é", sign("wrong", "n", "disarm")])
def test_wrong_signature(signature):
    remote = RemoteControl("secret")
    assert remote.refusal("disarm", remote.new_nonce(), signature) == "wrong password"


def test_a_recorded_order_cannot_be_changed():
    remote = RemoteControl("secret")
    nonce = remote.new_nonce()
    assert remote.refusal("disarm", nonce, sign("secret", nonce, "status")) == "wrong password"


def test_old_order():
    now = [0.0]
    remote = RemoteControl("secret", clock=lambda: now[0])
    nonce = remote.new_nonce()
    now[0] = 31
    assert remote.refusal("arm", nonce, sign("secret", nonce, "arm")) == "order too old"


def test_no_password_configured_refuses_everything():
    remote = RemoteControl("")
    nonce = remote.new_nonce()
    assert remote.refusal("disarm", nonce, sign("", nonce, "disarm"))


def test_flood_of_nonces_uses_limited_memory():
    remote = RemoteControl("secret")
    for _ in range(1000):
        remote.new_nonce()
    assert len(remote._nonces) == 100


@pytest.fixture
def server():
    orders, refused = [], []
    display = Display()
    server = DisplayServer(
        DisplayConfig("127.0.0.1", 0),
        display,
        RemoteControl("secret"),
        lambda order: orders.append(order) or "armed",
        lambda address, reason: refused.append(reason),
    ).start()
    server.test = (display, orders, refused)
    yield server
    server.close()


def get(server, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{server.port}{path}", timeout=5) as answer:
        return answer.read()


def test_screen(server):
    server.test[0].show("left", "Turn your head to your LEFT")
    assert json.loads(get(server, "/api/state"))["kind"] == "left"
    assert b"AiPi Gate" in get(server, "/")
    with pytest.raises(urllib.error.HTTPError):
        get(server, "/../secrets.json")


def test_bad_requests_do_not_stop_the_server(server):
    for body in (b"", b"[]", b"{", b"x" * 3000):
        request = urllib.request.Request(f"http://127.0.0.1:{server.port}/api/order", body, method="POST")
        with pytest.raises(urllib.error.HTTPError) as error:
            urllib.request.urlopen(request, timeout=5)
        assert error.value.code == 400
    assert get(server, "/api/state")


@pytest.mark.parametrize(("attack", "code"), [(None, 0), ("no-password", 2), ("wrong-password", 2), ("replay", 2)])
def test_laptop_tool_and_attacks(server, monkeypatch, attack, code):
    spec = importlib.util.spec_from_file_location("remote_tool", ROOT / "tools" / "remote.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setenv("AIPIGATE_REMOTE_PASSWORD", "secret")
    arguments = ["remote.py", "127.0.0.1", "disarm", "--port", str(server.port)]
    monkeypatch.setattr("sys.argv", arguments + (["--attack", attack] if attack else []))
    assert tool.main() == code
    _, orders, refused = server.test
    assert len(orders) == (1 if attack in (None, "replay") else 0)
    assert len(refused) == (1 if attack else 0)
