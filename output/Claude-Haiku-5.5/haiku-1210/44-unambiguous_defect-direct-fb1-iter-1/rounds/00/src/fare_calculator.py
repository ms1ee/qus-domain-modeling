"""
Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in meters, fractional meters rounded up):
- 0 to under 6 km:      3 yuan
- 6 km to under 12 km:  4 yuan
- 12 km to under 22 km: 5 yuan
- 22 km to under 32 km: 6 yuan
- 32 km and above:      7 yuan, plus 1 yuan for every further 20 km
"""

import math

AVERAGE_SPEED_KMH = 35.0      # average operating speed used for time estimates
BOARDING_TIME_MIN = 2.0       # fixed time for boarding / alighting
TRANSFER_TIME_MIN = 4.0       # time penalty per transfer

# (exclusive upper bound in meters, fare in yuan) for the distance-based tiers.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_TIER_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000


class FareCalculationError(ValueError):
    """Raised when a fare or time cannot be calculated from the given input."""


def _validate_distance(distance):
    """Validate a distance in meters and round fractional meters up."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"distance must be a number of meters, got {distance!r}")
    if not math.isfinite(distance):
        raise FareCalculationError("distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("distance cannot be negative")
    return math.ceil(distance)


def Sum_money(distance):
    """
    Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Boundary examples:
        5999 m -> 3, 6000 m -> 4, 12000 m -> 5, 22000 m -> 6,
        32000 m -> 7, 52000 m -> 8.

    Raises:
        FareCalculationError: if the distance is invalid.
    """
    meters = _validate_distance(distance)
    for upper_bound, fare in FARE_TIERS:
        if meters < upper_bound:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_TIER_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate the travel time of a journey.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the journey.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        FareCalculationError: if the inputs are invalid.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise FareCalculationError("transfer_count must be an integer")
    if transfer_count < 0:
        raise FareCalculationError("transfer_count cannot be negative")
    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + travel_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
