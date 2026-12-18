"""Beijing Subway fare calculation.

Official fare structure (distance in meters, fractional meters rounded up):
    0-6 km (inclusive): 3 yuan
    6-12 km (inclusive): 4 yuan
    12-22 km (inclusive): 5 yuan
    22-32 km (inclusive): 6 yuan
    beyond 32 km: 6 yuan + 1 yuan for every started 20 km beyond 32 km
"""

import math
from dataclasses import dataclass

AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MINUTES = 2.0
TRANSFER_TIME_MINUTES = 5.0


@dataclass(frozen=True)
class FareTier:
    """A distance band with its flat fare.

    Attributes:
        min_distance_km: Lower bound of the band in kilometers.
        max_distance_km: Upper bound of the band (inclusive) in kilometers.
        fare_yuan: Flat fare in yuan for the band.
        increment_per_km: Extra yuan per started block (0 for flat tiers).
    """

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int
    increment_per_km: float = 0.0


FARE_TIERS = (
    FareTier(0, 6, 3),
    FareTier(6, 12, 4),
    FareTier(12, 22, 5),
    FareTier(22, 32, 6),
)

EXTENSION_START_M = 32000
EXTENSION_BLOCK_M = 20000
EXTENSION_INCREMENT_YUAN = 1


def _normalize_distance(distance):
    """Validate a distance in meters and round fractional values up.

    Raises:
        TypeError: If the distance is not a real number.
        ValueError: If the distance is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if isinstance(distance, float) and not math.isfinite(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return math.ceil(distance)


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travel distance.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = _normalize_distance(distance)
    for tier in FARE_TIERS:
        if meters <= int(tier.max_distance_km * 1000):
            return tier.fare_yuan
    base_fare = FARE_TIERS[-1].fare_yuan
    extra_distance = meters - EXTENSION_START_M
    blocks = -(-extra_distance // EXTENSION_BLOCK_M)  # started 20 km blocks
    return base_fare + blocks * EXTENSION_INCREMENT_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated minutes including boarding time and transfer time.

    Raises:
        TypeError/ValueError: For invalid inputs.
    """
    meters = _normalize_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return float(travel_minutes + transfer_minutes + BOARDING_TIME_MINUTES)
