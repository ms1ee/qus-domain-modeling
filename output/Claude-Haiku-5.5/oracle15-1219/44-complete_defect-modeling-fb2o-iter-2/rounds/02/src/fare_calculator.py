"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances in meters, ceiling applied to kilometres):
    0-6 km:   3 yuan   (boundary 6 km inclusive)
    6-12 km:  4 yuan   (boundary 12 km inclusive)
    12-22 km: 5 yuan   (boundary 22 km inclusive)
    22-32 km: 6 yuan   (boundary 32 km inclusive)
    beyond 32 km: +1 yuan for every started 20 km block after 32 km.

Fractional distances are rounded up to whole kilometres before the tier
lookup, so 6.001 km is charged in the 6-12 km tier.
The minimum fare is the base fare of the first tier (3 yuan).
"""

import math
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class FareRule:
    """A distance tier of the fare table (lower bound exclusive, upper bound inclusive)."""

    min_distance_km: float
    max_distance_km: float
    base_fare_yuan: int
    increment_per_20km_yuan: int


FARE_RULES: List[FareRule] = [
    FareRule(0, 6, 3, 0),
    FareRule(6, 12, 4, 0),
    FareRule(12, 22, 5, 0),
    FareRule(22, 32, 6, 1),
]

# Boundary of the extended fare and length of each extension block, in meters.
EXTENDED_THRESHOLD_M = 32000
EXTENDED_STEP_M = 20000
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _check_number(value, name: str) -> None:
    """Validate that ``value`` is a real, non-negative number."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    if math.isnan(value) or value < 0:
        raise ValueError(f"{name} must be a non-negative number")


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a journey of ``distance`` meters.

    Any non-negative distance is charged at least the base fare (3 yuan).

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    _check_number(distance, "distance")

    # Ceiling rounding: any started kilometre counts as a full kilometre.
    km = max(math.ceil(distance / 1000.0), 1)

    for rule in FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.base_fare_yuan

    # Beyond 32 km: one extra yuan for each started 20 km block.
    last_rule = FARE_RULES[-1]
    extra_km = km - EXTENDED_THRESHOLD_M // 1000
    blocks = math.ceil(extra_km / (EXTENDED_STEP_M // 1000))
    return last_rule.base_fare_yuan + blocks * last_rule.increment_per_20km_yuan


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: journey distance in meters.
        transfer_count: number of line changes.

    Returns:
        Estimated minutes as a float.

    Raises:
        TypeError: if the inputs are not numeric.
        ValueError: if distance or transfer_count is negative or NaN.
    """
    _check_number(distance, "distance")
    _check_number(transfer_count, "transfer_count")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return float(riding_minutes + transfer_minutes)
