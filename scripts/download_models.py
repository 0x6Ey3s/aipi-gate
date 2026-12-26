#!/usr/bin/env python3
"""Download the AI models and verify each file with its SHA-256 fingerprint."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aipigate.vision.models import ALL_MODELS, ModelError, download  # noqa: E402


def main() -> int:
    for model in ALL_MODELS:
        try:
            print(f"{model.filename}: {'downloaded' if download(model) else 'already present'}")
        except (ModelError, OSError) as error:
            print(f"{model.filename}: FAILED ({error})")
            return 1
    print("All models are ready.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
