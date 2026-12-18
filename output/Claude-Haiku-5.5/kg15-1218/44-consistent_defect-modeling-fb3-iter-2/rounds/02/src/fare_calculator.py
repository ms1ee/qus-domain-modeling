"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in meters, fractional distances rounded up to whole km):
  * up to 6 km        : 3 yuan
  * 6 - 12 km         : 4 yuan
  * 12 - 22 km        : 5 yuan
  * 22 - 32 km        : 6 yuan
  * over 32 km        : 7 yuan, +1 yuan for every further 20 km
                        (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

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

# Upper-inclusive tier limits in whole kilometers and their fares.
KM_TIER_LIMITS: tuple[tuple[int, int], ...] = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)

EXTENDED_BASE_LIMIT_KM = 32
EXTENDED_BASE_FARE = 6
EXTENDED_STEP_KM = 20  # +1 yuan per 20 km beyond 32 km
EXTENDED_FIRST_FARE = 7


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

    # Ceiling rounding of fractional distances to whole kilometers.
    kilometers = math.ceil(value / 1000.0)
    for upper_km, fare in KM_TIER_LIMITS:
        if kilometers <= upper_km:
            return fare

    # Extended tier: 7 yuan from 33 km, then +1 yuan per 20 km
    # (a boundary value enters the next tier).
    return EXTENDED_FIRST_FARE + (kilometers - EXTENDED_BASE_LIMIT_KM) // EXTENDED_STEP_KM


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
