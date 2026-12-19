"""Fare calculation and travel time estimation for Beijing Subway trips."""

import math
from dataclasses import dataclass

# Estimated travel time parameters.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        min_distance: Lower bound in meters (inclusive, left-closed).
        max_distance: Upper bound in meters (exclusive, right-open).
        price: Fare in yuan for the band.
        increment_distance: For the extended tier, meters per 1-yuan increment.
    """

    min_distance: float
    max_distance: float
    price: int
    increment_distance: float = 0.0


# Basic and progressive tiers. Boundaries are left-closed, right-open: a
# boundary value is charged according to the next higher price tier.
#   [0, 6 km)       -> 3 yuan
#   [6 km, 12 km)   -> 4 yuan
#   [12 km, 22 km)  -> 5 yuan
#   [22 km, 32 km)  -> 6 yuan
BASE_TIERS = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
)

# Start of the extended tier: from 32 km onward the fare is 7 yuan and rises by
# 1 yuan every 20 km (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...).
BASE_MAX_DISTANCE = 32000
EXTENDED_TIER = FareTier(BASE_MAX_DISTANCE, math.inf, 7, 20000)


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Fractional distances are rounded up to the next whole meter before the
    fare is looked up. Boundary values fall into the next higher tier.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise ValueError(f"Distance must be a number, got {distance!r}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError(f"Distance must be finite, got {distance!r}")
    if distance < 0:
        raise ValueError(f"Distance must not be negative, got {distance!r}")

    meters = math.ceil(distance)
    for tier in BASE_TIERS:
        if tier.min_distance <= meters < tier.max_distance:
            return tier.price

    steps = math.floor((meters - EXTENDED_TIER.min_distance) / EXTENDED_TIER.increment_distance)
    return EXTENDED_TIER.price + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated travel time in minutes (about 1.5 min/km plus 5 min per transfer).

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("Distance must not be negative.")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative.")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
