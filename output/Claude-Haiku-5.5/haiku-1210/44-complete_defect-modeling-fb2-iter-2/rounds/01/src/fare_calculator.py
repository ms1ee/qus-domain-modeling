"""Fare calculation based on the Beijing Subway fare structure."""

import math
from dataclasses import dataclass

# Estimated travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
BOARDING_OVERHEAD_MIN = 2.0
TRANSFER_TIME_MIN = 3.0


@dataclass(frozen=True)
class FareTier:
    """One distance band of the fare table.

    A distance (in whole kilometers, rounded up) belongs to the band when
    min_km < km <= max_km; the first band also covers 0 km.
    Bands with increment_km > 0 add increment_yuan for every started increment_km
    beyond min_km.
    """

    min_km: float
    max_km: float
    fare_yuan: int
    increment_km: float = 0.0
    increment_yuan: int = 0


FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
    FareTier(32.0, float("inf"), 6, 20.0, 1),
)

# Every positive trip, including a zero-length one, costs at least the base fare.
MINIMUM_FARE_YUAN = FARE_TIERS[0].fare_yuan


def _fare_for_km(km):
    """Map a whole-kilometer distance to a fare using FARE_TIERS."""
    for tier in FARE_TIERS:
        if km <= tier.max_km:
            if tier.increment_km > 0 and km > tier.min_km:
                steps = math.ceil((km - tier.min_km) / tier.increment_km)
                return tier.fare_yuan + steps * tier.increment_yuan
            return tier.fare_yuan
    raise ValueError(f"No fare tier covers {km} km")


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
    if km <= 0:
        return MINIMUM_FARE_YUAN
    return int(_fare_for_km(km))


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
