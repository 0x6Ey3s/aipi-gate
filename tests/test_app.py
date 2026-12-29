"""The complete program, with a fake visitor, fake sensors and recorded alerts."""

import json
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest

from aipigate import app as app_module
from aipigate.camera import CameraError
from aipigate.config import ROOT, Config, DisplayConfig, GpioConfig, Secrets, StorageConfig
from aipigate.decision import Decision
from aipigate.journal import Journal
from aipigate.people import People
from aipigate.remote import sign
from tests.test_door import ALI, STRANGER, Scene
from tests.test_liveness import FLAT

SARA = np.eye(128, dtype=np.float32)[2]


class FakeHardware:
    def __init__(self, dark=False):
        self.motion = threading.Event()
        self.dark = dark
        self.led_log = []

    def wait_for_motion(self, timeout):
        seen = self.motion.wait(min(timeout, 0.05))
        self.motion.clear()
        return seen

    def is_dark(self):
        return self.dark

    def led(self, on):
        self.led_log.append(on)


class FakeCamera:
    def __init__(self, scene):
        self.scene, self.ok = scene, True

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def healthy(self):
        return self.ok

    def next_frame(self, timeout=5):
        if not self.ok:
            raise CameraError("unplugged")
        return self.scene.next_frame()


@pytest.fixture
def door(tmp_path, monkeypatch):
    """Start the program in a thread. Returns the parts needed by the tests."""
    People(tmp_path / "people").add("Ali", np.array([ALI] * 5))
    monkeypatch.setattr(app_module, "Vision", lambda config: SimpleNamespace())
    config = replace(
        Config(),
        gpio=GpioConfig(pir_warmup_seconds=0),
        display=DisplayConfig("127.0.0.1", 0),
        storage=StorageConfig(str(tmp_path), pause_seconds=0),
    )
    hardware = FakeHardware()
    app = app_module.App(config, Secrets(remote_password="secret"), hardware, expected="employee")
    scene = Scene(app._display)
    camera = FakeCamera(scene)
    app._camera = app._door._camera = camera
    app._door._clock = scene.clock
    app._door._vision = SimpleNamespace(faces=scene, masks=scene, persons=scene, photos=scene)
    alerts = []
    app._alerts = SimpleNamespace(
        send=lambda text, photo=None: alerts.append((text, photo)), close=lambda: None, waiting=0
    )
    thread = threading.Thread(target=app.run)
    thread.start()
    parts = SimpleNamespace(
        app=app, hardware=hardware, scene=scene, camera=camera, alerts=alerts, journal=Journal(tmp_path, 7)
    )
    yield parts
    app.stop()
    thread.join(5)
    assert not thread.is_alive()


def wait_until(condition, seconds=5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return
        time.sleep(0.02)
    raise AssertionError("nothing happened in time")


def test_employee_enters_without_alert(door):
    door.hardware.motion.set()
    wait_until(lambda: door.journal.last())
    assert door.journal.last()[0][2:4] == ("granted", "Ali")
    assert door.alerts == [] and door.journal.trial_counts() == [("employee", "granted", 1)]


def test_stranger_at_night(door):
    door.scene.vectors, door.hardware.dark = (STRANGER,), True
    door.hardware.motion.set()
    wait_until(lambda: door.alerts)
    text, photo = door.alerts[0]
    assert "Unknown person" in text and photo.is_file()
    assert door.hardware.led_log == [True, False]


def test_camera_fault_is_reported_once_and_repair_too(door):
    door.camera.ok = False
    wait_until(lambda: door.alerts)
    door.hardware.motion.set()
    time.sleep(0.3)
    assert len(door.alerts) == 1 and "TECHNICAL" in door.alerts[0][0]
    door.camera.ok = True
    wait_until(lambda: len(door.alerts) == 2)


def call(door, path, data=None):
    address = f"http://127.0.0.1:{door.app._server.port}{path}"
    body = json.dumps(data).encode() if data else None
    with urllib.request.urlopen(urllib.request.Request(address, body), timeout=5) as answer:
        return json.load(answer)


def test_disarmed_alarm_ignores_motion_then_works_again(door):
    for order in ("disarm", "arm"):
        nonce = call(door, "/api/nonce")["nonce"]
        call(door, "/api/order", {"order": order, "nonce": nonce, "signature": sign("secret", nonce, order)})
        door.hardware.motion.set()
        wait_until(lambda: not door.hardware.motion.is_set())
        time.sleep(0.3)
        decisions = [row[2] for row in door.journal.last()]
        assert ("granted" in decisions) is (order == "arm")


def test_control_page_shows_the_visits_but_no_name(door):
    door.hardware.motion.set()
    wait_until(lambda: door.journal.last())
    status = call(door, "/api/status")
    assert status["armed"] and status["camera"] and status["employees"] == 1
    assert status["visits"][0]["decision"] == "granted"
    assert "Ali" not in json.dumps(status)


@pytest.mark.parametrize("path", ["/", "/control"])
def test_pages_work_without_internet(door, path):
    with urllib.request.urlopen(f"http://127.0.0.1:{door.app._server.port}{path}", timeout=5) as answer:
        page = answer.read().decode()
    assert "AiPi Gate" in page and "https://" not in page


def test_the_font_is_served_by_the_pi(door):
    with urllib.request.urlopen(f"http://127.0.0.1:{door.app._server.port}/archivo.woff2", timeout=5) as answer:
        assert answer.headers["Content-Type"] == "font/woff2" and answer.read(4) == b"wOF2"


@pytest.mark.parametrize(
    ("visitor", "message"),
    [
        ({}, "ACCESS GRANTED: Ali"),
        ({"vectors": (STRANGER,)}, "ACCESS REFUSED: unknown person"),
        ({"masked": True}, "ACCESS REFUSED: show your face"),
        ({"vectors": (), "person": True}, "ACCESS REFUSED: show your face"),
        ({"shape": FLAT, "angle": 0, "live": 0.3}, "ACCESS REFUSED: photo suspected"),
        ({"live": 0.3}, "ACCESS REFUSED: photo suspected"),
        ({"angle": 0}, "ACCESS REFUSED: head turn not seen"),
        ({"vectors": (ALI, STRANGER)}, "One person at a time, please"),
        ({"vectors": (ALI, SARA)}, "One person at a time, please"),
    ],
)
def test_every_visitor_reads_the_right_message(door, visitor, message):
    door.app._people.add("Sara", np.array([SARA] * 5))
    for name, value in visitor.items():
        setattr(door.scene, name, value)
    shown = []
    show = door.app._display.show
    door.app._display.show = lambda kind, text, **more: (shown.append(text), show(kind, text, **more))
    door.hardware.motion.set()
    wait_until(lambda: door.journal.last())
    results = [text for text in shown if "ACCESS" in text or "One person" in text]
    assert results == [message]


def test_someone_who_arrives_during_the_head_turn_reads_one_at_a_time(door):
    def detect(image, scene=door.scene, one=door.scene.detect):
        scene.vectors = (ALI,) if scene.display.state()["step"] < 2 else (ALI, STRANGER)
        return one(image)

    door.scene.detect = detect
    door.hardware.motion.set()
    wait_until(lambda: door.journal.last())
    assert door.journal.last()[0][2] == "photo"  # the journal keeps the strict decision
    visit = SimpleNamespace(detail="a second person appeared during the test")
    assert app_module.screen_message(visit, 0.7) == app_module._SCREEN[Decision.SEVERAL]


def test_the_screen_knows_every_message():
    page = (ROOT / "aipigate/web/visitor.html").read_text(encoding="utf-8")
    code = "".join((ROOT / "aipigate" / name).read_text(encoding="utf-8") for name in ("app.py", "door.py"))
    messages = {text for _, text in (*app_module._SCREEN.values(), app_module._SLOW)} | set(
        re.findall(r'show\("\w+", "([^"]+)"', code)
    )
    messages |= {f"Turn your head clearly to your {side}" for side in ("LEFT", "RIGHT")} | {"Welcome", "Alarm off"}
    assert len(messages) >= 12
    assert [text for text in messages if f'"{text}": [' not in page] == []


@pytest.mark.parametrize(
    ("allowed", "kind", "expected"), [(False, "look", False), (True, "look", True), (True, "idle", False)]
)
def test_camera_image_only_during_a_check_and_if_allowed(door, allowed, kind, expected):
    app = door.app
    app._config = replace(app._config, display=replace(app._config.display, show_camera=allowed))
    app._display = SimpleNamespace(state=lambda: {"kind": kind}, show=lambda *_, **__: None)
    door.camera.latest = lambda: np.zeros((720, 1280, 3), np.uint8)
    image = app._preview()
    assert (image is not None) is expected
    assert image is None or image.startswith(b"\xff\xd8")


def test_journal_and_logs_hide_the_names(door):
    door.hardware.motion.set()
    wait_until(lambda: door.journal.last())
    visits = call(door, "/api/journal/7")["visits"]
    assert visits[0]["decision"] == "granted" and visits[0]["detail"] == "head turn passed"
    lines = call(door, "/api/logs")["lines"]
    assert any("[employee]" in line["text"] for line in lines)
    assert "Ali" not in json.dumps([visits, lines])


def test_journal_with_another_period_is_refused(door):
    with pytest.raises(urllib.error.HTTPError):
        call(door, "/api/journal/99999")
