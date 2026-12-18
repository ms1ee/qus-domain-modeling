"""Beijing Subway fare calculation and travel time estimation."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        lower_bound_meters: Inclusive lower bound of the band.
        upper_bound_meters: Exclusive upper bound of the band.
        base_fare: Fare (yuan) at the lower bound of the band.
        step_meters: Distance per fare increment (0 for flat tiers).
        increment: Yuan added per completed step.
    """

    lower_bound_meters: float
    upper_bound_meters: float
    base_fare: int
    step_meters: float = 0.0
    increment: int = 0

    def contains(self, distance_m: float) -> bool:
        return self.lower_bound_meters <= distance_m < self.upper_bound_meters


# Beijing Subway fare structure. Lower bounds are inclusive, so 6000 m costs
# 4 yuan, 12000 m costs 5 yuan, 22000 m costs 6 yuan and 32000 m costs 7 yuan.
# Beyond 32 km the fare grows by 1 yuan for every further 20 km.
FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(0.0, 6000.0, 3),
    FareTier(6000.0, 12000.0, 4),
    FareTier(12000.0, 22000.0, 5),
    FareTier(22000.0, 32000.0, 6),
    FareTier(32000.0, math.inf, 7, step_meters=20000.0, increment=1),
)

AVERAGE_SPEED_KMH = 35.0     # average operating speed of the subway
BOARDING_MINUTES = 2.0       # fixed time for entering and leaving the system
TRANSFER_MINUTES = 5.0       # time spent per line change


def _find_tier(meters: int) -> FareTier:
    for tier in FARE_TIERS:
        if tier.contains(meters):
            return tier
    raise ValueError(f"no fare tier covers {meters} meters")


def Sum_money(distance: float) -> int:
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters. Fractional meters are rounded up.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(distance)  # round fractional distances up to whole meters
    tier = _find_tier(meters)
    if tier.step_meters <= 0 or tier.increment == 0:
        return tier.base_fare
    steps = int((meters - tier.lower_bound_meters) // tier.step_meters)
    return tier.base_fare + steps * tier.increment


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")

    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + travel + transfer_count * TRANSFER_MINUTES
    return round(total, 1)
