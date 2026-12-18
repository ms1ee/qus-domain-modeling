"""Fare calculation based on the Beijing Subway fare structure.

Fare structure (distance is rounded up to whole kilometers):
    0-6 km    : 3 yuan
    6-12 km   : 4 yuan
    12-22 km  : 5 yuan
    22-32 km  : 6 yuan
    beyond 32 km: 6 yuan, plus 1 yuan for each 20 km step beyond 32 km.
        The first step is charged on entering the extension (33 km onward),
        and another yuan is added at every further full 20 km
        (52 km, 72 km, ...).
"""

import math
from dataclasses import dataclass

METERS_PER_KILOMETER = 1000
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_INCREMENT_YUAN = 1

# Estimated time model
AVERAGE_SPEED_KMH = 35.0        # average operating speed including stops
BOARDING_MINUTES = 1.0          # fixed time for boarding/alighting
MINUTES_PER_TRANSFER = 5.0      # walking time for each line transfer


@dataclass(frozen=True)
class FareTier:
    """One progressive fare band.

    Attributes:
        min_kilometers: Lower bound of the band (exclusive, except for the first band).
        max_kilometers: Upper bound of the band (inclusive).
        fare_yuan: Fare charged in this band.
    """

    min_kilometers: float
    max_kilometers: float
    fare_yuan: int


FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)


def _validate_distance(distance):
    """Ensure the distance is a finite, non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number of meters, got {distance!r}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError(f"Distance must be finite, got {distance!r}")
    if distance < 0:
        raise ValueError(f"Distance must not be negative, got {distance!r}")


def ceil_kilometers(distance):
    """Convert meters to whole kilometers, rounding any fraction up.

    The ceiling is computed with integer arithmetic on meters, so exact
    kilometer boundaries are never affected by floating-point error.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    return -(-meters // METERS_PER_KILOMETER)


def Sum_money(distance):
    """Return the subway fare in yuan for a trip of the given distance.

    Args:
        distance: Trip distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    kilometers = ceil_kilometers(distance)
    for tier in FARE_TIERS:
        if kilometers <= tier.max_kilometers:
            return tier.fare_yuan
    # Beyond 32 km: 1 extra yuan on entering the extension, then 1 more at
    # every further full 20 km beyond the threshold.
    steps = (kilometers - EXTENSION_THRESHOLD_KM) // EXTENSION_STEP_KM + 1
    return FARE_TIERS[-1].fare_yuan + steps * EXTENSION_INCREMENT_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Trip distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance or transfer count is invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (distance / METERS_PER_KILOMETER) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + BOARDING_MINUTES + transfer_count * MINUTES_PER_TRANSFER
    return round(float(total), 2)
