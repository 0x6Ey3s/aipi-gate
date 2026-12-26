"""Telegram, tested against a small fake server."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from aipigate.telegram import AlertSender, TelegramClient, TelegramError


@pytest.fixture
def fake():
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            method = self.path.rsplit("/", 1)[1]
            fake.calls.append((method, body))
            answer = fake.answers.pop(0) if fake.answers else {"ok": True, "result": fake.results.get(method, {})}
            self.send_response(200 if answer["ok"] else answer["error_code"])
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def log_message(self, *_):
            pass

    fake = HTTPServer(("127.0.0.1", 0), Handler)
    fake.calls, fake.answers = [], []
    fake.results = {
        "getMe": {"username": "door_bot"},
        "getUpdates": [{"message": {"chat": {"id": 7, "first_name": "Ali"}}}, {"edited_message": {}}],
    }
    fake.url = f"http://127.0.0.1:{fake.server_address[1]}"
    threading.Thread(target=fake.serve_forever, daemon=True).start()
    yield fake
    fake.shutdown()


def test_setup_calls(fake):
    client = TelegramClient("TOKEN", server=fake.url)
    assert client.bot_name() == "door_bot"
    assert client.find_chats() == {"7": "Ali"}


def test_alert_with_photo(fake, tmp_path):
    photo = tmp_path / "a.jpg"
    photo.write_bytes(b"JPEGDATA")
    sender = AlertSender(TelegramClient("TOKEN", "7", fake.url))
    sender.send("Unknown person", photo)
    sender.close()
    method, body = fake.calls[0]
    assert method == "sendPhoto" and b"JPEGDATA" in body and b"Unknown person" in body


def test_internet_failure_then_success(fake):
    fake.answers = [
        {"ok": False, "error_code": 502, "description": "Bad Gateway"},
        {"ok": False, "error_code": 429, "description": "Too Many", "parameters": {"retry_after": 0.05}},
    ]
    sender = AlertSender(TelegramClient("TOKEN", "7", fake.url), first_delay=0.05)
    sender.send("hello")
    sender.close()
    assert len(fake.calls) == 3


def test_wrong_chat_is_not_repeated_forever(fake):
    fake.answers = [{"ok": False, "error_code": 400, "description": "chat not found"}]
    sender = AlertSender(TelegramClient("TOKEN", "7", fake.url), first_delay=0.05)
    sender.send("one")
    sender.send("two")
    sender.close()
    assert len(fake.calls) == 2


def test_the_token_never_appears_in_errors():
    with pytest.raises(TelegramError) as error:
        TelegramClient("SECRETTOKEN", server="http://127.0.0.1:9").bot_name()
    assert "SECRETTOKEN" not in str(error.value) and error.value.__cause__ is None


def test_without_configuration_nothing_breaks():
    sender = AlertSender(None)
    sender.send("hello")
    sender.close()
