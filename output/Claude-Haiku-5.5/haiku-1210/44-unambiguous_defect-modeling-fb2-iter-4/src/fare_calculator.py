"""Fare calculation according to the Beijing Subway fare structure.

Fare tiers (distances in kilometers, boundaries are inclusive at the lower end):
    0  - 6 km  : 3 yuan
    6  - 12 km : 4 yuan
    12 - 22 km : 5 yuan
    22 - 32 km : 6 yuan
    >= 32 km   : 7 yuan, plus 1 yuan for every further 20 km (started blocks
                 are counted as complete blocks, i.e. floor division).

Fractional meters are rounded up to the next whole meter before the lookup.
"""

import math
from dataclasses import dataclass

EXTENDED_BASE_DISTANCE_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_BLOCK_M = 20000
EXTENDED_STEP_YUAN = 1


@dataclass(frozen=True)
class FareTier:
    """A distance band with its base fare.

    Attributes:
        min_distance_km: Lower bound of the band (inclusive), in km.
        max_distance_km: Upper bound of the band (exclusive), in km.
        base_fare: Fare in yuan for distances inside the band.
        increment_per_km: Average increment per km (informational; 0 for flat tiers).
    """

    min_distance_km: float
    max_distance_km: float
    base_fare: int
    increment_per_km: float


FARE_TIERS = (
    FareTier(0.0, 6.0, 3, 0.0),
    FareTier(6.0, 12.0, 4, 0.0),
    FareTier(12.0, 22.0, 5, 0.0),
    FareTier(22.0, 32.0, 6, 0.0),
)

EXTENDED_TIER = FareTier(32.0, math.inf, EXTENDED_BASE_FARE, EXTENDED_STEP_YUAN / (EXTENDED_BLOCK_M / 1000.0))


def _normalize_distance(distance):
    """Validate a distance in meters and round fractional meters up."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    return int(math.ceil(distance))


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    meters = _normalize_distance(distance)
    for tier in FARE_TIERS:
        upper_m = int(round(tier.max_distance_km * 1000))
        if meters < upper_m:
            return tier.base_fare
    extra = meters - EXTENDED_BASE_DISTANCE_M
    blocks = extra // EXTENDED_BLOCK_M
    return EXTENDED_BASE_FARE + blocks * EXTENDED_STEP_YUAN


# Average operating speed including stops (m/min) and per-transfer time.
AVERAGE_SPEED_M_PER_MIN = 35000.0 / 60.0
TRANSFER_TIME_MIN = 4.0


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate is the in-vehicle time at an average speed of 35 km/h plus
    a fixed waiting/walking time for every line change.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated time in minutes.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    return float(distance) / AVERAGE_SPEED_M_PER_MIN + transfer_count * TRANSFER_TIME_MIN
