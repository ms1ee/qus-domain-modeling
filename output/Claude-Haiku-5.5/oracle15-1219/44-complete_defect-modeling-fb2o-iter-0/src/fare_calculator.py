"""Fare calculation based on the Beijing Subway fare structure."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareTier:
    """A distance band (in kilometers) and its flat fare in yuan.

    The band upper bound is inclusive (e.g. 0-6 km costs 3 yuan).
    """

    min_km: float
    max_km: float
    fare_yuan: int


# Basic fare tiers.
FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)

# Beyond the last basic tier: +1 yuan for every 20 km (or part thereof) beyond 32 km.
EXTENDED_BASE_KM = 32.0
EXTENDED_STEP_KM = 20.0
EXTENDED_STEP_FARE = 1

# Average operating speed used for time estimates (km/h) and time per transfer (minutes).
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 3.0


def _whole_km(distance_m):
    """Convert meters to whole kilometers by truncating the fractional part."""
    # round() removes floating-point noise such as 5999.9999999999 m.
    return math.floor(round(distance_m / 1000.0, 9))


def Sum_money(distance):
    """Compute the fare in yuan for a trip of the given distance.

    Args:
        distance: Travel distance in meters (non-negative).

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is negative or not a number.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    km = _whole_km(distance)
    for tier in FARE_TIERS:
        if km <= tier.max_km:
            return tier.fare_yuan

    last_fare = FARE_TIERS[-1].fare_yuan
    extra_steps = math.ceil(round((km - EXTENDED_BASE_KM) / EXTENDED_STEP_KM, 9))
    return last_fare + extra_steps * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters (non-negative).
        transfer_count: Number of line changes (non-negative).

    Returns:
        float: Estimated time in minutes, rounded to two decimals.

    Raises:
        ValueError: If inputs are negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return round(travel + transfer_count * TRANSFER_TIME_MINUTES, 2)
