import pytest

from aipigate.config import RecognitionConfig
from aipigate.decision import SeenFace, Verdict, identify_visit

ALI = SeenFace("Ali", 0.8)
SARA = SeenFace("Sara", 0.7)
STRANGER = SeenFace(None, 0.1)
ALMOST = SeenFace(None, 0.45)
MASKED = SeenFace(None, 0.0, masked=True)


@pytest.mark.parametrize(
    ("photos", "expected"),
    [
        ([[ALI]] * 5, Verdict.EMPLOYEE),
        ([[ALI]] * 3 + [[STRANGER]] * 2, Verdict.EMPLOYEE),
        ([[ALI]] * 2 + [[STRANGER]] * 3, Verdict.UNKNOWN),
        ([[STRANGER]] * 5, Verdict.UNKNOWN),
        ([[ALMOST]] * 5, Verdict.UNSURE),
        ([[ALI], [ALI], [SARA], [SARA], [STRANGER]], Verdict.UNSURE),
        ([[MASKED]] * 3 + [[ALI]] * 2, Verdict.HIDDEN),
        ([[ALI, STRANGER]] * 5, Verdict.UNKNOWN),
        ([[ALI, SARA]] * 5, Verdict.SEVERAL),
        ([[ALI, MASKED]] * 5, Verdict.HIDDEN),
        ([[]] * 5, Verdict.UNSURE),
        ([[ALI]] * 2 + [[]] * 3, Verdict.UNSURE),
    ],
)
def test_votes(photos, expected):
    assert identify_visit(photos, RecognitionConfig()).verdict is expected


def test_the_name_and_average_are_returned():
    found = identify_visit([[ALI]] * 5, RecognitionConfig())
    assert found.name == "Ali" and found.score == pytest.approx(0.8)
