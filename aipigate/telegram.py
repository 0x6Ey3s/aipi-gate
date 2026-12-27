"""Telegram alerts, sent in the background so that the door never waits."""

from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import requests

log = logging.getLogger(__name__)


class TelegramError(Exception):
    """Telegram refused the request, or cannot be reached. Never contains the token."""

    def __init__(self, message: str, retry_after: float | None = None, permanent: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.permanent = permanent


class TelegramClient:
    def __init__(self, token: str, chat_id: str = "", server: str = "https://api.telegram.org"):
        self._base = f"{server}/bot{token}"
        self._chat_id = chat_id

    def _call(self, method: str, data: dict | None = None, photo: bytes | None = None, timeout: float = 20):
        files = {"photo": ("photo.jpg", photo, "image/jpeg")} if photo else None
        try:
            response = requests.post(f"{self._base}/{method}", data=data, files=files, timeout=timeout)
            answer = response.json()
        except requests.exceptions.JSONDecodeError:
            raise TelegramError(f"Unexpected answer from Telegram (HTTP {response.status_code})") from None
        except requests.RequestException as error:
            # The original message contains the address, and so the token: do not show it.
            raise TelegramError(f"Telegram cannot be reached ({type(error).__name__})") from None
        if not answer.get("ok"):
            code = answer.get("error_code", response.status_code)
            raise TelegramError(
                f"Telegram refused: {answer.get('description', 'unknown error')} (code {code})",
                retry_after=answer.get("parameters", {}).get("retry_after"),
                permanent=400 <= code < 500 and code != 429,
            )
        return answer["result"]

    def bot_name(self) -> str:
        return self._call("getMe")["username"]

    def find_chats(self) -> dict[str, str]:
        """Chats that wrote to the bot recently: {chat_id: display name}."""
        chats = {}
        for update in self._call("getUpdates"):
            chat = (update.get("message") or update.get("my_chat_member") or {}).get("chat")
            if chat:
                name = chat.get("title") or " ".join(filter(None, (chat.get("first_name"), chat.get("last_name"))))
                chats[str(chat["id"])] = name or "no name"
        return chats

    def send_text(self, text: str) -> None:
        self._call("sendMessage", {"chat_id": self._chat_id, "text": text[:4000]})

    def send_photo(self, photo: bytes, caption: str) -> None:
        self._call("sendPhoto", {"chat_id": self._chat_id, "caption": caption[:1000]}, photo, timeout=60)


@dataclass
class _Alert:
    text: str
    photo: Path | None


class AlertSender:
    """Sends alerts one by one and tries again when the Internet is down."""

    def __init__(self, client: TelegramClient | None, max_waiting: int = 50, first_delay: float = 2):
        self._client = client
        self._queue: queue.Queue[_Alert] = queue.Queue(max_waiting)
        self._first_delay = first_delay
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="telegram", daemon=True)
        if client:
            self._thread.start()

    @property
    def waiting(self) -> int:
        """Alerts not sent yet, for example when the Internet is down."""
        return self._queue.unfinished_tasks

    def send(self, text: str, photo: Path | None = None) -> None:
        if not self._client:
            log.warning("Telegram is not configured. Alert not sent: %s", text.splitlines()[0])
            return
        try:
            self._queue.put_nowait(_Alert(text, photo))
        except queue.Full:
            log.error("Too many alerts are waiting. The journal still has everything.")

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                alert = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self._deliver(alert)
            except Exception:  # an alert must never stop the next ones
                log.exception("Unexpected problem with an alert")
            finally:
                self._queue.task_done()

    def _deliver(self, alert: _Alert) -> None:
        delay = self._first_delay
        while True:
            try:
                if alert.photo and alert.photo.is_file():
                    self._client.send_photo(alert.photo.read_bytes(), alert.text)
                else:
                    self._client.send_text(alert.text)
                log.info("Telegram alert sent")
                return
            except TelegramError as error:
                if error.permanent:
                    log.error("%s. Alert abandoned; check: python -m aipigate telegram-test", error)
                    return
                wait = error.retry_after or delay
                log.warning("%s. New attempt in %.0f s", error, wait)
                if self._stop.wait(wait):
                    return
                delay = min(delay * 2, 60)

    def close(self, timeout: float = 10) -> None:
        """Give the waiting alerts a last chance, then stop."""
        deadline = time.monotonic() + timeout
        while self._client and self._queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.1)
        self._stop.set()
