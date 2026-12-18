"""
Fare calculation for the Beijing Subway.

Fare structure (distances are in meters):
    [0, 6 km)      : 3 yuan
    [6 km, 12 km)  : 4 yuan
    [12 km, 22 km) : 5 yuan
    [22 km, 32 km) : 6 yuan
    >= 32 km       : 6 yuan, plus 1 yuan for every started 20 km beyond 32 km
                     (32 km -> 6 yuan, (32 km, 52 km] -> 7 yuan, (52 km, 72 km] -> 8 yuan, ...)

Fractional distances are rounded up (ceiling rounding) when computing the
number of started 20 km extension steps.
"""

from dataclasses import dataclass
from typing import Optional, Tuple

#: Average operating speed of the subway including stops, in km/h.
AVERAGE_SPEED_KMH = 35.0
#: Extra time for each transfer, in minutes.
TRANSFER_TIME_MIN = 5.0

#: Tier thresholds in meters (lower bound of each tier, inclusive).
TIER_START_M = (0, 6000, 12000, 22000)
#: Fares (yuan) for the progressive tiers, aligned with TIER_START_M.
TIER_FARES = (3, 4, 5, 6)
#: Distance (meters) at which the extended tier begins.
EXTENDED_START_M = 32000
#: Base fare for the extended tier.
EXTENDED_BASE_FARE = 6
#: Length of each extended-fare step beyond 32 km, in meters.
EXTENDED_STEP_M = 20000


@dataclass(frozen=True)
class FareRule:
    """One distance tier of the fare structure."""

    tier_name: str
    min_distance_km: float
    max_distance_km: Optional[float]
    fare_amount: int
    increment_per_km: float


#: Documented fare tiers (informational).
FARE_RULES: Tuple[FareRule, ...] = (
    FareRule("base", 0.0, 6.0, 3, 0.0),
    FareRule("progressive_6_12", 6.0, 12.0, 4, 0.0),
    FareRule("progressive_12_22", 12.0, 22.0, 5, 0.0),
    FareRule("progressive_22_32", 22.0, 32.0, 6, 0.0),
    FareRule("extended", 32.0, None, 6, 1.0 / 20.0),
)


def Sum_money(distance: float) -> int:
    """
    Compute the subway fare for a travelled distance.

    Args:
        distance: travelled distance in meters.

    Returns:
        The fare in yuan (integer).

    Raises:
        ValueError: if the distance is negative, not finite, or not a number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if distance != distance or distance in (float("inf"), float("-inf")) or distance < 0:
        raise ValueError(f"distance must be a finite non-negative value, got {distance}")

    if distance >= EXTENDED_START_M:
        # Ceiling rounding of the started 20 km steps beyond 32 km.
        excess = distance - EXTENDED_START_M
        steps = int(-(-excess // EXTENDED_STEP_M)) if excess > 0 else 0
        return EXTENDED_BASE_FARE + steps

    fare = TIER_FARES[0]
    for start, tier_fare in zip(TIER_START_M, TIER_FARES):
        if distance >= start:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """
    Estimate the travel time of a journey.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers on the journey.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        ValueError: if an argument is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel_min = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(travel_min + transfer_count * TRANSFER_TIME_MIN, 1)
