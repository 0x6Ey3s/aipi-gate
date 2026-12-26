"""The list of employees. Only face numbers are stored, never their photos."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

NAME_PATTERN = re.compile(r"[^\W_][\w '\-]{0,39}")


@dataclass(frozen=True)
class Match:
    name: str | None
    score: float


class People:
    """One .npz file per employee, so that removing someone is deleting one file."""

    def __init__(self, folder: Path):
        self._folder = folder
        self._faces: dict[str, np.ndarray] = {}
        for file in sorted(folder.glob("*.npz")):
            with np.load(file, allow_pickle=False) as data:
                self._faces[str(data["name"])] = data["faces"]

    @property
    def names(self) -> list[str]:
        return list(self._faces)

    def count(self, name: str) -> int:
        return len(self._faces[name])

    def saved_faces(self, name: str) -> np.ndarray:
        return self._faces[name]

    @staticmethod
    def check_name(name: str) -> str:
        name = " ".join(name.split())
        if not NAME_PATTERN.fullmatch(name):
            raise ValueError("Use 1 to 40 letters, digits, spaces, hyphens or apostrophes.")
        return name

    def _file(self, name: str) -> Path:
        return self._folder / (re.sub(r"[ ']", "_", name.casefold()) + ".npz")

    def add(self, name: str, faces: np.ndarray) -> None:
        """Save an employee, replacing an earlier registration with the same name."""
        name = self.check_name(name)
        self._folder.mkdir(parents=True, exist_ok=True)
        os.chmod(self._folder, 0o700)
        for known in list(self._faces):
            if self._file(known) == self._file(name):
                del self._faces[known]
        partial = self._folder / ".new.tmp"
        with open(partial, "wb") as file:
            np.savez(file, name=np.array(name), faces=np.asarray(faces, np.float32))
        os.chmod(partial, 0o600)
        os.replace(partial, self._file(name))
        self._faces[name] = np.asarray(faces, np.float32)

    def remove(self, name: str) -> bool:
        if name not in self._faces:
            return False
        self._file(name).unlink(missing_ok=True)
        del self._faces[name]
        return True

    def scores(self, face: np.ndarray) -> dict[str, float]:
        """Similarity with each employee: average of the 3 closest saved faces."""
        result = {}
        for name, saved in self._faces.items():
            closest = np.sort(saved @ face)[-3:]
            result[name] = float(closest.mean())
        return result

    def identify(self, face: np.ndarray, threshold: float) -> Match:
        scores = self.scores(face)
        if not scores:
            return Match(None, 0.0)
        best = max(scores, key=scores.get)
        return Match(best if scores[best] >= threshold else None, scores[best])
