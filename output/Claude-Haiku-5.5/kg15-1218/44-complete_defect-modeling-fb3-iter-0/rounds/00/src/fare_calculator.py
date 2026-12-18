"""
Fare calculation for the Beijing Subway.

Fare structure:
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    > 32 km   : 6 yuan + 1 yuan for every further 20 km (or part thereof)

Distances are rounded up to the next whole kilometer before the tier is chosen.
"""

import math
from dataclasses import dataclass
from typing import Optional, Tuple

#: Average operating speed of the subway including stops, in km/h.
AVERAGE_SPEED_KMH = 35.0
#: Extra time for each transfer, in minutes.
TRANSFER_TIME_MIN = 5.0
#: Length of each extended-fare step beyond 32 km, in km.
EXTENDED_STEP_KM = 20


@dataclass(frozen=True)
class FareRule:
    """One distance tier of the fare structure."""

    tier_name: str
    min_distance_km: float
    max_distance_km: Optional[float]
    fare_amount: int
    increment_per_km: float


#: Documented fare tiers (informational and used for reporting).
FARE_RULES: Tuple[FareRule, ...] = (
    FareRule("base", 0.0, 6.0, 3, 0.0),
    FareRule("progressive_6_12", 6.0, 12.0, 4, 0.0),
    FareRule("progressive_12_22", 12.0, 22.0, 5, 0.0),
    FareRule("progressive_22_32", 22.0, 32.0, 6, 0.0),
    FareRule("extended", 32.0, None, 6, 1.0 / EXTENDED_STEP_KM),
)


def Sum_money(distance: float) -> int:
    """
    Compute the subway fare for a travelled distance.

    Args:
        distance: travelled distance in meters.

    Returns:
        The fare in yuan (integer).

    Raises:
        ValueError: if the distance is negative or not a finite number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError(f"distance must be a finite non-negative value, got {distance}")

    # Ceiling rounding of fractional kilometers.
    km = math.ceil(distance / 1000.0)

    if km <= FARE_RULES[0].max_distance_km:
        return FARE_RULES[0].fare_amount
    if km <= FARE_RULES[1].max_distance_km:
        return FARE_RULES[1].fare_amount
    if km <= FARE_RULES[2].max_distance_km:
        return FARE_RULES[2].fare_amount
    if km <= FARE_RULES[3].max_distance_km:
        return FARE_RULES[3].fare_amount

    base = FARE_RULES[4].fare_amount
    extra_steps = math.ceil((km - 32) / EXTENDED_STEP_KM)
    return base + extra_steps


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
