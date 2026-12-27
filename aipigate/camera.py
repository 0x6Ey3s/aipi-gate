"""Camera that always returns the newest image and reconnects by itself."""

from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from .config import CameraConfig

log = logging.getLogger(__name__)


class CameraError(Exception):
    """The camera gives no image."""


class Camera:
    """Reads images in a background thread.

    A webcam keeps old images in a buffer. Reading all the time and keeping only the
    newest one means a decision never uses an image from several seconds ago. Images
    stay in memory; nothing is written to disk here.
    """

    def __init__(self, config: CameraConfig, stale_after: float = 3.0):
        self._config = config
        self._stale_after = stale_after
        self._condition = threading.Condition()
        self._frame: np.ndarray | None = None
        self._count = 0
        self._time = 0.0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="camera", daemon=True)

    def start(self) -> Camera:
        self._thread.start()
        return self

    def close(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3)

    def __enter__(self) -> Camera:
        return self.start()

    def __exit__(self, *_) -> None:
        self.close()

    def healthy(self) -> bool:
        with self._condition:
            return self._frame is not None and time.monotonic() - self._time < self._stale_after

    def latest(self) -> np.ndarray | None:
        """The newest image, without waiting. None if there is none or it is too old."""
        if not self.healthy():
            return None
        with self._condition:
            return self._frame.copy()

    def next_frame(self, timeout: float = 5.0) -> np.ndarray:
        """Wait for an image taken after this call."""
        deadline = time.monotonic() + timeout
        with self._condition:
            seen = self._count
            while self._count == seen:
                left = deadline - time.monotonic()
                if left <= 0 or self._stop.is_set():
                    raise CameraError("The camera gives no image. Check the USB cable.")
                self._condition.wait(left)
            return self._frame.copy()

    def _open(self, source: int | str) -> cv2.VideoCapture:
        if isinstance(source, str) and source.isdigit():
            source = int(source)
        is_device = isinstance(source, int) or str(source).startswith("/dev/")
        backend = cv2.CAP_V4L2 if is_device and sys.platform == "linux" else cv2.CAP_ANY
        capture = cv2.VideoCapture(source, backend)
        if is_device and capture.isOpened():
            # MJPG first: raw images are too heavy for USB 2 in high definition.
            capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            capture.set(cv2.CAP_PROP_FRAME_WIDTH, self._config.width)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self._config.height)
            capture.set(cv2.CAP_PROP_FPS, self._config.fps)
        return capture

    @staticmethod
    def _read(capture: cv2.VideoCapture) -> tuple[bool, np.ndarray | None]:
        """Read one image. OpenCV raises an error when the webcam is unplugged."""
        try:
            return capture.read()
        except cv2.error:
            return False, None

    def _open_any(self) -> cv2.VideoCapture:
        """Open the chosen webcam, or its new number after it was plugged in again."""
        capture = self._open(self._config.source)
        if isinstance(self._config.source, int) and not capture.isOpened():
            for number in range(4):
                if number != self._config.source:
                    capture.release()
                    capture = self._open(number)
                    if capture.isOpened():
                        break
        return capture

    def _is_file(self) -> bool:
        source = self._config.source
        return isinstance(source, str) and not source.startswith("/dev/") and Path(source).is_file()

    def _loop(self) -> None:
        delay = 1.0
        is_file = self._is_file()
        while not self._stop.is_set():
            capture = self._open_any()
            failures = 0
            while capture.isOpened() and not self._stop.is_set():
                ok, frame = self._read(capture)
                if not ok or frame is None or frame.size == 0:
                    failures += 1
                    if is_file or failures >= 10:
                        break
                    self._stop.wait(0.05)
                    continue
                failures, delay = 0, 1.0
                with self._condition:
                    self._frame = frame
                    self._count += 1
                    self._time = time.monotonic()
                    self._condition.notify_all()
                if is_file:  # play a video file at its normal speed
                    self._stop.wait(1 / (capture.get(cv2.CAP_PROP_FPS) or 25))
            capture.release()
            if is_file:
                continue  # loop the video
            if not self._stop.is_set():
                log.warning("Camera not available, new attempt in %.0f s", delay)
                self._stop.wait(delay)
                delay = min(delay * 2, 10)
