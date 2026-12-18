"""Beijing Subway fare calculation based on travelled distance."""

import math
from dataclasses import dataclass
from typing import Optional, Tuple

# Speed and transfer time model used for estimated travel time.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


@dataclass(frozen=True)
class FareTier:
    """A distance band with a base price and an optional extension step.

    Intervals are left-closed and right-open: ``min_km <= km < max_km``.
    A distance equal to a boundary therefore belongs to the next higher tier.

    Attributes:
        min_km: Inclusive lower bound in whole kilometres.
        max_km: Exclusive upper bound in whole kilometres, or None if open-ended.
        price: Base price in yuan for the tier.
        increment_km: For open-ended tiers, one extra yuan is added for every
            this many kilometres beyond ``min_km``. 0 means a flat price.
    """

    min_km: int
    max_km: Optional[int]
    price: int
    increment_km: int = 0

    def contains(self, km: int) -> bool:
        """Return True if the whole-kilometre distance falls in this tier."""
        return km >= self.min_km and (self.max_km is None or km < self.max_km)

    def fare_for(self, km: int) -> int:
        """Return the fare in yuan for a distance (in whole km) inside this tier."""
        if self.increment_km > 0:
            return self.price + (km - self.min_km) // self.increment_km
        return self.price


# Fare structure of the Beijing Subway (see PRD section 2.3 / 4.2).
FARE_TIERS: Tuple[FareTier, ...] = (
    FareTier(min_km=0, max_km=6, price=3),
    FareTier(min_km=6, max_km=12, price=4),
    FareTier(min_km=12, max_km=22, price=5),
    FareTier(min_km=22, max_km=32, price=6),
    FareTier(min_km=32, max_km=None, price=7, increment_km=20),
)


def _ceil_km(meters: float) -> int:
    """Convert meters to whole kilometres, rounding fractional kilometres up."""
    # Round to 6 decimals first to avoid float artefacts such as 6000.0000001 -> 7.
    return int(math.ceil(round(meters / 1000.0, 6)))


def Sum_money(distance: float) -> int:
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    km = _ceil_km(distance)
    for tier in FARE_TIERS:
        if tier.contains(km):
            return tier.fare_for(km)
    # Unreachable because the last tier is open-ended.
    raise ArithmeticError(f"No fare tier found for {km} km")


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (1.5 min per km plus 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
