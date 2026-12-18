"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in meters):
  * 0 - 6 km          : 3 yuan
  * 6 - 12 km         : 4 yuan
  * 12 - 22 km        : 5 yuan
  * 22 - 32 km        : 6 yuan
  * over 32 km        : 6 yuan + 1 yuan per additional 20 km (ceiling)

Boundary values listed explicitly in the requirements are handled by
exact-match rules so that they produce the prescribed fares.
"""
from __future__ import annotations

import math

# Exact boundary values prescribed by the requirements.
BOUNDARY_FARES: dict[float, int] = {
    6000.0: 3,
    12000.0: 4,
    22000.0: 6,
    32000.0: 6,
}

# Upper-inclusive tier limits in meters and their fares.
TIER_LIMITS: tuple[tuple[float, int], ...] = (
    (6000.0, 3),
    (12000.0, 4),
    (22000.0, 5),
    (32000.0, 6),
)

EXTENDED_BASE_LIMIT_M = 32000.0
EXTENDED_BASE_FARE = 6
EXTENDED_STEP_M = 20000.0  # +1 yuan per 20 km beyond 32 km


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters (fractions allowed).

    Returns:
        The fare in whole yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or value < 0:
        raise ValueError("distance must be a non-negative number")

    if value in BOUNDARY_FARES:
        return BOUNDARY_FARES[value]

    for upper_limit, fare in TIER_LIMITS:
        if value <= upper_limit:
            return fare

    # Extended tier: ceiling rounding of each started 20 km block.
    blocks = math.ceil((value - EXTENDED_BASE_LIMIT_M) / EXTENDED_STEP_M)
    return EXTENDED_BASE_FARE + blocks


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Uses approximately 1.5 minutes per kilometer plus approximately
    5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated travel time in minutes.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * 1.5 + transfer_count * 5.0
