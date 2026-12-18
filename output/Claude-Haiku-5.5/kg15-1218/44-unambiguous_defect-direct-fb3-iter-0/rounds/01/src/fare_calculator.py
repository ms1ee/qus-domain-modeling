"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances in meters):
    0 - 6 km       : 3 yuan
    6 - 12 km      : 4 yuan   (6000 m exactly enters this tier)
    12 - 22 km     : 5 yuan   (12000 m exactly enters this tier)
    22 - 32 km     : 6 yuan   (22000 m exactly enters this tier)
    from 32 km     : 7 yuan at 32000 m, +1 yuan for every further full
                     20 km block beyond 32 km (tiers start at 32000, 52000,
                     72000, ...)
"""

from __future__ import annotations

import math

# (lower bound in meters inclusive, fare in yuan), sorted ascending.
BASIC_FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
EXTENDED_THRESHOLD_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

# Travel time model constants.
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 2.0
TRANSFER_MINUTES = 5.0


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters. Fractional meters are rounded
            to the nearest whole meter (half up).

    Returns:
        The fare in yuan (integer).

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")

    meters = math.floor(distance + 0.5)

    if meters >= EXTENDED_THRESHOLD_M:
        extra_blocks = (meters - EXTENDED_THRESHOLD_M) // EXTENDED_STEP_M
        return EXTENDED_BASE_FARE + extra_blocks

    fare = BASIC_FARE_TIERS[0][1]
    for lower_bound, tier_fare in BASIC_FARE_TIERS:
        if meters >= lower_bound:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    The estimate combines riding time at an average operating speed, a fixed
    boarding allowance and a penalty for each transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    speed_m_per_min = AVERAGE_SPEED_KMH * 1000.0 / 60.0
    riding = distance / speed_m_per_min
    total = BOARDING_MINUTES + riding + transfer_count * TRANSFER_MINUTES
    return round(total, 1)
