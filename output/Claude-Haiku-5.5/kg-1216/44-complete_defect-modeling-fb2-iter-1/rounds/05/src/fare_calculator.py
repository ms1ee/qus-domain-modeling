"""Fare and estimated travel time calculation for Beijing Subway journeys.

Fare structure (each band includes its lower bound and excludes its upper bound):
    [0, 6) km     : 3 yuan (also the minimum fare for zero distance)
    [6, 12) km    : 4 yuan
    [12, 22) km   : 5 yuan
    [22, 32) km   : 6 yuan
    [32, ...) km  : 7 yuan, plus 1 yuan for every further started 20 km
Distances are rounded up to whole kilometers before band lookup when
``round_up_distance`` is enabled.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Optional

# Extended-band increment: 1 yuan per 20 km, expressed in yuan per km.
EXTENDED_INCREMENT_PER_KM = 0.05

# Average in-vehicle speed used for travel time estimates (km/h).
AVERAGE_SPEED_KMH = 35.0
# Extra time per line change (minutes): waiting and walking.
TRANSFER_TIME_MINUTES = 4.0

# Minimum fare charged for any journey.
MINIMUM_FARE_YUAN = 3


@dataclass(frozen=True)
class FareTier:
    """A distance band of the fare structure.

    Attributes:
        min_distance_km: Lower bound of the band (inclusive).
        max_distance_km: Upper bound (exclusive); None for an open-ended band.
        fare_yuan: Base fare for the band.
        increment_per_km: Extra yuan per km beyond ``min_distance_km``; the
            surcharge is counted in started blocks of 20 km (0 for fixed bands).
    """

    min_distance_km: float
    max_distance_km: Optional[float]
    fare_yuan: int
    increment_per_km: float = 0.0

    def contains(self, distance_km: float) -> bool:
        """Return True if the distance falls in this band (lower-inclusive)."""
        if distance_km < self.min_distance_km:
            return False
        return self.max_distance_km is None or distance_km < self.max_distance_km


def default_fare_tiers() -> list[FareTier]:
    """Return the Beijing Subway fare bands."""
    return [
        FareTier(0.0, 6.0, 3),
        FareTier(6.0, 12.0, 4),
        FareTier(12.0, 22.0, 5),
        FareTier(22.0, 32.0, 6),
        FareTier(32.0, None, 7, EXTENDED_INCREMENT_PER_KM),
    ]


def _validate_distance(distance_meters: float) -> float:
    """Validate a distance in meters and return it as float.

    Raises:
        ValueError: If the value is not a finite non-negative number.
    """
    if isinstance(distance_meters, bool):
        raise ValueError("distance must be a number")
    try:
        value = float(distance_meters)
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a number") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be finite")
    if value < 0:
        raise ValueError("distance must be non-negative")
    return value


class FareCalculator:
    """Maps travelled distance to a Beijing Subway fare."""

    def __init__(self, tiers: Optional[Iterable[FareTier]] = None, round_up_distance: bool = True) -> None:
        self.tiers: list[FareTier] = list(tiers) if tiers is not None else default_fare_tiers()
        if not self.tiers:
            raise ValueError("at least one fare band is required")
        self.round_up_distance = round_up_distance

    def fare_for_distance_meters(self, distance_meters: float) -> int:
        """Return the fare in yuan for a distance given in meters.

        Args:
            distance_meters: Travelled distance in meters (non-negative).

        Returns:
            The fare in whole yuan. Any journey, including zero distance,
            costs at least the minimum fare.

        Raises:
            ValueError: If the distance is invalid or matches no band.
        """
        meters = _validate_distance(distance_meters)
        if meters == 0:
            return MINIMUM_FARE_YUAN

        km = meters / 1000.0
        if self.round_up_distance:
            km = float(math.ceil(round(km, 9)))

        for tier in self.tiers:
            if tier.contains(km):
                extra = 0
                if tier.max_distance_km is None and tier.increment_per_km > 0:
                    # One yuan for the band itself plus one for every further
                    # started 20 km beyond the band start.
                    beyond = max(0.0, km - tier.min_distance_km)
                    extra = math.floor(round(beyond * tier.increment_per_km, 9)) + 1
                return tier.fare_yuan + int(extra) - (1 if tier.max_distance_km is None else 0)
        raise ValueError(f"no fare band matches distance {distance_meters} m")


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance: float) -> int:  # noqa: N802 - name fixed by the interface
    """Return the Beijing Subway fare in yuan for ``distance`` meters."""
    return _DEFAULT_CALCULATOR.fare_for_distance_meters(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        Estimated time in minutes as a float.

    Raises:
        ValueError: If the distance or transfer count is invalid.
    """
    meters = _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    ride_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return ride_minutes + transfer_count * TRANSFER_TIME_MINUTES
