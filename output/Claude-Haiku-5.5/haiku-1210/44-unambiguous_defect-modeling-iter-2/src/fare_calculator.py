"""Fare and travel time calculation based on the Beijing Subway fare structure.

Fare tiers (distances in meters):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km (rounded up)
Boundary values belong to the higher tier (e.g. exactly 6000 m costs 4 yuan).
"""

import math
from dataclasses import dataclass
from typing import Optional, Tuple


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        min_distance_m: Inclusive lower bound in meters.
        max_distance_m: Exclusive upper bound in meters, or None for open-ended tiers.
        base_fare: Fare in yuan at the lower bound of the tier.
        increment_per_20km: Extra yuan added for every started 20 km beyond the tier start.
    """

    min_distance_m: float
    max_distance_m: Optional[float]
    base_fare: int
    increment_per_20km: int


FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(0.0, 6000.0, 3, 0),
    FareTier(6000.0, 12000.0, 4, 0),
    FareTier(12000.0, 22000.0, 5, 0),
    FareTier(22000.0, 32000.0, 6, 0),
    FareTier(32000.0, None, 7, 1),
)

EXTENDED_BLOCK_M = 20000.0
AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 3.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance) -> float:
    """Convert a distance to float and ensure it is finite and non-negative."""
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid distance value: {distance!r}") from exc
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"distance must be a finite non-negative number, got {distance!r}")
    return value


def Sum_money(distance) -> int:
    """Calculate the subway fare in yuan for a travelled distance.

    Args:
        distance: Distance in meters (fractional values are accepted and rounded up
            where the extended tier is concerned).

    Returns:
        The fare in yuan as an integer.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    meters = _validate_distance(distance)
    for tier in FARE_TIERS:
        if tier.max_distance_m is not None and meters < tier.max_distance_m:
            return tier.base_fare

    extended = FARE_TIERS[-1]
    extra = meters - extended.min_distance_m
    blocks = max(0, math.ceil(extra / EXTENDED_BLOCK_M) - 1)
    return extended.base_fare + blocks * extended.increment_per_20km


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated time in minutes, rounded to one decimal place.
    """
    meters = _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_min = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + travel_min + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
