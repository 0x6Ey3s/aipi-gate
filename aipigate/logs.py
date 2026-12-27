"""Keeps the latest messages of the program in memory, for the control page."""

from __future__ import annotations

import logging
import re
from collections import deque
from datetime import datetime


class RecentLogs(logging.Handler):
    def __init__(self, size: int = 200):
        super().__init__(logging.INFO)
        self._lines: deque[dict] = deque(maxlen=size)

    def emit(self, record: logging.LogRecord) -> None:
        when = datetime.fromtimestamp(record.created).strftime("%H:%M:%S")
        self._lines.append({"time": when, "level": record.levelname, "text": record.getMessage()})

    def lines(self, names: list[str]) -> list[dict]:
        """Newest first. The names of the employees are hidden: the page has no password."""
        lines = [dict(line) for line in reversed(self._lines.copy())]
        if names:
            longest_first = sorted(names, key=len, reverse=True)
            pattern = re.compile(rf"(?<!\w)(?:{'|'.join(map(re.escape, longest_first))})(?!\w)")
            for line in lines:
                line["text"] = pattern.sub("[employee]", line["text"])
        return lines
