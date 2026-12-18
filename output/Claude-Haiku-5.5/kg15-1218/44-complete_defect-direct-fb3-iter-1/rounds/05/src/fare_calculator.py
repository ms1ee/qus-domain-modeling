"""Fare and travel time calculation based on the Beijing Subway fare structure.

Fare structure (distance rounded up to whole kilometers):
    0 m         : 0 yuan (no travel, no fare)
    0 - 6 km    : 3 yuan
    6 - 12 km   : 4 yuan
    12 - 22 km  : 5 yuan
    22 - 32 km  : 6 yuan
    over 32 km  : 6 yuan + 1 yuan for every full 20 km beyond 32 km
"""

import math
from typing import List, Tuple

# (upper bound in km inclusive, fare in yuan), applied in ascending order.
FARE_TIERS: List[Tuple[int, int]] = [(6, 3), (12, 4), (22, 5), (32, 6)]
EXTENSION_START_KM = 32
EXTENSION_BASE_FARE = 6
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Parameters for the travel time estimate.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_MINUTES = 5.0


class DistanceError(TypeError, ValueError):
    """Raised for invalid distance input.

    Inherits from both TypeError (wrong type) and ValueError (bad value),
    so callers may catch either.
    """


def _ceil_km(distance: float) -> int:
    """Convert meters to whole kilometers, rounding any fraction up."""
    if isinstance(distance, int):
        return -((-distance) // 1000)
    return math.ceil(distance / 1000.0)


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters.

    Returns:
        The fare in yuan (integer). A zero-distance trip costs nothing.

    Raises:
        DistanceError: If distance is not a real number, is NaN, or is negative.
            DistanceError is both a TypeError and a ValueError.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise DistanceError("distance must be a number of meters")
    if isinstance(distance, float) and math.isnan(distance):
        raise DistanceError("distance must not be NaN")
    if distance < 0:
        raise DistanceError("distance must be a non-negative number")
    if distance == 0:
        return 0

    # Ceiling rounding of fractional kilometers: any part of a km counts as a full km.
    km = _ceil_km(distance)

    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    # Over 32 km: +1 yuan for every full 20 km beyond 32 km.
    extra_km = km - EXTENSION_START_KM
    steps = extra_km // EXTENSION_STEP_KM
    return EXTENSION_BASE_FARE + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    The estimate is the in-vehicle travel time at the average operating speed
    plus a fixed penalty for each transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes (float).

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return travel + transfer_count * TRANSFER_MINUTES
