"""Fare calculation based on the Beijing Subway fare structure.

Tiers (left-closed, right-open distance intervals):
    0-6 km: 3 yuan; 6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan;
    over 32 km: 7 yuan, plus 1 yuan for every additional 20 km.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

INF = float("inf")


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        min_distance_meters: Inclusive lower bound in meters.
        max_distance_meters: Exclusive upper bound in meters (inf for open tier).
        fare_yuan: Base fare for the tier in yuan.
        increment_km: For extended tiers, the length in km per extra yuan
            (0 for fixed tiers).
    """

    min_distance_meters: float
    max_distance_meters: float
    fare_yuan: int
    increment_km: int = 0


FARE_TIERS: tuple[FareTier, ...] = (
    FareTier(0.0, 6000.0, 3, 0),
    FareTier(6000.0, 12000.0, 4, 0),
    FareTier(12000.0, 22000.0, 5, 0),
    FareTier(22000.0, 32000.0, 6, 0),
    FareTier(32000.0, INF, 7, 20),
)


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a travel distance given in meters.

    Fractional distances are rounded up to the next whole meter before the
    tier is selected, and boundary values belong to the higher tier
    (e.g. 6000 m costs 4 yuan).

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise ValueError("distance must be a finite non-negative number")
    meters = math.ceil(distance)
    for tier in FARE_TIERS:
        if tier.min_distance_meters <= meters < tier.max_distance_meters:
            if tier.increment_km <= 0:
                return tier.fare_yuan
            step_meters = tier.increment_km * 1000
            extra = int((meters - tier.min_distance_meters) // step_meters)
            return tier.fare_yuan + extra
    raise ValueError(f"No fare tier covers distance {distance}")


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Uses roughly 1.5 minutes per kilometre plus roughly 5 minutes per transfer.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers.

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * 1.5 + transfer_count * 5.0
