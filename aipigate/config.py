"""Settings (config.toml) and secrets (secrets.json or environment variables)."""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class ConfigError(Exception):
    """A setting is missing or wrong. The message is meant for the user."""


@dataclass(frozen=True)
class CameraConfig:
    source: int | str = 0
    width: int = 1280
    height: int = 720
    fps: int = 30


@dataclass(frozen=True)
class GpioConfig:
    pir_pin: int = 17
    led_pin: int = 27
    ldr_pin: int = 4
    ldr_type: str = "resistor"
    dark_below: float = 0.20
    module_dark_level: int = 1
    pir_warmup_seconds: float = 60


@dataclass(frozen=True)
class RecognitionConfig:
    photos: int = 5
    min_votes: int = 3
    threshold: float = 0.50
    unsure_above: float = 0.36
    min_face_px: int = 90
    approach_seconds: float = 8


@dataclass(frozen=True)
class LivenessConfig:
    steps: int = 2
    seconds_per_step: float = 7
    turn: float = 0.20
    min_depth: float = 0.20
    attempts: int = 2
    photo_check: bool = True
    min_live_score: float = 0.70
    mirrored: bool = False


@dataclass(frozen=True)
class DisplayConfig:
    host: str = "0.0.0.0"
    port: int = 8080
    show_camera: bool = False


@dataclass(frozen=True)
class StorageConfig:
    data_dir: str = "data"
    keep_days: int = 7
    pause_seconds: float = 5

    @property
    def path(self) -> Path:
        path = Path(self.data_dir)
        return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Config:
    camera: CameraConfig = field(default_factory=CameraConfig)
    gpio: GpioConfig = field(default_factory=GpioConfig)
    recognition: RecognitionConfig = field(default_factory=RecognitionConfig)
    liveness: LivenessConfig = field(default_factory=LivenessConfig)
    display: DisplayConfig = field(default_factory=DisplayConfig)
    storage: StorageConfig = field(default_factory=StorageConfig)


SECTIONS = {
    "camera": CameraConfig,
    "gpio": GpioConfig,
    "recognition": RecognitionConfig,
    "liveness": LivenessConfig,
    "display": DisplayConfig,
    "storage": StorageConfig,
}


def _check(config: Config) -> None:
    """Refuse settings that would silently weaken or break the door."""
    rec, live, gpio = config.recognition, config.liveness, config.gpio
    problems = []
    if gpio.ldr_type not in ("resistor", "capacitor", "module", "none"):
        problems.append('gpio.ldr_type must be "resistor", "capacitor", "module" or "none"')
    if len({gpio.pir_pin, gpio.led_pin, gpio.ldr_pin}) != 3:
        problems.append("the PIR, LED and LDR must use three different GPIO pins")
    if not rec.photos // 2 < rec.min_votes <= rec.photos:
        problems.append("recognition.min_votes must be more than half of recognition.photos")
    if not 0 < rec.unsure_above <= rec.threshold < 1:
        problems.append("recognition needs 0 < unsure_above <= threshold < 1")
    if live.steps < 1 or live.attempts < 1:
        problems.append("liveness.steps and liveness.attempts must be at least 1")
    if not 0 < live.turn < 1:
        problems.append("liveness.turn must be between 0 and 1")
    if problems:
        raise ConfigError("config.toml: " + "; ".join(problems))


def load_config(path: Path | None = None) -> Config:
    path = path or ROOT / "config.toml"
    if not path.exists():
        raise ConfigError(f"Settings file not found: {path}")
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path.name} is not valid: {error}") from error

    values = {}
    for name, section in raw.items():
        if name not in SECTIONS:
            raise ConfigError(f"Unknown section [{name}] in {path.name}")
        known = {f.name for f in fields(SECTIONS[name])}
        unknown = set(section) - known
        if unknown:
            raise ConfigError(f"Unknown setting in [{name}]: {', '.join(sorted(unknown))}")
        values[name] = SECTIONS[name](**section)
    config = Config(**values)
    _check(config)
    return config


@dataclass
class Secrets:
    telegram_token: str = field(default="", repr=False)
    telegram_chat_id: str = ""
    remote_password: str = field(default="", repr=False)

    @property
    def telegram_ready(self) -> bool:
        return bool(self.telegram_token and self.telegram_chat_id)


def secrets_path() -> Path:
    return ROOT / "secrets.json"


def load_secrets(path: Path | None = None) -> Secrets:
    """Read secrets.json. Environment variables AIPIGATE_* take priority."""
    path = path or secrets_path()
    stored = {}
    if path.exists():
        try:
            stored = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise ConfigError(f"{path.name} is damaged. Run: python -m aipigate setup") from error
    names = [f.name for f in fields(Secrets)]
    return Secrets(**{n: str(os.environ.get(f"AIPIGATE_{n.upper()}") or stored.get(n, "")) for n in names})


def save_secrets(secrets: Secrets, path: Path | None = None) -> Path:
    """Write secrets.json so that only the current user can read it."""
    path = path or secrets_path()
    data = {f.name: getattr(secrets, f.name) for f in fields(Secrets)}
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
    os.chmod(path, 0o600)
    return path
