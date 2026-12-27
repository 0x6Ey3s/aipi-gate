"""PIR motion sensor, LDR light sensor and LED."""

from __future__ import annotations

import logging
import queue
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Protocol

from .config import GpioConfig

log = logging.getLogger(__name__)


class HardwareError(Exception):
    """The GPIO pins cannot be used."""


class Hardware(Protocol):
    def wait_for_motion(self, timeout: float) -> bool: ...
    def light_level(self) -> float | None: ...
    def is_dark(self) -> bool | None: ...
    def led(self, on: bool) -> None: ...
    def close(self) -> None: ...


class GpioHardware:
    """The real sensors, wired as in docs/1-hardware.md."""

    def __init__(self, config: GpioConfig):
        try:
            from gpiozero import LED, DigitalInputDevice, LightSensor, MotionSensor
            from gpiozero.exc import GPIOZeroError
        except ImportError as error:
            raise HardwareError("gpiozero is missing. Run: bash scripts/install.sh") from error
        self._config = config
        self._devices = []
        try:
            self._pir = self._keep(MotionSensor(config.pir_pin))
            self._led = self._keep(LED(config.led_pin))
            self._ldr = None
            if config.ldr_type == "capacitor":
                # 0.05 s suits a 1 uF capacitor and ordinary indoor light.
                self._ldr = self._keep(LightSensor(config.ldr_pin, charge_time_limit=0.05))
            elif config.ldr_type in ("resistor", "module"):
                self._ldr = self._keep(DigitalInputDevice(config.ldr_pin))
        except (GPIOZeroError, OSError, RuntimeError, ValueError) as error:
            self.close()
            raise HardwareError(f"GPIO not available ({error}). Is another AiPi Gate already running?") from error

    def _keep(self, device):
        self._devices.append(device)
        return device

    def wait_for_motion(self, timeout: float) -> bool:
        return bool(self._pir.wait_for_motion(timeout))

    def light_level(self) -> float | None:
        return None if self._ldr is None else float(self._ldr.value)

    def is_dark(self) -> bool | None:
        """True, False, or None when there is no light sensor."""
        level = self.light_level()
        if level is None:
            return None
        if self._config.ldr_type == "resistor":
            return level == 0  # in the dark the LDR blocks the 3.3 V, and the pin falls to 0
        if self._config.ldr_type == "module":
            return int(level) == self._config.module_dark_level
        return level < self._config.dark_below

    def led(self, on: bool) -> None:
        self._led.value = on

    def close(self) -> None:
        for device in reversed(self._devices):
            device.close()
        self._devices.clear()


class KeyboardHardware:
    """Replaces the sensors: Enter = motion, d + Enter = switch day/night."""

    def __init__(self):
        self._motion: queue.Queue[bool] = queue.Queue()
        self._dark = False
        threading.Thread(target=self._read_keys, name="keyboard", daemon=True).start()
        print("Keyboard mode: press Enter to simulate motion, d then Enter for day/night.")

    def _read_keys(self) -> None:
        for line in sys.stdin:
            if line.strip().lower() == "d":
                self._dark = not self._dark
                print("Now it is", "NIGHT" if self._dark else "DAY")
            else:
                self._motion.put(True)

    def wait_for_motion(self, timeout: float) -> bool:
        try:
            return self._motion.get(timeout=timeout)
        except queue.Empty:
            return False

    def light_level(self) -> float | None:
        return 0.0 if self._dark else 1.0

    def is_dark(self) -> bool | None:
        return self._dark

    def led(self, on: bool) -> None:
        log.info("LED %s", "on" if on else "off")

    def close(self) -> None:
        pass


@contextmanager
def night_light(hardware: Hardware, needed: bool) -> Iterator[None]:
    """Keep the LED on during the check, and always switch it off afterwards."""
    if needed:
        hardware.led(True)
    try:
        yield
    finally:
        if needed:
            hardware.led(False)
