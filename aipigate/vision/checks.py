"""Three extra checks: mask on the face, person in the image, photo of a face."""

from __future__ import annotations

import cv2
import numpy as np

from .faces import Face
from .models import MASK_NETWORK, MASK_WEIGHTS, PERSON_DETECTOR, PHOTO_DETECTOR, require


def crop_around(image: np.ndarray, face: Face, scale: float) -> np.ndarray:
    """Cut a zone `scale` times larger than the face, moved to stay inside the image."""
    height, width = image.shape[:2]
    x, y, w, h = face.box
    scale = min(scale, (width - 1) / max(w, 1), (height - 1) / max(h, 1))
    new_w, new_h = w * scale, h * scale
    left = min(max(x + w / 2 - new_w / 2, 0), width - 1 - new_w)
    top_edge = min(max(y + h / 2 - new_h / 2, 0), height - 1 - new_h)
    return image[int(top_edge) : int(top_edge + new_h) + 1, int(left) : int(left + new_w) + 1]


class MaskDetector:
    """AIZOO model: does this face wear a mask?"""

    def __init__(self):
        self._net = cv2.dnn.readNetFromCaffe(require(MASK_NETWORK), require(MASK_WEIGHTS))
        self._outputs = self._net.getUnconnectedOutLayersNames()

    def has_mask(self, image: np.ndarray, face: Face, min_score: float = 0.6) -> bool:
        crop = crop_around(image, face, 2.0)
        self._net.setInput(cv2.dnn.blobFromImage(crop, 1 / 255.0, (260, 260), swapRB=True))
        scores = next(out for out in self._net.forward(self._outputs) if out.shape[-1] == 2)
        with_mask, without_mask = scores.reshape(-1, 2).max(axis=0)
        # Both scores can be high on a bearded or shaded face: that is not a mask.
        return bool(with_mask >= min_score and without_mask < 0.5)


class PersonDetector:
    """NanoDet model: is a person close to the door, even with the face hidden?"""

    _SIZE = 416
    _STRIDES = (8, 16, 32)
    _MEAN = np.array([103.53, 116.28, 123.675], np.float32)
    _STD = np.array([57.375, 57.12, 58.395], np.float32)

    def __init__(self, min_score: float = 0.5, min_height: float = 0.35):
        self._net = cv2.dnn.readNet(require(PERSON_DETECTOR))
        self._outputs = self._net.getUnconnectedOutLayersNames()
        self._min_score = min_score
        self._min_height = min_height

    def person_nearby(self, image: np.ndarray) -> bool:
        """True when a person fills at least `min_height` of the image height."""
        height, width = image.shape[:2]
        scale = self._SIZE / max(height, width)
        resized = cv2.resize(image, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
        square = np.zeros((self._SIZE, self._SIZE, 3), np.float32)
        square[: resized.shape[0], : resized.shape[1]] = resized
        self._net.setInput(cv2.dnn.blobFromImage((square - self._MEAN) / self._STD))
        outputs = self._net.forward(self._outputs)
        tallest = 0.0
        for stride, classes, boxes in zip(self._STRIDES, outputs[::2], outputs[1::2], strict=True):
            person = classes.reshape(-1, 80)[:, 0]  # class 0 of COCO is "person"
            keep = person >= self._min_score
            if not keep.any():
                continue
            bins = boxes.reshape(-1, 4, 8)[keep]
            bins = np.exp(bins - bins.max(axis=2, keepdims=True))
            distances = (bins / bins.sum(axis=2, keepdims=True)) @ np.arange(8) * stride
            tallest = max(tallest, float((distances[:, 1] + distances[:, 3]).max()))
        return tallest >= self._min_height * resized.shape[0]


class PhotoDetector:
    """MiniFASNet model: 1.0 = real skin, 0.0 = paper or screen."""

    def __init__(self):
        self._net = cv2.dnn.readNet(require(PHOTO_DETECTOR))

    def live_score(self, image: np.ndarray, face: Face) -> float:
        crop = cv2.resize(crop_around(image, face, 2.7), (80, 80))
        self._net.setInput(cv2.dnn.blobFromImage(crop))  # this model expects values 0-255
        return float(self._net.forward().ravel()[1])
