"""
Fare calculation following the Beijing Subway fare structure.

Tiers use right-closed intervals (lower, upper], which is the only convention
consistent with the PRD boundary examples (6000 m -> 3 yuan, 12000 m -> 4 yuan,
32000 m -> 6 yuan) and with the extended-tier examples (32-52 km -> 7 yuan,
52-72 km -> 8 yuan):

    0 <= d <= 6000          3 yuan   basic tier
    6000 < d <= 12000       4 yuan   progressive tier
    12000 < d <= 22000      5 yuan   progressive tier
    22000 < d <= 32000      6 yuan   progressive tier
    d > 32000               6 yuan + 1 yuan for every started 20 km above 32 km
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
    # Extended tier: above 32 km, +1 yuan every 20 km.
    FareTier(32.0, math.inf, 7, extension_step_km=20),
)

BASIC_LIMIT_METERS = 6000
PROGRESSIVE_SECOND_LIMIT_METERS = 12000
PROGRESSIVE_THIRD_LIMIT_METERS = 22000
EXTENDED_START_METERS = 32000
EXTENDED_BASE_FARE = 6              # fare for distances up to 32 km
EXTENDED_STEP_METERS = 20000        # +1 yuan per started 20 km above 32 km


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

    if meters <= BASIC_LIMIT_METERS:
        return 3
    if meters <= PROGRESSIVE_SECOND_LIMIT_METERS:
        return 4
    if meters <= PROGRESSIVE_THIRD_LIMIT_METERS:
        return 5
    if meters <= EXTENDED_START_METERS:
        return 6
    # Extended tier: each started 20 km above 32 km adds 1 yuan.
    started_steps = (meters - EXTENDED_START_METERS + EXTENDED_STEP_METERS - 1) // EXTENDED_STEP_METERS
    return EXTENDED_BASE_FARE + started_steps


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
