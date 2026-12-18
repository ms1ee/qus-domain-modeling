"""Beijing Subway fare calculation and trip time estimation.

Fare structure (distance in meters, left-closed / right-open intervals):

* [0, 6000)            -> 3 yuan
* [6000, 12000)        -> 4 yuan
* [12000, 22000)       -> 5 yuan
* [22000, 32000)       -> 6 yuan
* [32000, ...)         -> 7 yuan, +1 yuan per additional 20 km
                          (e.g. [32000, 52000) -> 7, [52000, 72000) -> 8)

Fractional distances are rounded up to the next whole meter before the
tier lookup.
"""

from __future__ import annotations

import math
from typing import List, Tuple

# (upper bound exclusive in meters, fare in yuan) for the fixed tiers.
FIXED_FARE_TIERS: List[Tuple[int, int]] = [
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
]
EXTENDED_START_M: int = 32000
EXTENDED_BASE_FARE: int = 7
EXTENDED_STEP_M: int = 20000

MINUTES_PER_KM: float = 1.5
MINUTES_PER_TRANSFER: float = 5.0


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a travel distance in meters.

    Args:
        distance: Travel distance in meters (fractions are rounded up).

    Returns:
        The fare in yuan.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    if distance is None or not math.isfinite(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(distance)
    for upper, fare in FIXED_FARE_TIERS:
        if meters < upper:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes (about 1.5 min/km plus 5 min per transfer),
        rounded to two decimals to remove floating-point noise.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    minutes = (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
    return round(float(minutes), 2)
