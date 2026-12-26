"""Face detection (YuNet) and face recognition (SFace)."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .models import FACE_DETECTOR, FACE_RECOGNISER, require


@dataclass(frozen=True)
class Face:
    """One detected face. `row` is the raw YuNet line: box, 5 points, score."""

    row: np.ndarray

    @property
    def box(self) -> tuple[float, float, float, float]:
        x, y, w, h = self.row[:4]
        return float(x), float(y), float(w), float(h)

    @property
    def width(self) -> float:
        return float(self.row[2])

    @property
    def area(self) -> float:
        return float(self.row[2] * self.row[3])

    @property
    def centre(self) -> tuple[float, float]:
        x, y, w, h = self.box
        return x + w / 2, y + h / 2

    @property
    def points(self) -> np.ndarray:
        """Image-left eye, image-right eye, nose, two mouth corners."""
        return self.row[4:14].reshape(5, 2)


class FaceEngine:
    def __init__(self, detect_width: int = 640, min_score: float = 0.75):
        self._detect_width = detect_width
        self._detector = cv2.FaceDetectorYN.create(require(FACE_DETECTOR), "", (320, 320), min_score)
        self._recogniser = cv2.FaceRecognizerSF.create(require(FACE_RECOGNISER), "")

    def detect(self, image: np.ndarray) -> list[Face]:
        """Find faces, largest first. Coordinates are those of the given image."""
        height, width = image.shape[:2]
        scale = min(1.0, self._detect_width / width)
        small = image if scale == 1 else cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        self._detector.setInputSize((small.shape[1], small.shape[0]))
        _, rows = self._detector.detect(small)
        if rows is None:
            return []
        rows = rows.copy()
        rows[:, :14] /= scale
        return sorted((Face(row) for row in rows), key=lambda face: face.area, reverse=True)

    def embed(self, image: np.ndarray, face: Face) -> np.ndarray:
        """Turn a face into 128 numbers of total length 1."""
        aligned = self._recogniser.alignCrop(image, face.row)
        vector = self._recogniser.feature(aligned).ravel().astype(np.float32)
        return vector / max(float(np.linalg.norm(vector)), 1e-9)
