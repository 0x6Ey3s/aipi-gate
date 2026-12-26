"""Checks every part of the installation and says how to repair it."""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
import time
from collections.abc import Callable

import cv2

from .camera import Camera, CameraError
from .config import Config, Secrets
from .hardware import GpioHardware, HardwareError
from .people import People
from .telegram import TelegramClient, TelegramError
from .vision.models import ALL_MODELS

Result = tuple[bool, str]


def check_software(*_) -> Result:
    ok = sys.version_info >= (3, 11) and cv2.__version__.startswith("4.")
    text = f"Python {platform.python_version()}, OpenCV {cv2.__version__}, {platform.machine()}"
    return ok, text if ok else f"{text}. Run again: bash scripts/install.sh"


def check_models(*_) -> Result:
    bad = [model.filename for model in ALL_MODELS if not model.is_valid()]
    if bad:
        return False, f"missing or damaged: {', '.join(bad)}. Run: python scripts/download_models.py"
    return True, f"{len(ALL_MODELS)} files verified"


def check_camera(config: Config, _secrets: Secrets) -> Result:
    try:
        with Camera(config.camera) as camera:
            image = camera.next_frame(timeout=10)
            start, count = time.monotonic(), 0
            while time.monotonic() - start < 3:
                image = camera.next_frame()
                count += 1
    except CameraError:
        return False, "no image. Check the USB cable, `ls /dev/video*`, and stop any running AiPi Gate"
    height, width = image.shape[:2]
    rate = count / (time.monotonic() - start)
    text = f"{width}x{height}, {rate:.0f} images/s, brightness {image.mean():.0f}/255"
    return rate >= 5, text if rate >= 5 else f"{text}. Too slow: add light or lower width/height"


def check_gpio(config: Config, _secrets: Secrets) -> Result:
    try:
        hardware = GpioHardware(config.gpio)
    except HardwareError as error:
        return False, str(error)
    try:
        for _ in range(3):
            hardware.led(True)
            time.sleep(0.3)
            hardware.led(False)
            time.sleep(0.3)
        level = hardware.light_level()
        light = "no sensor" if level is None else f"{level:.2f}"
        return True, f"the LED must have blinked 3 times; light level {light}; PIR on GPIO{config.gpio.pir_pin}"
    finally:
        hardware.close()


def check_power(*_) -> Result:
    if not shutil.which("vcgencmd"):
        return True, "not a Raspberry Pi: skipped"
    answer = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5).stdout
    flags = int(answer.strip().partition("=")[2] or "0x0", 16)
    if flags & 0x50005:
        return False, "the power supply was too weak. Use a 5 V 3 A USB-C supply"
    return True, "power supply correct"


def check_people(config: Config, _secrets: Secrets) -> Result:
    names = People(config.storage.path / "people").names
    return bool(names), ", ".join(names) if names else "nobody registered. Run: python -m aipigate enroll NAME"


def check_telegram(_config: Config, secrets: Secrets) -> Result:
    if not secrets.telegram_ready:
        return False, "not configured. Run: python -m aipigate setup"
    try:
        return True, f"bot @{TelegramClient(secrets.telegram_token, secrets.telegram_chat_id).bot_name()} answers"
    except TelegramError as error:
        return False, str(error)


CHECKS: tuple[tuple[str, Callable[[Config, Secrets], Result]], ...] = (
    ("Software", check_software),
    ("AI models", check_models),
    ("Power", check_power),
    ("Camera", check_camera),
    ("GPIO", check_gpio),
    ("Employees", check_people),
    ("Telegram", check_telegram),
)


def run_doctor(config: Config, secrets: Secrets) -> bool:
    all_ok = True
    for name, check in CHECKS:
        try:
            ok, text = check(config, secrets)
        except Exception as error:  # one broken check must not hide the others
            ok, text = False, f"{type(error).__name__}: {error}"
        all_ok &= ok
        print(f"[{' OK ' if ok else 'FAIL'}] {name}: {text}")
    print("\nEverything is ready." if all_ok else "\nRepair the FAIL lines, then run this again.")
    return all_ok
