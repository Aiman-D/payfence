"""The few statistics the results page needs, in plain Python."""
from __future__ import annotations

import random
from collections import Counter
from math import sqrt


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% range for a share. Behaves sensibly for small samples and for 0% or 100%."""
    if total == 0:
        return None
    p = hits / total
    centre = p + z * z / (2 * total)
    spread = z * sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    scale = 1 + z * z / total
    return max(0.0, (centre - spread) / scale), min(1.0, (centre + spread) / scale)


def sign_flip_p(differences: list[int]) -> float | None:
    """Two-sided exact test on each person's difference between two screens.

    If the screens were equally good, each person's difference could just as well have gone the other way.
    This is the share of all such flips that give a total at least as large as the one seen.
    """
    if not differences:
        return None
    totals = Counter({0: 1})
    for d in differences:
        following: Counter = Counter()
        for total, ways in totals.items():
            following[total + d] += ways
            following[total - d] += ways
        totals = following
    seen = abs(sum(differences))
    return sum(ways for total, ways in totals.items() if abs(total) >= seen) / 2 ** len(differences)


def bootstrap_range(pairs: list[tuple[int, int]], per_person: int, rounds: int = 4000) -> tuple[float, float] | None:
    """95% range for the difference in share caught, resampling whole people."""
    if len(pairs) < 2:
        return None
    rng = random.Random(20261222)
    size = len(pairs)
    results = sorted(
        sum(b - a for a, b in rng.choices(pairs, k=size)) / (size * per_person) for _ in range(rounds)
    )
    return results[int(0.025 * rounds)], results[int(0.975 * rounds) - 1]


def median(values: list[int]) -> float | None:
    if not values:
        return None
    ordered, middle = sorted(values), len(values) // 2
    return float(ordered[middle]) if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
