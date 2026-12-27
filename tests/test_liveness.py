"""The head-turn rules, tested with a 3D head and a flat photo seen by a virtual camera."""

import numpy as np
import pytest

from aipigate.config import LivenessConfig
from aipigate.liveness import Direction, HeadTurnTest, Status, measure_pose, random_directions

# Eyes, nose and mouth corners in millimetres. The nose is 25 mm in front of the eyes.
HEAD = np.array([[-32, 0, 0], [32, 0, 0], [0, 35, -25], [-25, 65, -5], [25, 65, -5]], float)
FLAT = HEAD * [1, 1, 0]
LEFT, RIGHT = Direction.LEFT, Direction.RIGHT


def points(shape, yaw, roll=0.0):
    """Project the points. A positive yaw turns towards the person's left (image right)."""
    a, r = np.radians([yaw, roll])
    turn = np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
    lean = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    moved = shape @ (lean @ turn).T
    return 900 * moved[:, :2] / (moved[:, 2:] + 500) + [640, 360]


def play(directions, yaw_for, shape=HEAD, config=None, seconds=30.0):
    """Run a test where `yaw_for(direction)` gives the angle shown to the camera."""
    test = HeadTurnTest(config or LivenessConfig(), directions, 0.0)
    now = 0.0
    while not test.finished and now < seconds:
        now += 0.2
        test.update(now, measure_pose(points(shape, yaw_for(test.direction))), (640, 360), 150)
    return test


def follow(angle):
    return lambda direction: {LEFT: angle, RIGHT: -angle, None: 0}[direction]


@pytest.mark.parametrize("directions", [[LEFT, RIGHT], [RIGHT, LEFT], [LEFT, LEFT], [RIGHT, RIGHT]])
@pytest.mark.parametrize("angle", [28, 35, 45])
def test_a_real_head_passes(directions, angle):
    assert play(directions, follow(angle)).status is Status.PASSED


@pytest.mark.parametrize("angle", [0, 15, 30, 45, 60, 70])
def test_a_flat_photo_never_passes(angle):
    for sign in (1, -1):
        assert play([LEFT, RIGHT], follow(sign * angle), shape=FLAT).status is Status.FAILED


def test_wrong_side_fails():
    test = play([LEFT, RIGHT], follow(-35))
    assert test.status is Status.FAILED and "wrong side" in test.reason


def test_not_moving_fails_in_time():
    test = play([LEFT], follow(0))
    assert test.status is Status.FAILED and "in time" in test.reason


def test_face_that_disappears_fails():
    test = HeadTurnTest(LivenessConfig(), [LEFT], 0.0)
    test.update(0.2, measure_pose(points(HEAD, 0)), (640, 360), 150)
    assert test.tick(1.5) is Status.FAILED


def test_face_that_jumps_fails():
    test = HeadTurnTest(LivenessConfig(), [LEFT], 0.0)
    test.update(0.2, measure_pose(points(HEAD, 0)), (640, 360), 150)
    assert test.update(0.4, measure_pose(points(HEAD, 0)), (900, 360), 150) is Status.FAILED


def test_start_with_turned_head_is_not_accepted():
    test = HeadTurnTest(LivenessConfig(), [LEFT], 0.0)
    for step in range(1, 10):
        test.update(step * 0.2, measure_pose(points(HEAD, 40)), (640, 360), 150)
    assert test.status is Status.LOOK_STRAIGHT


def test_leaning_head_does_not_count_as_a_turn():
    assert abs(measure_pose(points(HEAD, 0, roll=25)).turn) < 0.02


def test_mirrored_camera_swaps_the_sides():
    shown = points(HEAD, 30)
    assert measure_pose(shown).turn == pytest.approx(-measure_pose(shown, mirrored=True).turn)


def test_directions_are_random():
    assert len({tuple(random_directions(2)) for _ in range(200)}) == 4


def test_a_late_reaction_is_forgiven():
    """The person is still finishing the previous movement when the arrow appears."""
    test = HeadTurnTest(LivenessConfig(), [LEFT], 0.0)
    now, asked = 0.0, None
    while not test.finished:
        now += 0.2
        asked = now if asked is None and test.direction else asked
        yaw = 0 if asked is None else -35 if now - asked < 0.8 else 35
        test.update(now, measure_pose(points(HEAD, yaw)), (640, 360), 150)
    assert test.status is Status.PASSED


def test_not_coming_back_to_the_centre_is_explained():
    test = HeadTurnTest(LivenessConfig(), [LEFT, RIGHT], 0.0)
    now = 0.0
    while not test.finished:
        now += 0.2
        yaw = 35 if test.direction or test.coming_back else 0
        test.update(now, measure_pose(points(HEAD, yaw)), (640, 360), 150)
    assert test.status is Status.FAILED and "centre" in test.reason


@pytest.mark.parametrize("start", [-14, 14])
@pytest.mark.parametrize("back", [-12, 0, 12])
@pytest.mark.parametrize("directions", [[LEFT, RIGHT], [RIGHT, LEFT], [LEFT, LEFT], [RIGHT, RIGHT]])
def test_an_imperfect_start_or_return_is_accepted(start, back, directions):
    test = HeadTurnTest(LivenessConfig(), directions, 0.0)
    now = 0.0
    while not test.finished:
        now += 0.2
        yaw = {LEFT: 45, RIGHT: -45, None: back if test.coming_back else start}[test.direction]
        test.update(now, measure_pose(points(HEAD, yaw)), (640, 360), 150)
    assert test.status is Status.PASSED, test.reason
