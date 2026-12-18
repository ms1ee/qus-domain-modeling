"""Beijing Subway fare calculation and travel time estimation."""

import math
from typing import NamedTuple


class FareTier(NamedTuple):
    """A distance segment with its fixed fare, distances in whole kilometers.

    A tier covers rounded-up kilometers k with min_km <= k < max_km.
    """

    min_km: float
    max_km: float
    fare_yuan: int


# Basic fare structure: 0-6 km 3 yuan, 6-12 km 4 yuan, 12-22 km 5 yuan, 22-32 km 6 yuan.
FARE_TIERS = (
    FareTier(0, 6, 3),
    FareTier(6, 12, 4),
    FareTier(12, 22, 5),
    FareTier(22, 32, 6),
)
# Extended fare: beyond 32 km, +1 yuan for every 20 km (or part of it) beyond 32 km.
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


def _validate_distance(distance):
    """Ensure the distance is a finite, non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def _ceil_kilometers(distance_m):
    """Convert meters to kilometers and round fractional kilometers up."""
    km = distance_m / 1000.0
    # round() removes floating point noise such as 6.000000000001 before ceiling.
    return math.ceil(round(km, 9))


def Sum_money(distance):
    """Return the fare in yuan for a travel distance given in meters.

    The distance is rounded up to whole kilometers first, so any fractional
    distance is charged at the tier of the next whole kilometer. Tier lookup
    uses min_km <= k < max_km. Distances above 32 km cost 6 yuan plus 1 yuan
    for every 20 km (or part of it) beyond 32 km.
    """
    _validate_distance(distance)
    km = _ceil_kilometers(distance)
    for tier in FARE_TIERS:
        if tier.min_km <= km < tier.max_km:
            return tier.fare_yuan
    if km <= EXTENSION_START_KM:
        return FARE_TIERS[-1].fare_yuan
    extra_steps = math.ceil((km - EXTENSION_START_KM) / EXTENSION_STEP_KM)
    return FARE_TIERS[-1].fare_yuan + extra_steps * EXTENSION_STEP_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes for a distance in meters and a number of transfers."""
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
