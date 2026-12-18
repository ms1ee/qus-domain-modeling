"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances in meters, tiers as half-open ranges):
    * [0, 6 km):      3 yuan
    * [6 km, 12 km):  4 yuan
    * [12 km, 22 km): 5 yuan
    * [22 km, 32 km): 6 yuan
    * 32 km and above: 6 yuan plus 1 yuan for every full 20 km beyond 32 km

Fractional distances are rounded up to the next whole meter before the tier
is selected, so any part of a meter counts toward the next tier.
"""

import math
from typing import Tuple

# (exclusive upper bound in meters, fare in yuan), applied in ascending order.
BASE_FARE_TIERS: Tuple[Tuple[int, int], ...] = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENSION_THRESHOLD_M = 32000
EXTENSION_STEP_M = 20000
METERS_PER_KM = 1000

AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 2.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance) -> None:
    """Raise TypeError or ValueError for invalid distance values."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError(f"Distance must be non-negative, got {distance}")


def distance_to_billing_km(distance) -> int:
    """Convert a distance in meters to the billable kilometers (rounded up).

    Args:
        distance: Distance in meters.

    Returns:
        Number of billable kilometers. Fractional kilometers are rounded up.
    """
    _validate_distance(distance)
    return math.ceil(distance / METERS_PER_KM)


def Sum_money(distance) -> int:
    """Calculate the subway fare in yuan for a trip of the given distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        The fare in whole yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative or not finite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    for upper_m, fare in BASE_FARE_TIERS:
        if meters < upper_m:
            return fare
    extra_steps = (meters - EXTENSION_THRESHOLD_M) // EXTENSION_STEP_M
    return BASE_FARE_TIERS[-1][1] + extra_steps


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    The estimate combines riding time at an average speed, a fixed boarding
    allowance, and a waiting allowance for each transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    riding_min = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + riding_min + transfer_count * TRANSFER_TIME_MIN
    return round(total, 2)
