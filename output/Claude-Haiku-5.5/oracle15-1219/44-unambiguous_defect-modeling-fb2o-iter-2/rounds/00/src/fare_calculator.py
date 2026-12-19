"""
Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km (or part thereof
                    counted as completed steps)

Boundary values belong to the higher tier (e.g. exactly 6000 m costs 4 yuan).
"""

import math
from dataclasses import dataclass
from typing import Optional, Sequence

METERS_PER_KM = 1000.0
AVERAGE_SPEED_KMH = 35.0        # average in-service speed of metro trains
TRANSFER_TIME_MIN = 4.0         # minutes lost per line transfer
BOARDING_TIME_MIN = 2.0         # fixed waiting/boarding time per trip


@dataclass(frozen=True)
class FareTier:
    """
    One distance band of the fare structure.

    Attributes:
        min_distance: Inclusive lower bound in meters.
        max_distance: Exclusive upper bound in meters, None for open-ended tier.
        base_fare: Fare in yuan at the start of the tier.
        increase_per_km: Additional yuan per kilometer beyond ``min_distance``
            (only used by the open-ended tier; the step is applied in whole yuan).
    """

    min_distance: float
    max_distance: Optional[float]
    base_fare: int
    increase_per_km: float


# Fare tiers in ascending order.
FARE_TIERS: Sequence[FareTier] = (
    FareTier(0.0, 6000.0, 3, 0.0),
    FareTier(6000.0, 12000.0, 4, 0.0),
    FareTier(12000.0, 22000.0, 5, 0.0),
    FareTier(22000.0, 32000.0, 6, 0.0),
    FareTier(32000.0, None, 7, 0.05),  # +1 yuan per 20 km
)


def Sum_money(distance: float) -> int:
    """
    Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in whole yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    d = float(distance)
    for tier in FARE_TIERS:
        if tier.max_distance is None or d < tier.max_distance:
            if d < tier.min_distance:
                continue
            if tier.max_distance is None:
                extra_km = (d - tier.min_distance) / METERS_PER_KM
                # round first to remove binary floating point noise
                steps = math.floor(round(extra_km * tier.increase_per_km, 6))
                return tier.base_fare + int(steps)
            return tier.base_fare
    # Unreachable because the last tier is open-ended.
    raise ValueError(f"No fare tier matches distance {distance}")


class FareCalculator:
    """Object wrapper around the fare structure for consumers that prefer objects."""

    def __init__(self, tiers: Sequence[FareTier] = FARE_TIERS) -> None:
        self.tiers = tuple(tiers)
        self.rounding_unit = "yuan (whole, floor)"

    def calculate(self, distance: float) -> int:
        """Return the fare in yuan for the given distance in meters."""
        return Sum_money(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """
    Estimate the travel time of a trip.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes, rounded to two decimals.

    Raises:
        ValueError: If distance is negative or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    km = distance / METERS_PER_KM
    riding = km / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + riding + transfer_count * TRANSFER_TIME_MIN
    return round(total, 2)
