"""Register an employee from the camera."""

from __future__ import annotations

import time
from dataclasses import dataclass

import cv2
import numpy as np

from .camera import Camera
from .config import Config
from .liveness import measure_pose
from .people import People
from .vision.checks import PhotoDetector
from .vision.faces import FaceEngine

_STAGES = (
    ("Look straight at the camera", 6, -0.15, 0.15),
    ("Turn your head slightly to your left", 3, 0.08, 0.40),
    ("Turn your head slightly to your right", 3, -0.40, -0.08),
)


class EnrollError(Exception):
    """The registration failed. The message explains what to do."""


@dataclass(frozen=True)
class Enrollment:
    name: str
    saved: int
    live_score: float | None


def _is_sharp(image: np.ndarray, box: tuple[float, float, float, float]) -> bool:
    x, y, w, h = (max(0, int(value)) for value in box)
    face = cv2.cvtColor(image[y : y + h, x : x + w], cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(cv2.resize(face, (160, 160)), cv2.CV_64F).var() > 25


def _capture(config: Config, camera: Camera, engine: FaceEngine, photos: PhotoDetector | None, seconds: float):
    """Collect face vectors for each head position."""
    vectors, live_scores = [], []
    for text, wanted, lowest, highest in _STAGES:
        print(f"\n>> {text}")
        taken, deadline, hint = 0, time.monotonic() + seconds, ""
        while taken < wanted:
            if time.monotonic() > deadline:
                raise EnrollError(f"Not enough good images for: {text}. {hint}".strip())
            image = camera.next_frame()
            faces = engine.detect(image)
            if len(faces) != 1:
                hint = "No face was visible." if not faces else "Only one person must be visible."
                continue
            face = faces[0]
            if face.width < config.recognition.min_face_px:
                hint = "Come closer to the camera."
                continue
            if not _is_sharp(image, face.box):
                hint = "The image is blurred: add light or clean the lens."
                continue
            if not lowest <= measure_pose(face.points, config.liveness.mirrored).turn <= highest:
                hint = "The head position was not right."
                continue
            vectors.append(engine.embed(image, face))
            if photos and lowest < 0 < highest:
                live_scores.append(photos.live_score(image, face))
            taken += 1
            print(f"   photo {taken}/{wanted}")
            time.sleep(0.25)
    return np.array(vectors), float(np.median(live_scores)) if live_scores else None


def enroll(
    config: Config, camera: Camera, people: People, name: str, add: bool = False, seconds: float = 25
) -> Enrollment:
    name = people.check_name(name)
    if add and name not in people.names:
        raise EnrollError(f"{name} is not registered yet. Run the command without --add first.")
    engine = FaceEngine()
    photos = PhotoDetector() if config.liveness.photo_check else None
    vectors, live = _capture(config, camera, engine, photos, seconds)

    centre = vectors.mean(axis=0)
    centre /= np.linalg.norm(centre)
    if float((vectors @ centre).min()) < config.recognition.unsure_above:
        raise EnrollError("The photos do not all show the same person. Start again, alone in front of the camera.")
    others = {other: score for other, score in people.scores(centre).items() if other != name}
    if others and max(others.values()) >= config.recognition.threshold:
        raise EnrollError(f"This face is already registered as {max(others, key=others.get)}.")
    if add:
        if people.scores(centre)[name] < config.recognition.unsure_above:
            raise EnrollError(f"This face does not look like {name}.")
        vectors = np.vstack([people.saved_faces(name), vectors])
    people.add(name, vectors)
    return Enrollment(name, len(vectors), live)
