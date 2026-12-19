"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances in meters, tiers are half-open [lower, upper)):
    0-6 km:   3 yuan
    6-12 km:  4 yuan
    12-22 km: 5 yuan
    22-32 km: 6 yuan
    32 km and beyond: 7 yuan, plus 1 yuan for every further full 20 km block.

Distances are compared exactly in meters, so an exact boundary (e.g. 6000 m)
starts the next tier. The minimum fare is 3 yuan, including a zero distance.
"""

import math
from dataclasses import dataclass
from typing import List


@dataclass(frozen=True)
class FareRule:
    """A distance tier of the fare table: lower bound inclusive, upper bound exclusive."""

    min_distance_m: float
    max_distance_m: float
    base_fare_yuan: int
    increment_per_20km_yuan: int


FARE_RULES: List[FareRule] = [
    FareRule(0, 6000, 3, 0),
    FareRule(6000, 12000, 4, 0),
    FareRule(12000, 22000, 5, 0),
    FareRule(22000, 32000, 6, 0),
]

EXTENDED_THRESHOLD_M = 32000
EXTENDED_BASE_FARE_YUAN = 7
EXTENDED_STEP_M = 20000
EXTENDED_INCREMENT_YUAN = 1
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

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    _check_number(distance, "distance")

    for rule in FARE_RULES:
        if rule.min_distance_m <= distance < rule.max_distance_m:
            return rule.base_fare_yuan

    # Beyond 32 km: 7 yuan, plus one yuan for each full 20 km after 32 km.
    extra_blocks = int((distance - EXTENDED_THRESHOLD_M) // EXTENDED_STEP_M)
    return EXTENDED_BASE_FARE_YUAN + extra_blocks * EXTENDED_INCREMENT_YUAN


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
