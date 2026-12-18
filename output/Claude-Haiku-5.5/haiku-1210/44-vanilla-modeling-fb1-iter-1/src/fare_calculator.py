"""Beijing Subway fare calculation and travel time estimation."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareTier:
    """A distance band (left-closed, right-open) with its fare in yuan.

    Attributes:
        min_distance: Lower bound in meters (inclusive).
        max_distance: Upper bound in meters (exclusive).
        fare: Fare in yuan.
    """

    min_distance: float
    max_distance: float
    fare: int


# Basic and progressive tiers. Boundaries follow the left-closed, right-open rule.
FARE_TIERS = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
)

# Extended tier: from 32 km, +1 yuan per additional 20 km, starting at 7 yuan.
EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_BASE_FARE = 7

# Travel time model.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Fractional distances are rounded up to the next whole meter before the
    tier lookup, so the result is never lower than the strict tier rule.

    Args:
        distance: Travelled distance in meters (int or float, non-negative).

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise ValueError("Distance must be a finite non-negative number")

    meters = math.ceil(distance)
    for tier in FARE_TIERS:
        if tier.min_distance <= meters < tier.max_distance:
            return tier.fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).

    Raises:
        ValueError: If inputs are negative or not numeric.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("Distance must be a non-negative number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("Transfer count must be a non-negative integer")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
