"""Beijing Subway fare calculation.

Fare structure (distance in meters):
    [0, 6000)              3 yuan   (basic tier)
    [6000, 12000)          4 yuan   (progressive tier)
    [12000, 22000)         5 yuan   (progressive tier)
    [22000, 32000)         6 yuan   (progressive tier)
    [32000, ...)           7 yuan, plus 1 yuan for every further 20 km
Fractional meters are rounded up before the lookup.
"""

from __future__ import annotations

import math
from typing import Tuple

# (lower bound in meters, fare in yuan), sorted by lower bound.
BASE_FARE_TABLE: Tuple[Tuple[int, int], ...] = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 1.0
TRANSFER_TIME_MIN = 5.0


def _normalize_distance(distance: object) -> int:
    """Validate a distance in meters and round fractional meters up.

    Raises:
        TypeError: If the distance is not a real number.
        ValueError: If the distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return math.ceil(distance)


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a distance in meters.

    Boundary values belong to the upper tier, e.g. 6000 m -> 4 yuan,
    12000 m -> 5 yuan, 22000 m -> 6 yuan and 32000 m -> 7 yuan.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan as an integer.

    Raises:
        TypeError: If the distance is not numeric.
        ValueError: If the distance is negative or not finite.
    """
    meters = _normalize_distance(distance)
    if meters >= EXTENDED_START_M:
        return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M
    fare = BASE_FARE_TABLE[0][1]
    for lower_bound, tier_fare in BASE_FARE_TABLE:
        if meters >= lower_bound:
            fare = tier_fare
    return fare


def describe_fare_tier(distance: float) -> str:
    """Return a human-readable name of the fare tier for a distance in meters."""
    meters = _normalize_distance(distance)
    if meters < 6000:
        return "basic tier (0-6 km)"
    if meters < 12000:
        return "progressive tier (6-12 km)"
    if meters < 22000:
        return "progressive tier (12-22 km)"
    if meters < 32000:
        return "progressive tier (22-32 km)"
    return "extended tier (over 32 km)"


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    The estimate combines the in-train time at an average speed, a fixed
    boarding overhead and a fixed penalty for every transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes along the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        ValueError: If the distance or transfer count is invalid.
    """
    meters = _normalize_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + travel_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
