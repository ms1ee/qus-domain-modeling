"""Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0-6 km: 3 yuan; 6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan;
    beyond 32 km: +1 yuan for every further 20 km (fractions round up).
Distances are rounded up to whole kilometres before the tier lookup.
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

EXTENDED_THRESHOLD_KM = 32
EXTENDED_STEP_KM = 20
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _rounded_up_km(distance_m: float) -> int:
    """Convert meters to whole kilometres, rounding fractions up."""
    return math.ceil(distance_m / 1000.0)


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a journey of ``distance`` meters.

    Any non-negative distance is charged at least the base fare (3 yuan).

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number")

    km = max(_rounded_up_km(distance), 1)
    for rule in FARE_RULES:
        if km <= rule.max_distance_km:
            return rule.base_fare_yuan

    last_rule = FARE_RULES[-1]
    extra_steps = math.ceil((km - EXTENDED_THRESHOLD_KM) / EXTENDED_STEP_KM)
    return last_rule.base_fare_yuan + extra_steps * last_rule.increment_per_20km_yuan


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
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, (int, float)):
        raise TypeError("transfer_count must be a number")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return float(riding_minutes + transfer_minutes)
