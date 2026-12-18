"""Fare calculation for the Beijing Subway.

Fare structure:
    0-6 km:    3 yuan
    6-12 km:   4 yuan
    12-22 km:  5 yuan
    22-32 km:  6 yuan
    > 32 km:   6 yuan + 1 yuan for every further 20 km (or part thereof)

Fractional kilometers are rounded up before applying the tier table.
"""

import math
from dataclasses import dataclass

BASE_EXTENSION_START_KM = 32
EXTENSION_KM_PER_YUAN = 20
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


class FareError(ValueError):
    """Raised when a fare or time estimate cannot be computed."""


@dataclass(frozen=True)
class FareTier:
    """One distance band of the fare table.

    Attributes:
        min_km: Lower bound (exclusive, except for the first tier) in km.
        max_km: Upper bound (inclusive) in km.
        fare_yuan: Fare charged for distances in this band.
        extension_km_per_yuan: Km per extra yuan beyond the last band (0 if unused).
    """

    min_km: float
    max_km: float
    fare_yuan: int
    extension_km_per_yuan: float = 0.0


FARE_TIERS = (
    FareTier(0, 6, 3),
    FareTier(6, 12, 4),
    FareTier(12, 22, 5),
    FareTier(22, 32, 6),
)


def _rounded_up_km(distance_m):
    """Convert meters to whole kilometers, rounding up any fraction."""
    if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)):
        raise FareError("distance must be a number of meters")
    if not math.isfinite(distance_m):
        raise FareError("distance must be finite")
    if distance_m < 0:
        raise FareError("distance must be non-negative")
    return math.ceil(distance_m / 1000.0)


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        FareError: If the distance is invalid.
    """
    km = _rounded_up_km(distance)
    for tier in FARE_TIERS:
        if km <= tier.max_km:
            return tier.fare_yuan
    extra_km = km - BASE_EXTENSION_START_KM
    return FARE_TIERS[-1].fare_yuan + math.ceil(extra_km / EXTENSION_KM_PER_YUAN)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated travel time in minutes (rounded to 2 decimals).

    Raises:
        FareError: If the inputs are invalid.
    """
    km = _rounded_up_km(distance) if False else None  # placeholder replaced below
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareError("distance must be a number of meters")
    if not math.isfinite(distance) or distance < 0:
        raise FareError("distance must be a finite non-negative number")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise FareError("transfer_count must be an integer")
    if transfer_count < 0:
        raise FareError("transfer_count must be non-negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
