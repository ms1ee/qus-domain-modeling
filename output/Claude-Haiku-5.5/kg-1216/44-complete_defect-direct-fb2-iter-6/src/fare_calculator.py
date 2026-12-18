"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in meters, rounded up to whole kilometers):
    * 0-6 km:     3 yuan (includes zero distance)
    * 6-12 km:    4 yuan
    * 12-22 km:   5 yuan
    * 22-32 km:   6 yuan
    * over 32 km: 6 yuan plus 1 yuan for every started 20 km beyond 32 km
"""

import math
from typing import Tuple

# (inclusive upper bound in km, fare in yuan), applied in ascending order.
BASE_FARE_TIERS: Tuple[Tuple[int, int], ...] = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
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
    """Convert a distance in meters to billable kilometers (rounded up).

    Args:
        distance: Distance in meters.

    Returns:
        Number of billable kilometers. Any fraction of a kilometer rounds up.
    """
    _validate_distance(distance)
    return math.ceil(distance / METERS_PER_KM)


def Sum_money(distance) -> int:
    """Calculate the subway fare in yuan for a trip of the given distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        The fare in whole yuan. Zero distance and distances up to 6 km
        cost the base fare of 3 yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative or not finite.
    """
    km = distance_to_billing_km(distance)
    for upper_km, fare in BASE_FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_steps = math.ceil((km - EXTENSION_THRESHOLD_KM) / EXTENSION_STEP_KM)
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
