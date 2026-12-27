"""Random head-turn test. A flat photo cannot pass it.

The nose stands out from the face. When a real head turns, the nose moves sideways
between the eyes. On a flat photo the nose stays in the middle: tilting the photo
mostly squeezes the eyes closer together. The test uses both signs.

This file contains only geometry and rules, so it is tested without a camera.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from .config import LivenessConfig


class Direction(StrEnum):
    LEFT = "left"
    RIGHT = "right"


class Status(StrEnum):
    LOOK_STRAIGHT = "look_straight"
    TURN = "turn"
    PASSED = "passed"
    FAILED = "failed"


@dataclass(frozen=True)
class HeadPose:
    turn: float  # nose position between the eyes: 0 = middle, + = the person's left
    width: float  # distance between the eyes / distance from eyes to mouth


def measure_pose(points: np.ndarray, mirrored: bool = False) -> HeadPose:
    """Compute the pose from the 5 face points of YuNet."""
    eye_a, eye_b, nose, mouth_a, mouth_b = points
    eye_line = eye_b - eye_a
    eyes = (eye_a + eye_b) / 2
    span = float(np.dot(eye_line, eye_line))
    face_height = float(np.linalg.norm((mouth_a + mouth_b) / 2 - eyes))
    if span < 1 or face_height < 1:
        raise ValueError("The face points are too close together")
    # Projecting on the eye line removes the effect of a head leaning to one side.
    turn = float(np.dot(nose - eyes, eye_line) / span)
    return HeadPose(-turn if mirrored else turn, span**0.5 / face_height)


def random_directions(steps: int, rng: random.Random | None = None) -> list[Direction]:
    rng = rng or random.SystemRandom()
    return [rng.choice(list(Direction)) for _ in range(steps)]


class HeadTurnTest:
    """Feed it one pose per image with `update`, until it passes or fails."""

    _STRAIGHT_IMAGES = 4  # images needed to learn the straight position
    _HOLD_IMAGES = 2  # images in a row needed to accept a turn
    _MAX_START_TURN = 0.18  # the head must be roughly straight at the start
    _CENTRE = 0.13  # back to straight between two turns
    _REACTION = 1.2  # seconds to react before a turn to the wrong side counts
    _MAX_GAP = 1.0  # seconds without a face: someone may be swapping photos
    _MAX_JUMP = 0.8  # sudden move, in face widths, between two close images

    def __init__(self, config: LivenessConfig, directions: list[Direction], start: float):
        self._config = config
        self._directions = directions
        self._step = 0
        self._deadline = start + config.seconds_per_step
        self._start_poses: deque[HeadPose] = deque(maxlen=self._STRAIGHT_IMAGES)
        self._straight: HeadPose | None = None
        self._must_centre = False
        self._good = self._wrong = 0
        self._wrong_from = start
        self._last_seen = start
        self._last_place: tuple[float, float, float] | None = None
        self.status = Status.LOOK_STRAIGHT
        self.reason = ""

    @property
    def direction(self) -> Direction | None:
        """The turn to show on the screen, or None when the person must look straight."""
        return self._directions[self._step] if self.status is Status.TURN else None

    @property
    def coming_back(self) -> bool:
        """True between two turns, while the head must return to the centre."""
        return self.status is Status.LOOK_STRAIGHT and self._must_centre

    @property
    def finished(self) -> bool:
        return self.status in (Status.PASSED, Status.FAILED)

    def fail(self, reason: str) -> Status:
        if not self.finished:
            self.status, self.reason = Status.FAILED, reason
        return self.status

    def tick(self, now: float) -> Status:
        """Check the clock. Call it for every image, with or without a face."""
        if self.finished:
            return self.status
        if now - self._last_seen > self._MAX_GAP:
            return self.fail("the face disappeared during the test")
        if now > self._deadline:
            late = "come back to the centre" if self._must_centre else "turn"
            return self.fail(f"the head did not {late} in time")
        return self.status

    def update(self, now: float, pose: HeadPose, centre: tuple[float, float], face_width: float) -> Status:
        if self.tick(now) in (Status.PASSED, Status.FAILED):
            return self.status
        if self._jumped(now, centre, face_width):
            return self.fail("the face changed place suddenly")
        self._last_seen = now
        if self._straight is None:
            self._learn_straight(now, pose)
        elif self._must_centre:
            self._check_return(now, pose)
        else:
            self._check_turn(now, pose)
        return self.status

    def _jumped(self, now: float, centre: tuple[float, float], face_width: float) -> bool:
        previous, self._last_place = self._last_place, (*centre, now)
        if previous is None or now - previous[2] > 0.4:
            return False
        moved = float(np.hypot(centre[0] - previous[0], centre[1] - previous[1]))
        return moved > self._MAX_JUMP * face_width

    def _learn_straight(self, now: float, pose: HeadPose) -> None:
        if abs(pose.turn) > self._MAX_START_TURN:
            self._start_poses.clear()
            return
        self._start_poses.append(pose)
        if len(self._start_poses) == self._STRAIGHT_IMAGES:
            self._straight = HeadPose(
                float(np.median([p.turn for p in self._start_poses])),
                float(np.median([p.width for p in self._start_poses])),
            )
            self._begin_turn(now)

    def _check_return(self, now: float, pose: HeadPose) -> None:
        """Accept the return as soon as the head has left the side it was turned to.

        Going a little past the centre is fine. The first position may also have been
        slightly turned, so a head that is really straight is always accepted.
        """
        moved = pose.turn - self._straight.turn
        if self._directions[self._step - 1] is Direction.RIGHT:
            moved = -moved
        is_straight = abs(pose.turn) < self._CENTRE
        if is_straight:
            self._straight = pose
        if is_straight or moved < self._CENTRE:
            self._begin_turn(now)

    def _begin_turn(self, now: float) -> None:
        self.status, self._must_centre = Status.TURN, False
        self._good = self._wrong = 0
        self._deadline = now + self._config.seconds_per_step
        self._wrong_from = now + self._REACTION

    def _depth(self, moved: float, pose: HeadPose) -> float:
        """Estimate how far the nose stands out, compared with the distance between the eyes.

        Turning by an angle A multiplies the visible eye distance by cos(A) and moves the
        nose by depth * tan(A). The first gives A, then the second gives the depth.
        """
        squeeze = min(max(pose.width / self._straight.width, 0.2), 0.995)
        return moved / float(np.tan(np.arccos(squeeze)))

    def _check_turn(self, now: float, pose: HeadPose) -> None:
        moved = pose.turn - self._straight.turn
        if self._directions[self._step] is Direction.RIGHT:
            moved = -moved
        is_turn = moved >= self._config.turn and self._depth(moved, pose) >= self._config.min_depth
        self._good = self._good + 1 if is_turn else 0
        is_wrong = moved <= -self._config.turn and now >= self._wrong_from
        self._wrong = self._wrong + 1 if is_wrong else 0
        if self._wrong >= self._HOLD_IMAGES:
            self.fail("the head turned to the wrong side")
        elif self._good >= self._HOLD_IMAGES:
            self._step += 1
            if self._step == len(self._directions):
                self.status = Status.PASSED
            else:
                self.status, self._must_centre = Status.LOOK_STRAIGHT, True
                self._deadline = now + self._config.seconds_per_step
