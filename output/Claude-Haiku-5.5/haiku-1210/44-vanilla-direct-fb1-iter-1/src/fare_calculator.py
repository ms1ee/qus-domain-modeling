"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance intervals are left-closed, right-open):

* 0 - 6 km    : 3 yuan
* 6 - 12 km   : 4 yuan
* 12 - 22 km  : 5 yuan
* 22 - 32 km  : 6 yuan
* >= 32 km    : 7 yuan, plus 1 yuan for every additional 20 km
                (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Fractional distances are rounded up to the next whole meter before the tier
is looked up.
"""

from __future__ import annotations

import math
from typing import Tuple, Union

Number = Union[int, float]

# (exclusive upper bound in meters, fare in yuan) for the basic/progressive tiers.
FARE_TIERS: Tuple[Tuple[int, int], ...] = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_TIER_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance: Number) -> None:
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError(f"Distance must be non-negative, got {distance}")


def Sum_money(distance: Number) -> int:
    """Return the subway fare (in yuan) for a travel distance in meters.

    Boundary values belong to the next higher tier, e.g. 6000 m costs 4 yuan
    and 32000 m costs 7 yuan. Fractional distances are rounded up.

    Args:
        distance: Travel distance in meters.

    Returns:
        Fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative, NaN or infinite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)

    for upper_bound, fare in FARE_TIERS:
        if meters < upper_bound:
            return fare

    # Extended tier: 1 yuan for every further 20 km beyond 32 km.
    extra_steps = (meters - EXTENDED_TIER_START_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance: Number, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    The estimate is about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
