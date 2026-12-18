"""Fare calculation for the Beijing Subway.

Fare structure (every band is half-open: lower bound inclusive, upper bound
exclusive, measured in kilometers):
    [0, 6) km:     3 yuan
    [6, 12) km:    4 yuan
    [12, 22) km:   5 yuan
    [22, 32) km:   6 yuan
    [32, 52) km:   7 yuan  (first 20 km step beyond 32 km)
    [52, 72) km:   8 yuan  (next 20 km step)
    ... and so on, +1 yuan per 20 km step beyond 32 km.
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
        min_km: Lower bound (inclusive) in km.
        max_km: Upper bound (exclusive) in km.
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


def _check_number(value, name):
    """Validate that value is a real number (not bool).

    Raises:
        TypeError: If value is not an int or float.
        ValueError: If value is not finite.
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


def _distance_km(distance_m):
    """Convert meters to fractional kilometers after validation.

    Raises:
        TypeError: If distance_m is not a number.
        ValueError: If distance_m is not finite or is negative.
    """
    _check_number(distance_m, "distance")
    if distance_m < 0:
        raise ValueError("distance must be non-negative")
    return distance_m / 1000.0


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    km = _distance_km(distance)
    for tier in FARE_TIERS:
        if tier.min_km <= km < tier.max_km:
            return tier.fare_yuan
    # At or beyond 32 km: 7 yuan for the first 20 km step, +1 yuan per further step.
    steps = math.floor((km - BASE_EXTENSION_START_KM) / EXTENSION_KM_PER_YUAN)
    return FARE_TIERS[-1].fare_yuan + 1 + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        TypeError: If an argument has the wrong type.
        ValueError: If an argument is out of range.
    """
    _check_number(distance, "distance")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return float(total)
