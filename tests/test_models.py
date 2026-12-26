"""Load and run the real AI models. Skipped until scripts/download_models.py has run."""

import numpy as np
import pytest

from aipigate.vision.checks import MaskDetector, PersonDetector, PhotoDetector
from aipigate.vision.faces import Face, FaceEngine
from aipigate.vision.models import ALL_MODELS
from tests.test_liveness import HEAD, points

pytestmark = pytest.mark.skipif(
    not all(model.path.is_file() for model in ALL_MODELS), reason="the AI models are not downloaded"
)

IMAGES = [
    np.full((720, 1280, 3), 90, np.uint8),
    np.random.default_rng(0).integers(0, 255, (480, 640, 3), np.uint8),
    np.zeros((640, 480, 3), np.uint8),
]


@pytest.mark.parametrize("image", IMAGES)
def test_empty_images_contain_nobody(image):
    assert FaceEngine().detect(image) == []
    assert PersonDetector().person_nearby(image) is False


def test_every_model_accepts_a_face_even_at_the_edge():
    image = IMAGES[0]
    engine, masks, photos = FaceEngine(), MaskDetector(), PhotoDetector()
    for x, y in ((565, 285), (-20, -10), (1200, 600)):
        row = np.concatenate([[x, y, 150, 190], points(HEAD, 0).ravel(), [0.9]]).astype(np.float32)
        face = Face(row)
        assert np.linalg.norm(engine.embed(image, face)) == pytest.approx(1, abs=1e-3)
        assert isinstance(masks.has_mask(image, face), bool)
        assert 0 <= photos.live_score(image, face) <= 1
