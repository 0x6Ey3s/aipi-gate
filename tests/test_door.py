"""A complete visit, with a fake camera and fake AI models."""

from types import SimpleNamespace

import numpy as np
import pytest

from aipigate.config import Config
from aipigate.decision import Decision
from aipigate.display import Display
from aipigate.door import Door
from aipigate.people import People
from aipigate.vision.faces import Face
from tests.test_liveness import FLAT, HEAD, points

ALI = np.eye(128, dtype=np.float32)[0]
STRANGER = np.eye(128, dtype=np.float32)[1]


class Scene:
    """Plays the visitor, and stands for the camera and all the AI models."""

    def __init__(self, display, vectors=(ALI,), shape=HEAD, angle=35, masked=False, person=False, live=1.0):
        self.display, self.vectors, self.shape, self.angle = display, vectors, shape, angle
        self.masked, self.person, self.live = masked, person, live
        self.now = 0.0

    def clock(self):
        return self.now

    def next_frame(self, timeout=5):
        self.now += 0.2
        return np.zeros((720, 1280, 3), np.uint8)

    def detect(self, _image):
        yaw = {"left": self.angle, "right": -self.angle}.get(self.display.state()["kind"], 0)
        faces = []
        for index in range(len(self.vectors)):
            row = np.concatenate([[565, 285, 150 - index, 190], points(self.shape, yaw).ravel(), [0.9]])
            faces.append(Face(row.astype(np.float32)))
        return faces

    def embed(self, _image, face):
        return self.vectors[round(150 - face.width)]

    def has_mask(self, *_):
        return self.masked

    def person_nearby(self, _image):
        return self.person(self.now) if callable(self.person) else self.person

    def live_score(self, *_):
        return self.live


def visit(tmp_path, **options):
    display = Display()
    scene = Scene(display, **options)
    people = People(tmp_path)
    people.add("Ali", np.array([ALI] * 5))
    vision = SimpleNamespace(faces=scene, masks=scene, persons=scene, photos=scene)
    return Door(Config(), scene, vision, people, display, scene.clock).check_visitor()


def test_employee_is_let_in_quickly(tmp_path):
    result = visit(tmp_path)
    assert (result.decision, result.name) == (Decision.GRANTED, "Ali")
    assert result.seconds < 10


@pytest.mark.parametrize(
    ("options", "expected"),
    [
        ({"vectors": (STRANGER,)}, Decision.UNKNOWN),
        ({"masked": True}, Decision.HIDDEN),
        ({"shape": FLAT, "angle": 0}, Decision.PHOTO),
        ({"shape": FLAT, "angle": 50}, Decision.PHOTO),
        ({"angle": -35}, Decision.PHOTO),
        ({"live": 0.1}, Decision.PHOTO),
        ({"vectors": (ALI, STRANGER)}, Decision.UNKNOWN),
        ({"vectors": ()}, Decision.NOBODY),
        ({"vectors": (), "person": True}, Decision.HIDDEN),
        ({"vectors": (), "person": lambda now: now < 3}, Decision.NOBODY),
    ],
)
def test_everyone_else_is_refused(tmp_path, options, expected):
    result = visit(tmp_path, **options)
    assert result.decision is expected
    assert result.image is not None or expected is Decision.NOBODY


def test_swapping_the_person_during_the_head_turn_fails(tmp_path):
    display = Display()
    scene = Scene(display)
    scene.embed = lambda *_: ALI if display.state()["kind"] == "look" else STRANGER
    people = People(tmp_path)
    people.add("Ali", np.array([ALI] * 5))
    vision = SimpleNamespace(faces=scene, masks=scene, persons=scene, photos=scene)
    result = Door(Config(), scene, vision, people, display, scene.clock).check_visitor()
    assert result.decision is Decision.PHOTO and "changed" in result.detail
