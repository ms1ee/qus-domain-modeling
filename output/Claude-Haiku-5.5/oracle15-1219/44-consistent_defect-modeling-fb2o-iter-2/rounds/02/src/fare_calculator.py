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
        min_distance: Lower bound in meters.
        max_distance: Upper bound in meters.
        price: Fare in yuan for the band.
        increment_distance: For the extended tier, meters per 1-yuan increment.
    """

    min_distance: float
    max_distance: float
    price: int
    increment_distance: float = 0.0


# Basic and progressive tiers, matching the PRD's worked boundary examples:
#   up to 6 km            -> 3 yuan
#   over 6 km up to 12 km -> 4 yuan
#   over 12 km to 22 km   -> 5 yuan (exclusive of 22 km)
#   22 km to 32 km        -> 6 yuan (22 km and 32 km both priced at 6 yuan)
BASE_TIERS = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
)

# Upper limit of the base tiers.
BASE_MAX_DISTANCE = 32000

# Extended tier: beyond 32 km, 1 yuan more per 20 km
# (32-52 km: 7 yuan, 52-72 km: 8 yuan).
EXTENDED_TIER = FareTier(BASE_MAX_DISTANCE, math.inf, 6, 20000)


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Fractional distances are rounded up to the next whole meter before the
    fare is looked up.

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
    if meters <= BASE_TIERS[0].max_distance:
        return BASE_TIERS[0].price
    if meters <= BASE_TIERS[1].max_distance:
        return BASE_TIERS[1].price
    if meters < BASE_TIERS[2].max_distance:
        return BASE_TIERS[2].price
    if meters <= BASE_TIERS[3].max_distance:
        return BASE_TIERS[3].price

    steps = math.ceil((meters - EXTENDED_TIER.min_distance) / EXTENDED_TIER.increment_distance)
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
