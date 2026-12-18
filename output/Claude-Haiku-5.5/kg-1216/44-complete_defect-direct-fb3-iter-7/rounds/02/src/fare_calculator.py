"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances in meters, fractional meters rounded up):
    0 - <6 km     : 3 yuan
    6 - <12 km    : 4 yuan
    12 - <22 km   : 5 yuan
    22 - <32 km   : 6 yuan
    >= 32 km      : 6 yuan plus 1 yuan for every (started) 20 km beyond 32 km
"""

import math

METERS_PER_KM = 1000.0

# (exclusive upper bound in meters, fare in yuan), ascending.
FARE_TIERS_METERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENSION_START_METERS = 32000
EXTENSION_STEP_METERS = 20000
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0        # average running speed including stops
TRANSFER_TIME_MINUTES = 5.0     # walking and waiting time per transfer


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {distance!r}")
    if not math.isfinite(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters. Fractional meters are rounded up
            (ceiling rounding) before the fare tier is looked up.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If ``distance`` is not numeric.
        ValueError: If ``distance`` is negative or not finite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)

    for upper_m, fare in FARE_TIERS_METERS:
        if meters < upper_m:
            return fare

    # Beyond 32 km: +1 yuan for every started 20 km beyond the 32 km mark.
    extra_steps = math.ceil((meters - EXTENSION_START_METERS) / EXTENSION_STEP_METERS)
    return FARE_TIERS_METERS[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    travel_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(travel_minutes + transfer_minutes, 1)
