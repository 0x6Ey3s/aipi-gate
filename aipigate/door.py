"""One visit at the door, from motion to decision."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from .camera import Camera
from .config import Config
from .decision import Decision, Identification, SeenFace, Verdict, identify_visit
from .display import Display
from .liveness import HeadTurnTest, Status, measure_pose, random_directions
from .people import People
from .vision.checks import MaskDetector, PersonDetector, PhotoDetector
from .vision.faces import Face, FaceEngine

log = logging.getLogger(__name__)


@dataclass
class Visit:
    """The result of a visit, ready for the journal and the alert."""

    decision: Decision
    name: str | None = None
    score: float = 0.0
    live_score: float | None = None
    detail: str = ""
    image: np.ndarray | None = None
    seconds: float = 0.0


class Vision:
    """All AI models, loaded once at the start."""

    def __init__(self, config: Config):
        self.faces = FaceEngine()
        self.masks = MaskDetector()
        self.persons = PersonDetector()
        self.photos = PhotoDetector() if config.liveness.photo_check else None


class Door:
    _MAX_ROUNDS = 3  # groups of photos before an unsure face is treated as unknown
    _STAYS = 5  # last images in a row where a person without a face is still there
    _SAME_PERSON = 0.36  # similarity required while the head is turned

    def __init__(
        self,
        config: Config,
        camera: Camera,
        vision: Vision,
        people: People,
        display: Display,
        clock: Callable[[], float] = time.monotonic,
    ):
        self._config = config
        self._camera = camera
        self._vision = vision
        self._people = people
        self._display = display
        self._clock = clock

    def check_visitor(self) -> Visit:
        """Run the complete check. Raises CameraError if the camera stops."""
        start = self._clock()
        visit = self._check()
        visit.seconds = self._clock() - start
        return visit

    def _check(self) -> Visit:
        self._display.show("look", "Please face the camera", step=1)
        image, person_seen = self._wait_for_face()
        if image is None:
            if person_seen is None:
                return Visit(Decision.NOBODY)
            return Visit(Decision.HIDDEN, detail="a person is present but shows no face", image=person_seen)

        found, image = self._identify()
        if found.verdict is Verdict.HIDDEN:
            return Visit(Decision.HIDDEN, detail="face covered by a mask", image=image)
        if found.verdict is Verdict.SEVERAL:
            return Visit(Decision.SEVERAL, detail="one person at a time", image=image)
        if found.verdict is not Verdict.EMPLOYEE:
            detail = "an unknown person is with someone else" if found.in_group else "face not registered"
            return Visit(Decision.UNKNOWN, score=found.score, detail=detail, image=image)
        return self._check_live(found)

    # --- Step 1: wait for a face -------------------------------------------------

    def _close_faces(self, image: np.ndarray) -> list[Face]:
        smallest = self._config.recognition.min_face_px
        return [face for face in self._vision.faces.detect(image) if face.width >= smallest]

    def _wait_for_face(self) -> tuple[np.ndarray | None, np.ndarray | None]:
        """Return (image with a face, None) or (None, last image with a person)."""
        deadline = self._clock() + self._config.recognition.approach_seconds
        in_a_row = 0  # someone who only walks past must not trigger an alert
        person_seen = None
        while self._clock() < deadline:
            image = self._camera.next_frame()
            if self._close_faces(image):
                return image, None
            if self._vision.persons.person_nearby(image):
                in_a_row += 1
                person_seen = image
                self._display.show("look", "Uncover your face and look at the camera", step=1)
            else:
                in_a_row = 0
        return None, person_seen if in_a_row >= self._STAYS else None

    # --- Step 2: who is it? ------------------------------------------------------

    def _identify(self) -> tuple[Identification, np.ndarray]:
        config = self._config.recognition
        found = Identification(Verdict.UNSURE)
        best_image, best_area = None, -1.0
        for _ in range(self._MAX_ROUNDS):
            photos = []
            for _ in range(config.photos):
                image = self._camera.next_frame()
                faces = self._close_faces(image)
                photos.append([self._recognise(image, face) for face in faces])
                area = faces[0].area if faces else 0.0
                if area > best_area:
                    best_image, best_area = image, area
            found = identify_visit(photos, config)
            log.info("Identification: %s %s %.2f", found.verdict.value, found.name or "", found.score)
            if found.verdict is not Verdict.UNSURE:
                break
        return found, best_image

    def _recognise(self, image: np.ndarray, face: Face) -> SeenFace:
        if self._vision.masks.has_mask(image, face):
            return SeenFace(None, 0.0, masked=True)
        vector = self._vision.faces.embed(image, face)
        match = self._people.identify(vector, self._config.recognition.threshold)
        return SeenFace(match.name, match.score)

    # --- Step 3: is it a live person? --------------------------------------------

    def _check_live(self, found: Identification) -> Visit:
        visit = Visit(Decision.PHOTO, found.name, found.score)
        for attempt in range(1, self._config.liveness.attempts + 1):
            passed, live_score, detail, image = self._head_turn(found.name)
            visit.live_score, visit.detail = live_score, detail
            visit.image = image if image is not None else visit.image
            log.info(
                "Live test %d: %s (live score %s) %s",
                attempt,
                "passed" if passed else "failed",
                "not measured" if live_score is None else f"{live_score:.2f}",
                detail,
            )
            if passed:
                visit.decision = Decision.GRANTED
                return visit
            if attempt < self._config.liveness.attempts:
                self._display.show("look", "Let's try again. Look straight at the camera", step=2)
        return visit

    def _head_turn(self, name: str) -> tuple[bool, float | None, str, np.ndarray | None]:
        config = self._config.liveness
        test = HeadTurnTest(config, random_directions(config.steps), self._clock())
        live_scores: list[float] = []
        strangers = 0
        last_image = None
        while not test.finished:
            self._show_instruction(test)
            image = self._camera.next_frame()
            now = self._clock()
            faces = self._close_faces(image)
            if not faces:
                test.tick(now)
                continue
            last_image = image
            if len(faces) > 1:
                test.fail("a second person appeared during the test")
                break
            face = faces[0]
            score = self._people.scores(self._vision.faces.embed(image, face)).get(name, 0.0)
            strangers = strangers + 1 if score < self._SAME_PERSON else 0
            if strangers >= 3:
                test.fail("the face changed during the test")
                break
            if score < self._SAME_PERSON:
                test.tick(now)
                continue
            if self._vision.photos and test.status is Status.LOOK_STRAIGHT:
                live_scores.append(self._vision.photos.live_score(image, face))
            try:
                pose = measure_pose(face.points, config.mirrored)
            except ValueError:
                continue
            test.update(now, pose, face.centre, face.width)

        live = float(np.median(live_scores)) if live_scores else None
        if test.status is not Status.PASSED:
            return False, live, test.reason, last_image
        if self._vision.photos and (live is None or live < config.min_live_score):
            return False, live, "the image looks like paper or a screen", last_image
        return True, live, "head turn passed", last_image

    def _show_instruction(self, test: HeadTurnTest) -> None:
        if test.coming_back:
            self._display.show("look", "Good! Now look straight again", step=2)
        elif test.direction is None:
            self._display.show("look", "Look straight at the camera", step=2)
        else:
            side = test.direction.value
            limit = self._config.liveness.seconds_per_step
            self._display.show(side, f"Turn your head clearly to your {side.upper()}", step=2, seconds=limit)
