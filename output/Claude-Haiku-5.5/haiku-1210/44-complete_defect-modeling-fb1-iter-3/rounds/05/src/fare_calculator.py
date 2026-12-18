"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (distance in kilometers, rounded up):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    beyond 32 km: 1 yuan more for every additional 20 km (or part thereof).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        name: Human-readable name of the band.
        min_distance_km: Lower bound of the band (exclusive, in kilometers).
        max_distance_km: Upper bound of the band (inclusive, in kilometers).
        fare_amount: Fare in yuan for the band.
    """

    name: str
    min_distance_km: float
    max_distance_km: float
    fare_amount: int


FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier("0-6 km", 0, 6, 3),
    FareTier("6-12 km", 6, 12, 4),
    FareTier("12-22 km", 12, 22, 5),
    FareTier("22-32 km", 22, 32, 6),
)

EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0


def fare_tiers() -> Tuple[FareTier, ...]:
    """Return the configured fare tiers."""
    return FARE_TIERS


def _validate_distance(distance: float) -> None:
    """Validate that a distance in meters is a finite non-negative number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def ceil_distance_km(distance: float) -> int:
    """Convert meters to kilometers, rounding fractional kilometers up.

    Args:
        distance: Distance in meters.

    Returns:
        The distance in whole kilometers, rounded up.
    """
    _validate_distance(distance)
    return math.ceil(round(distance, 6) / 1000)


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a trip.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    km = ceil_distance_km(distance)
    for tier in FARE_TIERS:
        if km <= tier.max_distance_km:
            return tier.fare_amount
    extra_km = km - EXTENSION_START_KM
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return FARE_TIERS[-1].fare_amount + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance: float, transfer_count: float) -> float:
    """Estimate the travel time of a trip in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the trip (integer-valued).

    Returns:
        Estimated travel time in minutes.

    Raises:
        TypeError: If the distance or transfer count is not a number.
        ValueError: If the distance or transfer count is invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, (int, float)):
        raise TypeError("transfer_count must be a number")
    if math.isnan(transfer_count) or math.isinf(transfer_count):
        raise ValueError("transfer_count must be finite")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    ride_minutes = distance / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    return float(ride_minutes + transfer_count * TRANSFER_TIME_MIN)
