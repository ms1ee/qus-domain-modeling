"""
Fare calculation for the Beijing Subway.

Fare structure (distances in meters):

    Basic tier        0 - 6 km      : 3 yuan
    Progressive tier  6 - 12 km     : 4 yuan
                      12 - 22 km    : 5 yuan
                      22 - 32 km    : 6 yuan
    Extended tier     over 32 km    : 6 yuan + 1 yuan per additional 20 km

Boundary handling follows the examples given in the PRD:
    6000 m  -> 3 yuan
    12000 m -> 4 yuan
    22000 m -> 6 yuan
    32000 m -> 6 yuan
Fractional distances are rounded up (ceiling) before the lookup.
"""

import math
from dataclasses import dataclass
from typing import Optional

CURRENCY = "CNY"

# Walking/riding time model used for the estimated travel time.
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareTier:
    """Documentation/configuration record describing one fare tier."""
    min_distance_meters: int
    max_distance_meters: Optional[int]
    fare_yuan: int
    extension_interval_meters: int = 0


FARE_TIERS = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
    FareTier(32000, None, 6, 20000),
)


@dataclass(frozen=True)
class Fare:
    """A computed fare."""
    amount_yuan: int
    currency: str = CURRENCY


def _to_meters(distance):
    """
    Validate a distance value and round it up to whole meters.

    Raises:
        ValueError: If the distance is not a finite, non-negative number.
    """
    if isinstance(distance, bool):
        raise ValueError("distance must be a number, not a boolean")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"distance must be a number: {distance!r}") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError(f"distance must be finite: {distance!r}")
    if value < 0:
        raise ValueError(f"distance must not be negative: {distance!r}")
    return math.ceil(value)


def Sum_money(distance):
    """
    Calculate the subway fare for a distance.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is invalid.
    """
    meters = _to_meters(distance)
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= 32000:
        return 6
    # Extended tier: +1 yuan for every started 20 km beyond 32 km.
    extra_steps = math.ceil((meters - 32000) / 20000)
    return 6 + extra_steps


def calculate_fare(distance):
    """Return a ``Fare`` object for the given distance in meters."""
    return Fare(amount_yuan=Sum_money(distance))


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).

    Raises:
        ValueError: If inputs are negative or invalid.
    """
    meters = float(distance)
    if math.isnan(meters) or meters < 0:
        raise ValueError(f"distance must be a non-negative number: {distance!r}")
    if transfer_count < 0:
        raise ValueError(f"transfer_count must not be negative: {transfer_count!r}")
    return (meters / 1000.0) * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
