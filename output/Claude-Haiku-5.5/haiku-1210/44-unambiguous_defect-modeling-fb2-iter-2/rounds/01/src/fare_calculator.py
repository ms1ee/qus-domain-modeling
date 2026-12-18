"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure:
* 0 - 6 km      : 3 yuan
* 6 - 12 km     : 4 yuan
* 12 - 22 km    : 5 yuan
* 22 - 32 km    : 6 yuan
* over 32 km    : 7 yuan, plus 1 yuan for every further 20 km

Boundary values belong to the higher tier (6000 m -> 4 yuan, 12000 m -> 5 yuan,
22000 m -> 6 yuan, 32000 m -> 7 yuan). Fractional distances are rounded up to
the next whole meter before the tier lookup.
"""

import math
from dataclasses import dataclass
from typing import Iterable, List, Optional

# Length of one extended-tier fare increment (20 km in meters).
INCREMENT_STEP_M = 20000

# Travel-time model constants.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_MINUTES = 5.0


@dataclass(frozen=True)
class FareTier:
    """A distance band with a base fare and an optional per-20-km increment.

    ``min_distance`` is inclusive, ``max_distance`` is exclusive; ``None`` means
    the tier is open-ended. Distances are in meters.
    """

    min_distance: float
    max_distance: Optional[float]
    base_fare: int
    increment_per_20km: int = 0

    def contains(self, distance: int) -> bool:
        """Return True if ``distance`` (meters) belongs to this tier."""
        if distance < self.min_distance:
            return False
        return self.max_distance is None or distance < self.max_distance

    def fare_for(self, distance: int) -> int:
        """Return the fare for ``distance`` (assumed to belong to this tier)."""
        steps = 0
        if self.increment_per_20km:
            steps = int((distance - self.min_distance) // INCREMENT_STEP_M)
        return self.base_fare + steps * self.increment_per_20km


DEFAULT_TIERS: tuple = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
    FareTier(32000, None, 7, 1),
)


def _validate_distance(distance: object) -> float:
    """Validate a distance in meters and return it as a float.

    Raises:
        ValueError: if the value is not a finite non-negative number.
    """
    if isinstance(distance, bool):
        raise ValueError("distance must be a number")
    try:
        value = float(distance)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ValueError("distance must be a number") from exc
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be finite")
    if value < 0:
        raise ValueError("distance must not be negative")
    return value


def _round_up_meters(distance: object) -> int:
    """Validate a distance and round it up to a whole meter."""
    return int(math.ceil(_validate_distance(distance)))


class FareCalculator:
    """Maps a travelled distance to a fare using an ordered tier table."""

    def __init__(self, tiers: Optional[Iterable[FareTier]] = None) -> None:
        tier_list: List[FareTier] = list(tiers) if tiers is not None else list(DEFAULT_TIERS)
        if not tier_list:
            raise ValueError("at least one fare tier is required")
        self.tiers: List[FareTier] = sorted(tier_list, key=lambda t: t.min_distance)

    def calculate(self, distance: float) -> int:
        """Return the fare in yuan for ``distance`` meters.

        Raises:
            ValueError: if the distance is invalid.
        """
        meters = _round_up_meters(distance)
        for tier in self.tiers:
            if tier.contains(meters):
                return tier.fare_for(meters)
        raise ValueError(f"no fare tier covers distance {meters} m")


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance: float) -> int:
    """Return the Beijing Subway fare in yuan for a distance in meters.

    Args:
        distance: travelled distance in meters (fractions are rounded up).

    Returns:
        The fare as an integer number of yuan.

    Raises:
        ValueError: if the distance is negative or not a finite number.
    """
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    The estimate is the riding time at an average speed of 35 km/h plus a
    fixed allowance of 5 minutes for every transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line changes.

    Returns:
        Estimated travel time in minutes (float, unrounded).

    Raises:
        ValueError: for invalid distance or transfer count.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise ValueError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    riding_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return float(riding_minutes + transfer_count * TRANSFER_MINUTES)
