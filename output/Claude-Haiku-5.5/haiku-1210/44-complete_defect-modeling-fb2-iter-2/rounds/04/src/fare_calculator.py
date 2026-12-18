"""Fare calculation based on the Beijing Subway fare structure."""

import math
from dataclasses import dataclass

# Estimated travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
BOARDING_OVERHEAD_MIN = 2.0
TRANSFER_TIME_MIN = 3.0


@dataclass(frozen=True)
class FareTier:
    """One distance band of the base fare table.

    A whole-kilometer distance km belongs to the band when min_km < km <= max_km;
    the first band also covers 0 km.
    """

    min_km: float
    max_km: float
    fare_yuan: int


BASE_FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)

# Beyond 32 km the base fare of 6 yuan applies, and every started 20 km beyond
# 32 km adds 1 yuan.
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1


def _fare_for_km(km):
    """Map a whole-kilometer distance to a fare using the tables above."""
    if km < 0:
        raise ValueError(f"No fare tier covers {km} km")
    for tier in BASE_FARE_TIERS:
        if km <= tier.max_km:
            return tier.fare_yuan
    # Over 32 km: each started 20 km beyond 32 km adds one yuan.
    steps = -(-(km - EXTENSION_START_KM) // EXTENSION_STEP_KM)  # ceiling division
    return BASE_FARE_TIERS[-1].fare_yuan + steps * EXTENSION_STEP_YUAN


def Sum_money(distance):
    """Return the fare in yuan for a distance given in meters.

    The distance is converted to kilometers and rounded up (ceiling) so that any
    fractional kilometer is charged as the next whole kilometer. Zero-length
    distances are charged the minimum (base) fare.

    Raises:
        ValueError: if the distance is negative.
    """
    meters = float(distance)
    if meters < 0:
        raise ValueError("distance must be non-negative")
    # round() guards against floating-point noise such as 6000.0000000001 m.
    km = math.ceil(round(meters / 1000.0, 6))
    return int(_fare_for_km(km))


# Alias for callers that use a more descriptive name.
calculate_fare = Sum_money


def calculate_estimated_time(distance, transfer_count):
    """Return the estimated travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line changes.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    speed_m_per_min = AVERAGE_SPEED_KMH * 1000.0 / 60.0
    riding = float(distance) / speed_m_per_min
    return riding + BOARDING_OVERHEAD_MIN + transfer_count * TRANSFER_TIME_MIN
