"""Where the AI models are, where they come from, and how to verify them."""

from __future__ import annotations

import hashlib
import os
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from ..config import ROOT

MODEL_DIR = ROOT / "models"
_ZOO = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"
_AIZOO = "https://raw.githubusercontent.com/AIZOOTech/FaceMaskDetection/master/models"


class ModelError(Exception):
    """A model file is missing or damaged."""


@dataclass(frozen=True)
class Model:
    filename: str
    sha256: str
    url: str | None  # None: the file is part of this repository

    @property
    def path(self) -> Path:
        return MODEL_DIR / self.filename

    def is_valid(self) -> bool:
        if not self.path.is_file():
            return False
        return hashlib.sha256(self.path.read_bytes()).hexdigest() == self.sha256


FACE_DETECTOR = Model(
    "yunet.onnx",
    "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    f"{_ZOO}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
)
FACE_RECOGNISER = Model(
    "sface.onnx",
    "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    f"{_ZOO}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
)
PERSON_DETECTOR = Model(
    "nanodet.onnx",
    "4b82da9944b88577175ee23a459dce2e26e6e4be573def65b1055dc2d9720186",
    f"{_ZOO}/object_detection_nanodet/object_detection_nanodet_2022nov.onnx",
)
MASK_WEIGHTS = Model(
    "face_mask_detection.caffemodel",
    "3c2e89cffdc9459a69dd5c2e4c1ca263e6488a56a5a37d81ca2ff32344fbf740",
    f"{_AIZOO}/face_mask_detection.caffemodel",
)
MASK_NETWORK = Model(
    "face_mask_detection.prototxt",
    "8de363802d3557f3d9ff7e72dd61eead60f5e9e145bb962d7979b99ff85d4212",
    f"{_AIZOO}/face_mask_detection.prototxt",
)
PHOTO_DETECTOR = Model(
    "minifasnet_v2_80x80.onnx", "8595b1723a956751a963d5ac38d781bc8617b212fae066897198ce04cda7fbf0", None
)

ALL_MODELS = (FACE_DETECTOR, FACE_RECOGNISER, PERSON_DETECTOR, MASK_WEIGHTS, MASK_NETWORK, PHOTO_DETECTOR)


def require(model: Model) -> str:
    """Return the path of a model as text, or explain how to get it."""
    if not model.path.is_file():
        raise ModelError(f"Model {model.filename} is missing. Run: python scripts/download_models.py")
    return str(model.path)


def download(model: Model) -> bool:
    """Download one model if needed. Returns True when a download happened."""
    if model.is_valid():
        return False
    if model.url is None:
        raise ModelError(f"{model.filename} belongs to the repository. Restore it with: git checkout -- models")
    MODEL_DIR.mkdir(exist_ok=True)
    partial = model.path.with_suffix(model.path.suffix + ".part")
    with urllib.request.urlopen(model.url, timeout=60) as response:  # noqa: S310 (fixed https URLs)
        partial.write_bytes(response.read())
    if hashlib.sha256(partial.read_bytes()).hexdigest() != model.sha256:
        partial.unlink()
        raise ModelError(f"{model.filename} was damaged during the download. Try again.")
    os.replace(partial, model.path)
    return True
