"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in kilometres, rounded up):
    0-6 km   : 3 yuan
    6-12 km  : 4 yuan
    12-22 km : 5 yuan
    22-32 km : 6 yuan
    > 32 km  : 6 yuan + 1 yuan for every further (or partial) 20 km
"""

from __future__ import annotations

import math

__all__ = ["FARE_TABLE", "Sum_money", "calculate_estimated_time"]

# (upper bound in km inclusive, fare in yuan)
FARE_TABLE = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 3.0
TRANSFER_MINUTES = 5.0


def distance_to_km_ceil(distance_m: float) -> int:
    """Convert meters to whole kilometres, rounding fractional kilometres up."""
    if distance_m < 0:
        raise ValueError(f"distance must be non-negative, got {distance_m}")
    return math.ceil(distance_m / 1000)


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a trip of ``distance`` meters.

    A zero distance yields 0 yuan; any positive distance is charged by the
    tier of its ceiling-rounded kilometre count.

    Raises:
        ValueError: If the distance is negative.
    """
    km = distance_to_km_ceil(distance)
    if km == 0:
        return 0
    for upper_km, fare in FARE_TABLE:
        if km <= upper_km:
            return fare
    extra_steps = math.ceil((km - EXTENSION_BASE_KM) / EXTENSION_STEP_KM)
    return FARE_TABLE[-1][1] + extra_steps * EXTENSION_STEP_YUAN


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Uses an average operating speed, a fixed boarding allowance, and a fixed
    penalty per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated time in minutes, rounded to one decimal place.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(BOARDING_MINUTES + travel + transfer_count * TRANSFER_MINUTES, 1)
