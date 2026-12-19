"""
Fare calculation for the Beijing Subway.

Fare tiers (distances in meters), following the boundary examples of the PRD:

    [0, 6000]           -> 3 yuan   (6000 m is charged 3 yuan)
    (6000, 12000]       -> 4 yuan   (12000 m is charged 4 yuan)
    (12000, 22000)      -> 5 yuan
    [22000, 32000]      -> 6 yuan   (22000 m and 32000 m are charged 6 yuan)
    (32000, ...)        -> 7 yuan, +1 yuan for every further 20 km
                           (32001-51999 m: 7 yuan, 52000 m and above: 8 yuan, ...)

Fractional distances are rounded up (ceiling) to whole meters before the
tier lookup.
"""

from __future__ import annotations

import math

EXTENDED_TIER_START = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_FARE = 7


def _to_whole_meters(distance) -> int:
    """Validate a distance and round it up to whole meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return int(math.ceil(distance))


def Sum_money(distance) -> int:
    """Return the fare in yuan for a travelled distance in meters.

    Args:
        distance: Distance in meters (fractions are rounded up).

    Returns:
        The fare in yuan as an integer.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative, NaN, or infinite.
    """
    meters = _to_whole_meters(distance)
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= EXTENDED_TIER_START:
        return 6
    return EXTENDED_BASE_FARE + (meters - EXTENDED_TIER_START) // EXTENDED_STEP_METERS


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Uses approximately 1.5 minutes per kilometer plus approximately 5 minutes
    per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes, rounded to two decimals.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    minutes = (distance / 1000.0) * 1.5 + transfer_count * 5.0
    return round(minutes, 2)
