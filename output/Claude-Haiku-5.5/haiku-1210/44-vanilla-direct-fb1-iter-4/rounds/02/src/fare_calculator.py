"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance intervals are left-closed, right-open):
    [0, 6 km)        -> 3 yuan
    [6 km, 12 km)    -> 4 yuan
    [12 km, 22 km)   -> 5 yuan
    [22 km, 32 km)   -> 6 yuan
    [32 km, ...)     -> 7 yuan, plus 1 yuan for every further 20 km
                        (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
Fractional distances are rounded up to the next whole meter before lookup.
"""

from __future__ import annotations

import math
from typing import Union

# (exclusive upper bound in meters, fare in yuan) for the base tiers.
BASE_FARE_BRACKETS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_BASE_FARE = 7

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance: Union[int, float]) -> None:
    """Raise an appropriate exception for invalid distance values."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance: Union[int, float]) -> int:
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters. Fractional values are rounded
            up (ceiling) to the next whole meter.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative, NaN or infinite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)

    for upper_bound, fare in BASE_FARE_BRACKETS:
        if meters < upper_bound:
            return fare

    extra_blocks = (meters - EXTENDED_START_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + extra_blocks


def calculate_estimated_time(distance: Union[int, float], transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Uses roughly 1.5 minutes per kilometer plus 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
