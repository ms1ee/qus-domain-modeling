"""Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0 to 6 km        : 3 yuan
    6 km to 12 km    : 4 yuan
    12 km to 22 km   : 5 yuan
    22 km to 32 km   : 6 yuan
    32 km and above  : 7 yuan, plus 1 yuan for every full 20 km beyond 32 km

Boundary values belong to the higher tier (6000 m -> 4 yuan, 12000 m -> 5 yuan,
22000 m -> 6 yuan, 32000 m -> 7 yuan).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        min_distance_meters: Inclusive lower bound in meters.
        max_distance_meters: Exclusive upper bound in meters.
        base_fare: Fare in yuan at the lower bound of the tier.
        increment_distance_meters: Distance per extra yuan. 0 means fixed fare.
    """

    min_distance_meters: float
    max_distance_meters: float
    base_fare: int
    increment_distance_meters: float = 0.0


FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(0.0, 6000.0, 3),
    FareTier(6000.0, 12000.0, 4),
    FareTier(12000.0, 22000.0, 5),
    FareTier(22000.0, 32000.0, 6),
    FareTier(32000.0, float("inf"), 7, 20000.0),
)

AVERAGE_SPEED_KMH: float = 35.0
TRANSFER_TIME_MINUTES: float = 5.0


def _to_number(value: object, name: str) -> float:
    """Convert a numeric-like value to float, rejecting non-numeric input."""
    if isinstance(value, bool):
        raise TypeError(f"{name} must be a number")
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise TypeError(f"{name} must be a number") from None


def Sum_money(distance: float) -> int:
    """Calculate the fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan as an integer.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    value = _to_number(distance, "distance")
    if math.isnan(value) or value < 0:
        raise ValueError("distance must be a non-negative number")
    if math.isinf(value):
        raise ValueError("distance must be finite")

    for tier in FARE_TIERS:
        if tier.min_distance_meters <= value < tier.max_distance_meters:
            if tier.increment_distance_meters <= 0:
                return tier.base_fare
            # Each full 20 km beyond the tier start adds 1 yuan; the increase
            # happens when a full block is completed (52 km, 72 km, ...).
            steps = math.floor(
                (value - tier.min_distance_meters) / tier.increment_distance_meters
            )
            return tier.base_fare + int(steps)
    raise ValueError("distance is outside the supported fare range")


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    The estimate is riding time at an average speed of 35 km/h plus a fixed
    time (5 minutes) for each transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.
    """
    value = _to_number(distance, "distance")
    transfers = _to_number(transfer_count, "transfer_count")
    if math.isnan(value) or value < 0:
        raise ValueError("distance must be a non-negative number")
    if transfers < 0:
        raise ValueError("transfer_count must be non-negative")

    ride_minutes = (value / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfers * TRANSFER_TIME_MINUTES
    return round(ride_minutes + transfer_minutes, 2)
