"""Fare calculation for the Beijing Subway.

Fare structure:
    * 0-6 km:    3 yuan
    * 6-12 km:   4 yuan
    * 12-22 km:  5 yuan
    * 22-32 km:  6 yuan
    * > 32 km:   +1 yuan for every additional 20 km (or part thereof)

Distances are rounded up to whole kilometers before tier lookup (ceiling
rounding of fractional distances).

Travel time estimation is also provided here since it shares the same
distance input.
"""

import math
from typing import Tuple

# (min_km, max_km inclusive, fare_yuan)
FARE_TIERS: Tuple[Tuple[float, float, int], ...] = (
    (0.0, 6.0, 3),
    (6.0, 12.0, 4),
    (12.0, 22.0, 5),
    (22.0, 32.0, 6),
)
EXTENSION_START_KM = 32
EXTENSION_INTERVAL_KM = 20
EXTENSION_INCREMENT_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance: float) -> None:
    """Validate a distance value in meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan (integer).

    Raises:
        TypeError: If ``distance`` is not numeric.
        ValueError: If ``distance`` is negative, NaN or infinite.
    """
    _validate_distance(distance)
    # Ceiling rounding of fractional kilometers.
    km = math.ceil(distance / 1000.0)

    for _, max_km, fare in FARE_TIERS:
        if km <= max_km:
            return fare

    base_fare = FARE_TIERS[-1][2]
    extra_km = km - EXTENSION_START_KM
    steps = (extra_km + EXTENSION_INTERVAL_KM - 1) // EXTENSION_INTERVAL_KM
    return base_fare + steps * EXTENSION_INCREMENT_YUAN


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        Estimated total travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(total, 2)
