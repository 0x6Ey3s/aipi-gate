"""Test results table, from visits recorded with `run --expect`."""

from __future__ import annotations

from math import sqrt

CORRECT = {"employee": "granted", "unknown": "unknown", "hidden": "hidden", "photo": "photo"}


def confidence_interval(successes: int, trials: int) -> tuple[float, float]:
    """95% Wilson interval: where the true success rate probably is."""
    if trials == 0:
        return 0.0, 1.0
    z = 1.96
    rate = successes / trials
    divisor = 1 + z * z / trials
    centre = (rate + z * z / (2 * trials)) / divisor
    margin = z * sqrt(rate * (1 - rate) / trials + z * z / (4 * trials * trials)) / divisor
    return max(0.0, centre - margin), min(1.0, centre + margin)


def build_report(counts: list[tuple[str, str, int]]) -> str:
    if not counts:
        return "No test recorded yet. Example: python -m aipigate run --expect employee"
    lines = ["Expected   Trials  Correct  Let in  True rate (95%)  Other decisions"]
    for expected in CORRECT:
        results = {decision: count for name, decision, count in counts if name == expected}
        trials = sum(results.values())
        if not trials:
            continue
        right = results.pop(CORRECT[expected], 0)
        let_in = right if expected == "employee" else results.get("granted", 0)
        low, high = confidence_interval(right, trials)
        others = ", ".join(f"{name} {count}" for name, count in sorted(results.items())) or "-"
        lines.append(f"{expected:<10} {trials:>6}  {right:>7}  {let_in:>6}  {low:>6.0%} to {high:<6.0%} {others}")
    return "\n".join(lines)
