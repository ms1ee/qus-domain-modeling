"""Beijing Subway fare calculation and travel time estimation."""

import math
from typing import NamedTuple


class FareTier(NamedTuple):
    """A distance segment with its fixed fare, distances in whole kilometers.

    A tier covers rounded-up kilometers k with min_km < k <= max_km
    (the first tier also includes 0 km).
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
# Extended fare: beyond 32 km, 1 yuan is added immediately, then 1 more yuan
# for every further 20 km (or part of it) travelled beyond 32 km.
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_YUAN = 1
EXTENSION_INITIAL_YUAN = 1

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

    The distance is rounded up to whole kilometers first. Tier boundaries are
    inclusive on the upper end (exactly 6 km costs 3 yuan, 6.001 km costs 4 yuan).
    Beyond 32 km the fare is 7 yuan, plus 1 yuan for every further 20 km.
    """
    _validate_distance(distance)
    km = _ceil_kilometers(distance)
    for tier in FARE_TIERS:
        if km <= tier.max_km:
            return tier.fare_yuan
    extra_steps = (km - EXTENSION_START_KM - 1) // EXTENSION_STEP_KM
    return (
        FARE_TIERS[-1].fare_yuan
        + EXTENSION_INITIAL_YUAN
        + extra_steps * EXTENSION_STEP_YUAN
    )


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes for a distance in meters and a number of transfers."""
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
