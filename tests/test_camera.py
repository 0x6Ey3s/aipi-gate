"""The webcam is unplugged, then plugged in again under another number."""

import time

import cv2
import numpy as np
import pytest

from aipigate import camera as camera_module
from aipigate.camera import Camera, CameraError
from aipigate.config import CameraConfig


class FakeCapture:
    plugged = {0}  # the numbers where a webcam answers now

    def __init__(self, source, _backend):
        self.source = source
        self.opened = source in self.plugged

    def isOpened(self):
        return self.opened

    def set(self, *_):
        return True

    def read(self):
        time.sleep(0.01)
        if self.source not in self.plugged:
            raise cv2.error("(-215:Assertion failed) !buf.empty() in function 'imdecode_'")
        return True, np.full((4, 4, 3), self.source, np.uint8)

    def release(self):
        self.opened = False


def test_unplugged_then_plugged_in_again(monkeypatch):
    monkeypatch.setattr(camera_module.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(FakeCapture, "plugged", {0})
    with Camera(CameraConfig(), stale_after=0.3) as camera:
        assert camera.next_frame(2)[0, 0, 0] == 0 and camera.healthy()
        FakeCapture.plugged = set()
        with pytest.raises(CameraError):
            for _ in range(5):
                camera.next_frame(0.5)
        assert not camera.healthy()
        FakeCapture.plugged = {2}
        assert camera.next_frame(5)[0, 0, 0] == 2 and camera.healthy()
