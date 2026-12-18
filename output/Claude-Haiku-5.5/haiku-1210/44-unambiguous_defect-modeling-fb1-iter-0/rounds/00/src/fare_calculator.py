"""Beijing Subway fare calculation based on the distance-tier fare structure.

Fare structure:
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every additional 20 km
Distances are rounded up to the next whole meter before the tier lookup,
so 6000 m falls into the 4-yuan tier, 12000 m into the 5-yuan tier, and so on.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional, Sequence

from errors import FareCalculationError

# Extended tier: 1 yuan per 20 km beyond 32 km.
EXTENDED_INCREMENT_PER_KM = 0.05

# Average operating speed and fixed time components for travel time estimation.
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 2.0
TRANSFER_MINUTES = 4.0


@dataclass(frozen=True)
class FareTier:
    """A distance band with a base fare and an optional per-km increment.

    Attributes:
        min_distance: Inclusive lower bound of the band in meters.
        max_distance: Exclusive upper bound of the band in meters (math.inf for the last tier).
        base_fare: Fare in yuan at the lower bound of the band.
        increment_per_km: Additional yuan per kilometer beyond min_distance.
    """

    min_distance: float
    max_distance: float
    base_fare: int
    increment_per_km: float = 0.0

    def contains(self, meters: int) -> bool:
        """Return True if the distance (in whole meters) lies in this band."""
        return self.min_distance <= meters < self.max_distance


DEFAULT_TIERS: tuple[FareTier, ...] = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
    FareTier(32000, math.inf, 7, EXTENDED_INCREMENT_PER_KM),
)


class FareCalculator:
    """Maps a travelled distance to a fare using a list of contiguous tiers."""

    def __init__(self, tiers: Optional[Sequence[FareTier]] = None) -> None:
        tier_list = list(tiers) if tiers is not None else list(DEFAULT_TIERS)
        if not tier_list:
            raise ValueError("At least one fare tier is required")
        tier_list.sort(key=lambda t: t.min_distance)
        for previous, current in zip(tier_list, tier_list[1:]):
            if previous.max_distance != current.min_distance:
                raise ValueError("Fare tiers must be contiguous")
        if tier_list[-1].max_distance != math.inf:
            raise ValueError("The last fare tier must be open-ended")
        self.tiers: list[FareTier] = tier_list

    def tier_for(self, meters: int) -> FareTier:
        """Return the tier that covers the given whole-meter distance."""
        for tier in self.tiers:
            if tier.contains(meters):
                return tier
        raise FareCalculationError(f"No fare tier covers distance {meters} m")

    def calculate(self, distance: float) -> int:
        """Compute the fare in yuan for a distance given in meters.

        Args:
            distance: Travelled distance in meters (fractions are rounded up).

        Returns:
            The fare in whole yuan.

        Raises:
            FareCalculationError: If the distance is invalid.
        """
        if isinstance(distance, bool) or not isinstance(distance, (int, float)):
            raise FareCalculationError("Distance must be a number")
        if not math.isfinite(distance) or distance < 0:
            raise FareCalculationError(f"Distance must be a finite non-negative value, got {distance}")
        meters = math.ceil(distance)
        tier = self.tier_for(meters)
        extra = 0
        if tier.increment_per_km > 0:
            km_over = (meters - tier.min_distance) / 1000.0
            # Small epsilon guards against floating point error at exact multiples.
            extra = math.floor(km_over * tier.increment_per_km + 1e-9)
        return int(tier.base_fare + extra)


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance: float) -> int:
    """Return the Beijing Subway fare in yuan for a distance in meters."""
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes from distance (meters) and transfer count.

    The estimate combines riding time at an average speed, a fixed boarding
    allowance, and a fixed allowance for each transfer.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or not math.isfinite(distance) or distance < 0:
        raise FareCalculationError(f"Invalid distance for time estimation: {distance}")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError(f"Invalid transfer count for time estimation: {transfer_count}")
    riding = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    minutes = riding + BOARDING_MINUTES + transfer_count * TRANSFER_MINUTES
    return round(float(minutes), 1)
