"""The rules of the door: from a few analysed photos to one verdict."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import StrEnum

from .config import RecognitionConfig


class Decision(StrEnum):
    GRANTED = "granted"
    UNKNOWN = "unknown"
    HIDDEN = "hidden"
    PHOTO = "photo"
    SEVERAL = "several"
    NOBODY = "nobody"
    CAMERA_FAULT = "camera_fault"
    REMOTE_REFUSED = "remote_refused"

    @property
    def is_alert(self) -> bool:
        return self not in (Decision.GRANTED, Decision.NOBODY, Decision.SEVERAL)

    @property
    def title(self) -> str:
        return _TITLES[self]


_TITLES = {
    Decision.GRANTED: "Access granted",
    Decision.UNKNOWN: "Unknown person at the door",
    Decision.HIDDEN: "CRITICAL: hidden face at the door",
    Decision.PHOTO: "CRITICAL: possible photo of an employee",
    Decision.SEVERAL: "Several employees: one at a time",
    Decision.NOBODY: "Motion, but nobody at the door",
    Decision.CAMERA_FAULT: "TECHNICAL: the camera does not respond",
    Decision.REMOTE_REFUSED: "SECURITY: remote order refused",
}


@dataclass(frozen=True)
class SeenFace:
    name: str | None  # employee name, or None below the threshold
    score: float  # similarity with the closest employee
    masked: bool = False


class Verdict(StrEnum):
    EMPLOYEE = "employee"
    UNKNOWN = "unknown"
    HIDDEN = "hidden"
    SEVERAL = "several"
    UNSURE = "unsure"


@dataclass(frozen=True)
class Identification:
    verdict: Verdict
    name: str | None = None
    score: float = 0.0
    in_group: bool = False


def identify_visit(photos: list[list[SeenFace]], config: RecognitionConfig) -> Identification:
    """Vote over the photos. One bad photo can never decide alone."""
    need = config.min_votes
    seen = [faces for faces in photos if faces]
    if len(seen) < need:
        return Identification(Verdict.UNSURE)
    if sum(any(face.masked for face in faces) for faces in seen) >= need:
        return Identification(Verdict.HIDDEN)

    group = [faces for faces in seen if len(faces) > 1]
    if len(group) >= need:
        stranger = sum(any(face.name is None for face in faces) for faces in group)
        return Identification(Verdict.UNKNOWN if stranger >= need else Verdict.SEVERAL, in_group=True)

    main = [faces[0] for faces in seen]  # faces are sorted, largest first
    name, votes = Counter(face.name for face in main).most_common(1)[0]
    scores = [face.score for face in main if face.name == name]
    average = sum(scores) / len(scores)
    if votes < need:
        return Identification(Verdict.UNSURE, score=average)
    if name is not None:
        return Identification(Verdict.EMPLOYEE, name, average)
    if average >= config.unsure_above:  # looks a little like an employee: check again
        return Identification(Verdict.UNSURE, score=average)
    return Identification(Verdict.UNKNOWN, score=average)
