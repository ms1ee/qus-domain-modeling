"""Beijing Subway fare calculation and travel-time estimation.

Fare structure (distances in kilometers, boundaries belong to the higher tier):
    [0, 6)    -> 3 yuan
    [6, 12)   -> 4 yuan
    [12, 22)  -> 5 yuan
    [22, 32)  -> 6 yuan
    [32, ...) -> 7 yuan, plus 1 yuan for every further 20 km
Fractional meters are rounded up before the tier lookup.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Tuple

METERS_PER_KM = 1000
EXTENDED_STEP_METERS = 20000
AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MINUTES = 2.0
TRANSFER_TIME_MINUTES = 4.0


@dataclass(frozen=True)
class FareTier:
    """One fare band. ``max_distance_km`` may be infinity for the open-ended tier."""

    min_distance_km: float
    max_distance_km: float
    fare: int
    increment_per_20km: int = 0

    def contains_meters(self, meters: int) -> bool:
        """Return True if ``meters`` falls in this tier (lower bound inclusive)."""
        return self.min_distance_km * METERS_PER_KM <= meters < self.max_distance_km * METERS_PER_KM


DEFAULT_TIERS: Tuple[FareTier, ...] = (
    FareTier(0, 6, 3),
    FareTier(6, 12, 4),
    FareTier(12, 22, 5),
    FareTier(22, 32, 6),
    FareTier(32, math.inf, 7, 1),
)


def _normalize_distance(distance: float) -> int:
    """Validate a distance in meters and round it up to a whole meter."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance cannot be negative")
    return math.ceil(distance)


class FareCalculator:
    """Maps a travelled distance to a fare using a list of fare tiers."""

    def __init__(self, tiers: Iterable[FareTier] = DEFAULT_TIERS) -> None:
        tier_list = sorted(tiers, key=lambda tier: tier.min_distance_km)
        if not tier_list:
            raise ValueError("at least one fare tier is required")
        self.tiers: Tuple[FareTier, ...] = tuple(tier_list)

    def calculate(self, distance: float) -> int:
        """Return the fare in yuan for ``distance`` meters."""
        meters = _normalize_distance(distance)
        for tier in self.tiers:
            if tier.contains_meters(meters):
                fare = tier.fare
                if tier.increment_per_20km:
                    base = int(tier.min_distance_km * METERS_PER_KM)
                    steps = (meters - base) // EXTENDED_STEP_METERS
                    fare += steps * tier.increment_per_20km
                return int(fare)
        raise ValueError(f"no fare tier matches a distance of {distance} meters")


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance: float) -> int:
    """Calculate the Beijing Subway fare in yuan for a distance in meters.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        The fare in yuan as an integer.

    Raises:
        ValueError: If the distance is negative, non-numeric, or not finite.
    """
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    The estimate combines a fixed boarding allowance, in-vehicle time at an
    average operating speed, and a fixed penalty for each transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated travel time in minutes.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    meters_per_minute = AVERAGE_SPEED_KMH * METERS_PER_KM / 60.0
    in_vehicle = distance / meters_per_minute
    transfer_time = transfer_count * TRANSFER_TIME_MINUTES
    return float(BOARDING_TIME_MINUTES + in_vehicle + transfer_time)
