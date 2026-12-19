"""
Fare calculation following the Beijing Subway fare structure.

Fare tiers (distances in meters, left-closed / right-open intervals):
    [0, 6000)          3 yuan   basic tier
    [6000, 12000)      4 yuan   progressive tier
    [12000, 22000)     5 yuan   progressive tier
    [22000, 32000)     6 yuan   progressive tier
    exactly 32000      6 yuan   (boundary rule from the PRD)
    (32000, ...)       7 yuan, then +1 yuan for every further 20 km
                       (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Fractional distances are rounded up to the next whole meter before pricing.
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareTier:
    """One fare tier of the structure."""

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int
    extension_step_km: int = 0


FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
    # Extended tier: starts above 32 km, +1 yuan every 20 km.
    FareTier(32.0, math.inf, 7, extension_step_km=20),
)

EXTENDED_START_METERS = 32000
EXTENDED_BOUNDARY_FARE = 6          # fare for exactly 32 km
EXTENDED_BASE_FARE = 7              # fare just above 32 km
EXTENDED_STEP_METERS = 20000        # +1 yuan per 20 km


def Sum_money(distance) -> int:
    """
    Calculate the fare for a trip.

    Args:
        distance: Travelled distance in meters (int or float).

    Returns:
        Fare in yuan (integer).

    Raises:
        ValueError: If the distance is negative, NaN or infinite.
        TypeError: If the distance is not numeric.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must not be negative")

    # Ceiling rounding for fractional distances.
    meters = math.ceil(value)

    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < EXTENDED_START_METERS:
        return 6
    if meters == EXTENDED_START_METERS:
        return EXTENDED_BOUNDARY_FARE
    # Extended tier: 7 yuan above 32 km, +1 yuan per further 20 km.
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS


def calculate_estimated_time(distance, transfer_count) -> float:
    """
    Estimate the travel time in minutes.

    Uses about 1.5 minutes per kilometre plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes (float).
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return (float(distance) / 1000.0) * 1.5 + float(transfer_count) * 5.0
