"""Journal of all visits (SQLite) and incident photos."""

from __future__ import annotations

import csv
import logging
import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import TextIO

import cv2
import numpy as np

log = logging.getLogger(__name__)

_COLUMNS = ("id", "time", "decision", "name", "score", "live_score", "seconds", "detail", "photo", "expected")


class Journal:
    def __init__(self, folder: Path, keep_days: int):
        self._photos = folder / "incidents"
        self._photos.mkdir(parents=True, exist_ok=True)
        os.chmod(folder, 0o700)
        self._file = folder / "journal.db"
        self._keep_days = keep_days
        with closing(self._connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS visits (id INTEGER PRIMARY KEY, time TEXT NOT NULL,"
                " decision TEXT NOT NULL, name TEXT, score REAL, live_score REAL, seconds REAL,"
                " detail TEXT, photo TEXT, expected TEXT)"
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._file, timeout=10)

    def save_photo(self, image: np.ndarray, decision: str) -> Path | None:
        path = self._photos / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{decision}.jpg"
        if not cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, 85]):
            log.error("The incident photo could not be saved")
            return None
        os.chmod(path, 0o600)
        return path

    def add(
        self,
        decision: str,
        name: str | None = None,
        score: float | None = None,
        live_score: float | None = None,
        seconds: float | None = None,
        detail: str = "",
        photo: Path | None = None,
        expected: str | None = None,
    ) -> None:
        when = datetime.now().isoformat(timespec="seconds")
        row = (when, decision, name, score, live_score, seconds, detail, photo and photo.name, expected)
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO visits (time, decision, name, score, live_score, seconds, detail, photo, expected)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                row,
            )

    def last(self, count: int = 20) -> list[tuple]:
        with closing(self._connect()) as db:
            return db.execute(f"SELECT {', '.join(_COLUMNS)} FROM visits ORDER BY id DESC LIMIT ?", (count,)).fetchall()

    def history(self, days: int, limit: int = 1000) -> list[dict]:
        """Events of the last `days` days (1 = today), newest first, without any name or photo."""
        start = (datetime.now() - timedelta(days=days - 1)).strftime("%Y-%m-%dT00:00:00")
        fields = ("time", "decision", "score", "live_score", "seconds", "detail")
        with closing(self._connect()) as db:
            rows = db.execute(
                f"SELECT {', '.join(fields)} FROM visits WHERE time >= ? ORDER BY id DESC LIMIT ?", (start, limit)
            ).fetchall()
        return [dict(zip(fields, row, strict=True)) for row in rows]

    def export(self, file: TextIO) -> int:
        writer = csv.writer(file)
        writer.writerow(_COLUMNS)
        with closing(self._connect()) as db:
            rows = db.execute(f"SELECT {', '.join(_COLUMNS)} FROM visits ORDER BY id").fetchall()
        writer.writerows(rows)
        return len(rows)

    def trial_counts(self) -> list[tuple[str, str, int]]:
        """(expected, decision, count) for visits recorded with `run --expect`."""
        with closing(self._connect()) as db:
            return db.execute(
                "SELECT expected, decision, COUNT(*) FROM visits WHERE expected IS NOT NULL"
                " AND decision NOT IN ('nobody', 'remote_refused', 'camera_fault') GROUP BY expected, decision"
            ).fetchall()

    def purge(self) -> int:
        """Delete incident photos older than the limit."""
        limit = time.time() - self._keep_days * 86400
        old = [photo for photo in self._photos.glob("*.jpg") if photo.stat().st_mtime < limit]
        for photo in old:
            photo.unlink(missing_ok=True)
        return len(old)
