import io
import os
import time

import numpy as np

from aipigate.journal import Journal
from aipigate.report import build_report, confidence_interval


def test_journal_export_and_purge(tmp_path):
    journal = Journal(tmp_path, keep_days=7)
    photo = journal.save_photo(np.zeros((20, 20, 3), np.uint8), "unknown")
    journal.add("unknown", detail="x", photo=photo, expected="unknown")
    journal.add("granted", "Ali", 0.8, 0.9, 5.0)
    assert [row[2] for row in journal.last()] == ["granted", "unknown"]
    output = io.StringIO()
    assert journal.export(output) == 2 and "Ali" in output.getvalue()
    assert journal.purge() == 0
    old = time.time() - 8 * 86400
    os.utime(photo, (old, old))
    assert journal.purge() == 1 and not photo.exists()
    assert journal.trial_counts() == [("unknown", "unknown", 1)]


def test_confidence_interval():
    low, high = confidence_interval(30, 30)
    assert round(low, 2) == 0.89 and high == 1.0
    low, high = confidence_interval(9, 10)
    assert round(low, 2) == 0.60 and round(high, 2) == 0.98


def test_report_shows_dangerous_errors():
    text = build_report([("photo", "photo", 28), ("photo", "granted", 2), ("employee", "granted", 27)])
    line = next(line for line in text.splitlines() if line.startswith("photo"))
    assert line.split()[1:4] == ["30", "28", "2"]
