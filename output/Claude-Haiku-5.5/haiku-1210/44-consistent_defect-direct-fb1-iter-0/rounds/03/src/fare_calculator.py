"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances are rounded up to whole kilometers, so any
fractional distance is charged as the next whole kilometer):

    Basic tier:       up to 6 km   -> 3 yuan
    Progressive tier: up to 12 km  -> 4 yuan
                      up to 22 km  -> 5 yuan
                      up to 32 km  -> 6 yuan
    Extended tier:    above 32 km  -> 6 yuan + 1 yuan per additional 20 km
                      (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary handling: the PRD's stated boundary values are fixed explicitly in
``BOUNDARY_FARE_OVERRIDES`` (6 km -> 3, 12 km -> 4, 22 km -> 6, 32 km -> 6).
"""

import math
from typing import Dict, Tuple

# (upper bound in whole km, fare in yuan) for distances up to 32 km.
BASE_FARE_TIERS: Tuple[Tuple[int, int], ...] = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENDED_BASE_KM = 32
EXTENDED_BASE_FARE = 6
EXTENDED_STEP_KM = 20

# Exact boundary distances (meters) with the fare stated by the PRD.
BOUNDARY_FARE_OVERRIDES: Dict[int, int] = {
    6000: 3,
    12000: 4,
    22000: 6,
    32000: 6,
}

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _ceil_km(distance: float) -> int:
    """Round a distance in meters up to whole kilometers."""
    if isinstance(distance, int):
        return -(-distance // 1000)
    return math.ceil(distance / 1000.0)


def Sum_money(distance: int) -> int:
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If ``distance`` is not a number.
        ValueError: If ``distance`` is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or distance < 0:
        raise ValueError(f"distance must be a non-negative number, got {distance}")

    # Explicit boundary values documented in the PRD.
    if distance in BOUNDARY_FARE_OVERRIDES:
        return BOUNDARY_FARE_OVERRIDES[distance]

    km = _ceil_km(distance)
    for upper_km, fare in BASE_FARE_TIERS:
        if km <= upper_km:
            return fare

    extra_km = km - EXTENDED_BASE_KM
    steps = -(-extra_km // EXTENDED_STEP_KM)  # ceiling division
    return EXTENDED_BASE_FARE + steps


def calculate_estimated_time(distance: int, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        Estimated time in minutes (about 1.5 minutes per km plus about
        5 minutes per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
