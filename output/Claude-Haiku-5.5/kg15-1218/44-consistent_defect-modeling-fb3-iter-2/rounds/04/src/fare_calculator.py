"""Fare calculation based on the Beijing Subway fare structure.

Distances are in meters. Fractional distances are rounded up to whole
kilometers, and every tier is left-closed (a boundary value enters the next,
higher tier, as stated in the requirements):

  * 0 - 6 km (exclusive of 6)    : 3 yuan
  * 6 - 12 km (6 enters here)    : 4 yuan
  * 12 - 22 km (12 enters here)  : 5 yuan
  * 22 - 32 km (22 enters here)  : 6 yuan
  * 32 km and over               : 7 yuan, +1 yuan for every further 20 km
                                   (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
"""
from __future__ import annotations

import math

# Tier lower bounds in whole kilometers (left-closed) and their fares.
KM_TIER_LOWER_BOUNDS: tuple[tuple[int, int], ...] = (
    (6, 4),
    (12, 5),
    (22, 6),
)
BASIC_FARE = 3

EXTENDED_BASE_LIMIT_KM = 32
EXTENDED_FIRST_FARE = 7
EXTENDED_STEP_KM = 20  # +1 yuan per 20 km beyond 32 km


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

    # Ceiling rounding of fractional distances to whole kilometers.
    kilometers = math.ceil(value / 1000.0)

    if kilometers >= EXTENDED_BASE_LIMIT_KM:
        return EXTENDED_FIRST_FARE + (kilometers - EXTENDED_BASE_LIMIT_KM) // EXTENDED_STEP_KM

    fare = BASIC_FARE
    for lower_km, tier_fare in KM_TIER_LOWER_BOUNDS:
        if kilometers >= lower_km:
            fare = tier_fare
    return fare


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
