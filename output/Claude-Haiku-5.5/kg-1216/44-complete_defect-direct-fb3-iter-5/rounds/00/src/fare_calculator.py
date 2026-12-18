"""Fare and travel time calculation for the Beijing Subway.

Fare structure:
    0-6 km      3 yuan
    6-12 km     4 yuan
    12-22 km    5 yuan
    22-32 km    6 yuan
    >32 km      6 yuan + 1 yuan for every further (or partial) 20 km

Distances are rounded up to whole kilometers before the tier is selected.
"""

from __future__ import annotations

import math

METERS_PER_KM = 1000
# (upper bound in km inclusive, fare in yuan) for the basic tiers.
FARE_TIERS: list[tuple[int, int]] = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def ceil_kilometers(distance: float) -> int:
    """Convert meters to kilometers, rounding fractional distances up.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be finite")
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    return math.ceil(distance / METERS_PER_KM)


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a trip of ``distance`` meters."""
    km = ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    return FARE_TIERS[-1][1] + math.ceil((km - EXTENSION_BASE_KM) / EXTENSION_STEP_KM)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (riding time plus transfer time).
    """
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    ride_minutes = (ceil_distance_km(distance) / AVERAGE_SPEED_KMH) * 60.0
    return round(ride_minutes + transfer_count * TRANSFER_TIME_MIN, 2)


def ceil_distance_km(distance: float) -> float:
    """Return the exact distance in kilometers (no rounding), validated."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    return distance / METERS_PER_KM
