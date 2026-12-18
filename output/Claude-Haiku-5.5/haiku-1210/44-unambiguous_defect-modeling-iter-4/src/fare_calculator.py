"""Fare calculation and travel-time estimation for the Beijing Subway."""

from __future__ import annotations

import math
from dataclasses import dataclass

# Average operating speed used for time estimates (km/h).
AVERAGE_SPEED_KMH = 35.0
# Fixed boarding/platform time added to every trip (minutes).
BOARDING_TIME_MINUTES = 2.0
# Waiting plus walking time added for each transfer (minutes).
TRANSFER_TIME_MINUTES = 5.0


@dataclass(frozen=True)
class FareTier:
    """A distance band with a base fare and an optional extension increment.

    Attributes:
        min_distance_meters: inclusive lower bound of the band.
        max_distance_meters: exclusive upper bound (``float('inf')`` for the
            open-ended extended tier).
        base_fare: fare in yuan at the lower bound of the band.
        increment_per_km: extra yuan per kilometer beyond the lower bound,
            applied in whole-yuan steps (0.05 means +1 yuan per 20 km).
    """

    min_distance_meters: float
    max_distance_meters: float
    base_fare: int
    increment_per_km: float = 0.0


DEFAULT_TIERS = (
    FareTier(0.0, 6000.0, 3),
    FareTier(6000.0, 12000.0, 4),
    FareTier(12000.0, 22000.0, 5),
    FareTier(22000.0, 32000.0, 6),
    FareTier(32000.0, float("inf"), 7, increment_per_km=0.05),
)


class FareCalculator:
    """Maps a travel distance (meters) to a fare (yuan) using fare tiers."""

    def __init__(self, tiers=None):
        self.tiers = list(tiers) if tiers is not None else list(DEFAULT_TIERS)

    def calculate(self, distance_meters: float) -> int:
        """Return the fare in yuan for the given distance in meters.

        Fractional meters are rounded up, so any distance reaching a boundary
        enters the next tier (e.g. 6000 m -> 4 yuan).

        Raises:
            ValueError: for negative, NaN, infinite, or non-numeric distances.
        """
        if isinstance(distance_meters, bool) or not isinstance(
                distance_meters, (int, float)):
            raise ValueError("distance must be a number of meters")
        if math.isnan(distance_meters) or math.isinf(distance_meters):
            raise ValueError("distance must be finite")
        if distance_meters < 0:
            raise ValueError("distance must not be negative")

        distance = math.ceil(distance_meters)
        for tier in self.tiers:
            if tier.min_distance_meters <= distance < tier.max_distance_meters:
                extra = 0
                if tier.increment_per_km > 0:
                    excess_km = (distance - tier.min_distance_meters) / 1000.0
                    extra = math.floor(excess_km * tier.increment_per_km + 1e-9)
                return tier.base_fare + extra
        raise ValueError(f"no fare tier covers distance {distance_meters}")


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a distance given in meters."""
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    The estimate combines in-vehicle time at an average speed, a fixed
    boarding time, and a waiting/walking allowance per transfer.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line transfers.

    Returns:
        Estimated time in minutes, rounded to one decimal place.

    Raises:
        ValueError: for negative inputs or non-numeric values.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise ValueError("transfer_count must be an integer")
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer_count must not be negative")
    in_vehicle = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = (in_vehicle + BOARDING_TIME_MINUTES
             + transfer_count * TRANSFER_TIME_MINUTES)
    return round(total, 1)
