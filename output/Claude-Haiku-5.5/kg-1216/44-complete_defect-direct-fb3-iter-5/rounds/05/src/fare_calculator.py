"""Fare and travel time calculation for the Beijing Subway.

Fare structure:
    0-6 km      3 yuan   (6 km inclusive)
    6-12 km     4 yuan
    12-22 km    5 yuan
    22-32 km    6 yuan
    >32 km      6 yuan + 1 yuan for every 20 km (or part thereof) beyond 32 km

Distances are rounded up to whole kilometers before the fare tier is chosen,
so any fractional kilometer counts as a full kilometer.

Error handling:
    * TypeError is raised when the distance is not a real number (or is a bool).
    * ValueError is raised when the distance is NaN, infinite, or negative.
"""

from __future__ import annotations

import math
from decimal import Decimal
from fractions import Fraction
from numbers import Real

METERS_PER_KM = 1000
# (upper bound in km inclusive, fare in yuan) for the basic tiers.
FARE_TIERS: list[tuple[int, int]] = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_BASE_KM = 32
EXTENSION_STEP_KM = 20
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _to_meters(distance: float) -> float:
    """Validate a distance in meters and return it as a float.

    Accepts int, float, Fraction and Decimal values (bools are rejected).

    Raises:
        TypeError: If the distance is not a supported numeric type.
        ValueError: If the distance is not finite or is negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (Real, Decimal, Fraction)):
        raise TypeError(f"Distance must be a numeric value in meters, got {type(distance).__name__}")
    try:
        value = float(distance)
    except (OverflowError, ValueError, TypeError) as exc:
        raise ValueError("Distance must be a finite number") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be finite")
    if value < 0:
        raise ValueError("Distance must be non-negative")
    return value


def ceil_kilometers(distance: float) -> int:
    """Convert meters to whole kilometers, rounding fractional distances up.

    Raises:
        TypeError: If the distance is not a supported numeric type.
        ValueError: If the distance is negative or not a finite number.
    """
    value = _to_meters(distance)
    return math.ceil(value / METERS_PER_KM)


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Raises:
        TypeError: If the distance is not a supported numeric type.
        ValueError: If the distance is negative or not finite.
    """
    km = ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    # Beyond 32 km: +1 yuan for every 20 km (or part thereof) beyond 32 km.
    return FARE_TIERS[-1][1] + math.ceil((km - EXTENSION_BASE_KM) / EXTENSION_STEP_KM)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (riding time plus transfer time).

    Raises:
        TypeError: If the distance is not a supported numeric type.
        ValueError: If the distance or transfer count is invalid.
    """
    value = _to_meters(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    ride_minutes = (value / METERS_PER_KM / AVERAGE_SPEED_KMH) * 60.0
    return round(ride_minutes + transfer_count * TRANSFER_TIME_MIN, 2)
