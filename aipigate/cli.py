"""Commands: python -m aipigate <command>"""

from __future__ import annotations

import argparse
import getpass
import logging
import secrets as random_secrets
import signal
import sys
import time
from dataclasses import replace
from pathlib import Path

from .camera import Camera, CameraError
from .config import Config, ConfigError, Secrets, load_config, load_secrets, save_secrets
from .hardware import GpioHardware, HardwareError, KeyboardHardware
from .journal import Journal
from .people import People
from .report import CORRECT, build_report
from .telegram import TelegramClient, TelegramError
from .vision.models import ModelError


def cmd_setup(_args, _config: Config) -> int:
    """Telegram token, chat and remote password, saved in secrets.json."""
    current = load_secrets()
    print("Create a bot with @BotFather in Telegram first (see docs/3-telegram.md).")
    token = getpass.getpass("Bot token (hidden while you paste it, Enter to keep the current one): ").strip()
    token = token or current.telegram_token
    chat_id = current.telegram_chat_id
    if token:
        client = TelegramClient(token)
        print(f"Bot found: @{client.bot_name()}")
        input("Send any message to this bot from your phone, then press Enter here... ")
        chats = list(client.find_chats().items())
        if not chats:
            print("No message received. Write to the bot, then run this command again.")
            return 1
        for number, (_, name) in enumerate(chats, 1):
            print(f"  {number}. {name}")
        choice = input("Which chat receives the alerts? [1] ").strip() or "1"
        if not choice.isdigit() or not 1 <= int(choice) <= len(chats):
            print("This number is not in the list.")
            return 1
        chat_id = chats[int(choice) - 1][0]
        TelegramClient(token, chat_id).send_text("AiPi Gate is connected. Alerts will arrive here.")
        print("Test message sent.")
    password = current.remote_password or random_secrets.token_urlsafe(12)
    path = save_secrets(Secrets(token, chat_id, password))
    print(f"\nSaved in {path.name}, readable only by you.")
    print(f"Remote control password (keep it for tools/remote.py): {password}")
    return 0


def cmd_telegram_test(_args, _config: Config) -> int:
    saved = load_secrets()
    if not saved.telegram_ready:
        print("Telegram is not configured. Run: python -m aipigate setup")
        return 1
    TelegramClient(saved.telegram_token, saved.telegram_chat_id).send_text("AiPi Gate test: Telegram works.")
    print("Message sent. Check your phone.")
    return 0


def cmd_doctor(_args, config: Config) -> int:
    from .doctor import run_doctor

    return 0 if run_doctor(config, load_secrets()) else 1


def cmd_enroll(args, config: Config) -> int:
    from .enroll import EnrollError, enroll

    if input(f"Does {args.name} agree in writing to register their face? (yes/no) ").strip().lower() != "yes":
        print("Registration cancelled: consent is required.")
        return 1
    hardware = GpioHardware(config.gpio) if args.night else None
    try:
        with Camera(config.camera) as camera:
            people = People(config.storage.path / "people")
            if hardware:
                hardware.led(True)
                time.sleep(0.7)
            result = enroll(config, camera, people, args.name, args.add)
    except (EnrollError, ValueError) as error:
        print(f"\nNot registered. {error}")
        return 1
    finally:
        if hardware:
            hardware.led(False)
            hardware.close()
    print(f"\n{result.name} is registered ({result.saved} face samples, no photo kept).")
    if result.live_score is not None:
        print(f"Live score: {result.live_score:.2f} (minimum in config.toml: {config.liveness.min_live_score:.2f})")
        if result.live_score < config.liveness.min_live_score + 0.15:
            print("This is low: this person could be refused. Improve the light, or see docs/5-tests-and-demo.md")
    return 0


def cmd_people(_args, config: Config) -> int:
    people = People(config.storage.path / "people")
    for name in people.names:
        print(f"{name} ({people.count(name)} samples)")
    if not people.names:
        print("Nobody is registered.")
    return 0


def cmd_remove(args, config: Config) -> int:
    removed = People(config.storage.path / "people").remove(args.name)
    print(f"{args.name} was deleted." if removed else f"{args.name} is not registered.")
    return 0 if removed else 1


def cmd_light(_args, config: Config) -> int:
    """Show the light level, to choose dark_below."""
    hardware = GpioHardware(config.gpio)
    print("Cover and uncover the LDR. Stop with Ctrl+C.")
    try:
        while True:
            level = hardware.light_level()
            text = "no sensor" if level is None else f"{level:.2f}"
            print(f"\rlight {text}   {'DARK  ' if hardware.is_dark() else 'BRIGHT'}", end="", flush=True)
            time.sleep(0.3)
    finally:
        print()
        hardware.close()


def cmd_live_check(args, config: Config) -> int:
    """Show the live score and the head position, to tune [liveness]."""
    from .liveness import measure_pose
    from .vision.checks import PhotoDetector
    from .vision.faces import FaceEngine

    engine, photos = FaceEngine(), PhotoDetector()
    print("Turn your head, then show a photo of a face. Stop with Ctrl+C.")
    end = time.monotonic() + args.seconds
    with Camera(config.camera) as camera:
        while time.monotonic() < end:
            image = camera.next_frame()
            faces = engine.detect(image)
            if not faces:
                print("no face")
            else:
                face = faces[0]
                turn = measure_pose(face.points, config.liveness.mirrored).turn
                side = "straight" if abs(turn) < 0.1 else "LEFT" if turn > 0 else "RIGHT"
                score = photos.live_score(image, face)
                print(f"face {face.width:4.0f} px   turn {turn:+.2f} {side:<8}   live score {score:.2f}")
            time.sleep(0.4)
    return 0


def cmd_run(args, config: Config) -> int:
    from .app import App

    if args.camera:
        config = replace(config, camera=replace(config.camera, source=args.camera))
    if args.keyboard or args.no_wait:
        config = replace(config, gpio=replace(config.gpio, pir_warmup_seconds=0))
    hardware = KeyboardHardware() if args.keyboard else GpioHardware(config.gpio)
    try:
        app = App(config, load_secrets(), hardware, args.expect)
        for name in (signal.SIGINT, signal.SIGTERM):
            signal.signal(name, lambda *_: app.stop())
        app.run()
    finally:
        hardware.close()
    return 0


def cmd_events(args, config: Config) -> int:
    journal = Journal(config.storage.path, config.storage.keep_days)
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as file:
            print(f"{journal.export(file)} visits written to {args.csv}")
        return 0
    for _, when, decision, name, score, live, seconds, detail, *_ in reversed(journal.last(args.count)):
        numbers = "  ".join(
            f"{label} {value:.2f}" for label, value in (("score", score), ("live", live), ("s", seconds)) if value
        )
        print(f"{when}  {decision:<14} {name or '-':<12} {numbers}  {detail}")
    return 0


def cmd_report(_args, config: Config) -> int:
    print(build_report(Journal(config.storage.path, config.storage.keep_days).trial_counts()))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m aipigate", description="Face access control for a door")
    parser.add_argument("--config", type=Path, help="another config.toml")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name: str, function, text: str) -> argparse.ArgumentParser:
        command = commands.add_parser(name, help=text, description=text)
        command.set_defaults(function=function)
        return command

    add("setup", cmd_setup, "connect Telegram and create the remote password")
    add("telegram-test", cmd_telegram_test, "send a test message")
    add("doctor", cmd_doctor, "check camera, sensors, models and Telegram")
    command = add("enroll", cmd_enroll, "register an employee")
    command.add_argument("name")
    command.add_argument("--add", action="store_true", help="add samples to someone already registered")
    command.add_argument("--night", action="store_true", help="switch the LED on during the photos")
    add("people", cmd_people, "list the employees")
    add("remove", cmd_remove, "delete an employee").add_argument("name")
    add("light", cmd_light, "show the light level, to tune the LDR")
    command = add("live-check", cmd_live_check, "show the live score and head position")
    command.add_argument("--seconds", type=float, default=60)
    command = add("run", cmd_run, "start the door")
    command.add_argument("--keyboard", action="store_true", help="no sensors: press Enter to simulate motion")
    command.add_argument("--camera", help="another camera: number, address or video file")
    command.add_argument("--no-wait", action="store_true", help="skip the PIR warm-up")
    command.add_argument("--expect", choices=list(CORRECT), help="test mode: who is presented at the door")
    command = add("events", cmd_events, "show the last visits")
    command.add_argument("--count", type=int, default=20)
    command.add_argument("--csv", help="write all visits to a CSV file")
    add("report", cmd_report, "show the test results")
    return parser


def main(arguments: list[str] | None = None) -> int:
    args = build_parser().parse_args(arguments)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)-7s %(message)s", datefmt="%H:%M:%S")
    try:
        return args.function(args, load_config(args.config))
    except KeyboardInterrupt:
        return 130
    except (ConfigError, HardwareError, CameraError, TelegramError, ModelError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
