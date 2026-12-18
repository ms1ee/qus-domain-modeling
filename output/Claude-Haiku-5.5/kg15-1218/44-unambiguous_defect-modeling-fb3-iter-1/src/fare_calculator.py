"""
Beijing Subway fare calculation and travel time estimation.

Fare structure:
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km
Boundary values belong to the higher tier (e.g. exactly 6000 m costs 4 yuan).
"""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        min_distance_m: inclusive lower bound in meters
        max_distance_m: exclusive upper bound in meters, None for open-ended
        base_fare_yuan: fare at the lower bound of the tier
        step_m: distance in meters per additional 1 yuan (0 = flat tier)
    """

    min_distance_m: float
    max_distance_m: Optional[float]
    base_fare_yuan: int
    step_m: float = 0.0


FARE_TIERS = (
    FareTier(0.0, 6000.0, 3),
    FareTier(6000.0, 12000.0, 4),
    FareTier(12000.0, 22000.0, 5),
    FareTier(22000.0, 32000.0, 6),
    FareTier(32000.0, None, 7, 20000.0),
)

AVERAGE_SPEED_KMH = 35.0     # average in-service speed used for time estimates
TRANSFER_MINUTES = 3.0       # walking and waiting time per transfer


def _select_tier(distance_m):
    """Return the FareTier applicable to ``distance_m``."""
    for tier in FARE_TIERS:
        if tier.max_distance_m is None or distance_m < tier.max_distance_m:
            return tier
    raise ValueError("No fare tier matches the given distance")


def Sum_money(distance):
    """Return the fare in yuan (int) for a travel distance in meters.

    Raises ValueError for negative or non-numeric distances.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    tier = _select_tier(float(distance))
    fare = tier.base_fare_yuan
    if tier.step_m > 0:
        fare += int((float(distance) - tier.min_distance_m) // tier.step_m)
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes from distance (meters) and transfer count.

    The estimate is the in-vehicle time at the average speed plus a fixed
    allowance of TRANSFER_MINUTES for every transfer.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, (int, float)):
        raise ValueError("Transfer count must be a number")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return travel_minutes + transfer_count * TRANSFER_MINUTES
