import pytest

gpiozero = pytest.importorskip("gpiozero")
from gpiozero.pins.mock import MockFactory  # noqa: E402

from aipigate.config import GpioConfig  # noqa: E402
from aipigate.hardware import GpioHardware, HardwareError, night_light  # noqa: E402


@pytest.fixture
def pins(monkeypatch):
    factory = MockFactory()
    monkeypatch.setattr(gpiozero.Device, "pin_factory", factory)
    yield factory
    factory.reset()


def test_motion_led_and_module(pins):
    hardware = GpioHardware(GpioConfig(ldr_type="module"))
    assert not hardware.wait_for_motion(0.01)
    pins.pin(17).drive_high()
    assert hardware.wait_for_motion(0.5)
    pins.pin(4).drive_high()
    assert hardware.is_dark() is True
    pins.pin(4).drive_low()
    assert hardware.is_dark() is False
    hardware.close()


def test_led_is_switched_off_even_after_an_error(pins):
    hardware = GpioHardware(GpioConfig(ldr_type="none"))
    with pytest.raises(RuntimeError), night_light(hardware, True):
        assert pins.pin(27).state
        raise RuntimeError
    assert not pins.pin(27).state
    assert hardware.is_dark() is None
    hardware.close()


def test_pins_are_released_for_the_next_start(pins):
    for _ in range(2):
        GpioHardware(GpioConfig(ldr_type="module")).close()


def test_pin_already_used_is_explained(pins):
    first = GpioHardware(GpioConfig(ldr_type="none"))
    with pytest.raises(HardwareError, match="already running"):
        GpioHardware(GpioConfig(ldr_type="none"))
    first.close()


def test_ldr_with_a_resistor(pins):
    hardware = GpioHardware(GpioConfig())
    pins.pin(4).drive_high()
    assert hardware.is_dark() is False
    pins.pin(4).drive_low()
    assert hardware.is_dark() is True
    hardware.close()
