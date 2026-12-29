"""The main program: waits for motion, checks the visitor, reports the result."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2

from . import __version__
from .camera import Camera, CameraError
from .config import Config, Secrets
from .decision import Decision
from .display import Display, DisplayServer
from .door import Door, Vision, Visit
from .hardware import Hardware, night_light
from .journal import Journal
from .logs import RecentLogs
from .people import People
from .remote import RemoteControl
from .telegram import AlertSender, TelegramClient

log = logging.getLogger(__name__)

_SCREEN = {
    Decision.GRANTED: ("granted", "ACCESS GRANTED"),
    Decision.UNKNOWN: ("refused", "ACCESS REFUSED: unknown person"),
    Decision.HIDDEN: ("refused", "ACCESS REFUSED: show your face"),
    Decision.PHOTO: ("refused", "ACCESS REFUSED: photo suspected"),
    Decision.SEVERAL: ("refused", "One person at a time, please"),
    Decision.CAMERA_FAULT: ("refused", "Out of order: call the guard"),
}
_SLOW = ("refused", "ACCESS REFUSED: head turn not seen")
_GROUP = (
    "an unknown person is with someone else",
    "a second person appeared during the test",
    "the face changed during the test",
)


def screen_message(visit: Visit, min_live_score: float) -> tuple[str, str] | None:
    """What the visitor reads. The journal and Telegram keep the exact decision."""
    if visit.detail in _GROUP:
        return _SCREEN[Decision.SEVERAL]
    if visit.decision is Decision.PHOTO and (visit.live_score or 0) >= min_live_score:
        return _SLOW  # the skin looks real: a visitor who turned too late, not a photo
    return _SCREEN.get(visit.decision)


class App:
    _REMOTE_ALERT_EVERY = 30  # seconds: an attacker must not flood Telegram
    _DARK_IMAGE = 45  # average brightness (0-255), used without a light sensor

    def __init__(self, config: Config, secrets: Secrets, hardware: Hardware, expected: str | None = None):
        self._config = config
        self._hardware = hardware
        self._expected = expected
        self._stop = threading.Event()
        self._armed = threading.Event()
        self._armed.set()
        self._camera_ok = True
        self._last_remote_alert = float("-inf")
        self._started = time.monotonic()
        self._logs = RecentLogs()
        logging.getLogger("aipigate").setLevel(logging.INFO)
        logging.getLogger("aipigate").addHandler(self._logs)
        self._journal = Journal(config.storage.path, config.storage.keep_days)
        self._people = People(config.storage.path / "people")
        self._display = Display()
        self._camera = Camera(config.camera)
        self._vision = Vision(config)
        self._door = Door(config, self._camera, self._vision, self._people, self._display)
        client = TelegramClient(secrets.telegram_token, secrets.telegram_chat_id) if secrets.telegram_ready else None
        self._alerts = AlertSender(client)
        self._server = DisplayServer(
            config.display,
            self._display,
            RemoteControl(secrets.remote_password),
            self._on_order,
            self._on_refused,
            self._status,
            self._journal.history,
            lambda: self._logs.lines(self._people.names),
            self._preview,
        )
        self._telegram_ready = secrets.telegram_ready

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        if not self._people.names:
            log.warning("No employee is registered: everyone will be refused. Use: python -m aipigate enroll NAME")
        self._server.start()
        log.info("Screen: http://<address of the Pi>:%d", self._server.port)
        try:
            with self._camera:
                self._warm_up()
                log.info("AiPi Gate is ready. Employees: %s", ", ".join(self._people.names) or "none")
                self._loop()
        finally:
            self._server.close()
            self._alerts.close()
            logging.getLogger("aipigate").removeHandler(self._logs)

    def _warm_up(self) -> None:
        self._display.show("wait", "Starting, please wait")
        try:
            self._camera.next_frame(timeout=15)  # opening a webcam takes a few seconds
        except CameraError:
            self._camera_fault()
        self._stop.wait(self._config.gpio.pir_warmup_seconds)

    def _loop(self) -> None:
        next_purge = 0.0
        while not self._stop.is_set():
            if time.monotonic() >= next_purge:
                self._journal.purge()
                next_purge = time.monotonic() + 3600
            self._watch_camera()
            if self._camera_ok:
                self._display.show("idle", "Welcome" if self._armed.is_set() else "Alarm off")
            motion = self._hardware.wait_for_motion(timeout=1.0)
            if motion and self._armed.is_set() and self._camera_ok:
                self._handle_visit()
                self._stop.wait(self._config.storage.pause_seconds)

    def _watch_camera(self) -> None:
        """Report a camera fault once, and its return once."""
        healthy = self._camera.healthy()
        if healthy == self._camera_ok:
            return
        if healthy:
            self._camera_ok = True
            log.info("The camera works again")
            self._alerts.send("Camera repaired: the door works again.")
        else:
            self._camera_fault()

    def _camera_fault(self) -> None:
        if self._camera_ok:
            self._camera_ok = False
            self._report(Visit(Decision.CAMERA_FAULT, detail="no image received"))
        self._display.show(*_SCREEN[Decision.CAMERA_FAULT])

    def _is_dark(self) -> bool:
        dark = self._hardware.is_dark()
        return float(self._camera.next_frame().mean()) < self._DARK_IMAGE if dark is None else dark

    def _handle_visit(self) -> None:
        log.info("Motion detected")
        try:
            dark = self._is_dark()
            with night_light(self._hardware, dark):
                if dark:
                    self._stop.wait(0.7)  # let the webcam adapt to the light
                visit = self._door.check_visitor()
        except CameraError:
            self._camera_fault()
            return
        self._report(visit)

    def _report(self, visit: Visit) -> None:
        """Screen first, then journal and alert: the visitor must not wait."""
        decision = visit.decision
        message = screen_message(visit, self._config.liveness.min_live_score)
        if message:
            kind, text = message
            self._display.show(kind, f"{text}: {visit.name}" if decision is Decision.GRANTED else text, step=3)
        log.info("DECISION: %s %s (%.1f s) %s", decision.value, visit.name or "", visit.seconds, visit.detail)
        photo = None
        if decision.is_alert and visit.image is not None:
            photo = self._journal.save_photo(visit.image, decision.value)
        self._journal.add(
            decision.value,
            visit.name,
            visit.score,
            visit.live_score,
            visit.seconds,
            visit.detail,
            photo,
            self._expected,
        )
        if decision.is_alert:
            self._alerts.send(self._alert_text(visit), photo)

    @staticmethod
    def _alert_text(visit: Visit) -> str:
        lines = [visit.decision.title, f"Time: {datetime.now():%d/%m/%Y %H:%M:%S}"]
        if visit.detail:
            lines.append(f"Reason: {visit.detail}")
        if visit.decision is Decision.PHOTO and visit.name:
            lines.append(f"Face shown: {visit.name}")
        return "\n".join(lines)

    def _status(self) -> dict:
        """Information for the control page. No name and no photo: the page has no password."""
        try:
            temperature = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
        except (OSError, ValueError):
            temperature = None
        return {
            "now": datetime.now().isoformat(timespec="seconds"),
            "armed": self._armed.is_set(),
            "camera": self._camera_ok,
            "telegram": self._telegram_ready,
            "waiting": self._alerts.waiting,
            "employees": len(self._people.names),
            "temperature": temperature,
            "uptime": int(time.monotonic() - self._started),
            "version": __version__,
            "visits": self._journal.history(days=1, limit=300),
        }

    def _preview(self) -> bytes | None:
        """A small image for the visitor's screen, only during a check and if allowed."""
        if not self._config.display.show_camera or self._display.state()["kind"] not in ("look", "left", "right"):
            return None
        image = self._camera.latest()
        if image is None:
            return None
        height, width = image.shape[:2]
        side = min(height, width)
        top_edge, left = (height - side) // 2, (width - side) // 2
        square = cv2.resize(image[top_edge : top_edge + side, left : left + side], (400, 400))
        ok, jpeg = cv2.imencode(".jpg", square, [cv2.IMWRITE_JPEG_QUALITY, 60])
        return jpeg.tobytes() if ok else None

    def _on_order(self, order: str) -> str:
        if order == "arm":
            self._armed.set()
        elif order == "disarm":
            self._armed.clear()
        state = "armed" if self._armed.is_set() else "disarmed"
        if order != "status":
            log.info("Remote order accepted: %s", order)
            self._journal.add(f"remote_{order}")
            self._alerts.send(f"Remote order accepted: the alarm is now {state}.")
        return state

    def _on_refused(self, address: str, reason: str) -> None:
        log.warning("Remote order refused from %s: %s", address, reason)
        self._journal.add(Decision.REMOTE_REFUSED.value, detail=f"{address}: {reason}")
        now = time.monotonic()
        if now - self._last_remote_alert >= self._REMOTE_ALERT_EVERY:
            self._last_remote_alert = now
            self._alerts.send(f"{Decision.REMOTE_REFUSED.title}\nFrom: {address}\nReason: {reason}")
