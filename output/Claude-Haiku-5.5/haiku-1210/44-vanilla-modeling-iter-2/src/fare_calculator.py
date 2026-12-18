"""Beijing Subway fare calculation and travel-time estimation.

Fare structure (distance in meters, left-closed right-open intervals):
    [0, 6000)          -> 3 yuan
    [6000, 12000)      -> 4 yuan
    [12000, 22000)     -> 5 yuan
    [22000, 32000)     -> 6 yuan
    [32000, ...)       -> 7 yuan, +1 yuan for every additional 20 km
"""

import math
from dataclasses import dataclass


class FareCalculationError(Exception):
    """Raised when a fare cannot be calculated for a route."""


@dataclass(frozen=True)
class FareTier:
    """A fare band: min_distance (inclusive) to max_distance (exclusive), in meters."""

    min_distance: float
    max_distance: float
    price: int


FARE_TIERS = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
)

EXTENDED_BASE_DISTANCE = 32000
EXTENDED_BASE_PRICE = 7
EXTENDED_STEP_DISTANCE = 20000

# Travel time model
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a trip of the given distance.

    Fractional distances are rounded up to the next whole meter (ceiling),
    and boundary values enter the next tier.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"Distance must be a number, got {distance!r}")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise ValueError(f"Distance must be a finite non-negative value, got {distance!r}")

    meters = math.ceil(distance)
    for tier in FARE_TIERS:
        if tier.min_distance <= meters < tier.max_distance:
            return tier.price

    extra_steps = (meters - EXTENDED_BASE_DISTANCE) // EXTENDED_STEP_DISTANCE
    return EXTENDED_BASE_PRICE + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated minutes (about 1.5 min per km plus 5 min per transfer).
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("Distance and transfer count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
