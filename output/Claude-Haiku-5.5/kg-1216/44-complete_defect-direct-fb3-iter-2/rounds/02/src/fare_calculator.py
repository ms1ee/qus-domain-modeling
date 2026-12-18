"""Beijing Subway fare calculation and travel time estimation.

Fare structure:
    0-6 km      : 3 yuan
    6-12 km     : 4 yuan
    12-22 km    : 5 yuan
    22-32 km    : 6 yuan
    beyond 32 km: 7 yuan, plus 1 yuan for every further full 20 km
                  travelled beyond 32 km

Distances are rounded up to the next whole kilometre before the tier is
looked up, so for example 6.2 km is charged in the 6-12 km tier.
"""

import math


# (upper bound in km inclusive, fare in yuan)
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_BASE_FARE = 7      # fare for the first distance block beyond 32 km
EXTENSION_STEP_FARE = 1

RIDE_SPEED_KMH = 35.0        # average in-service speed of urban subway trains
TRANSFER_TIME_MIN = 5.0      # walking and waiting time per line change


def _validate_distance(distance):
    """Ensure *distance* is a finite, non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def billable_kilometres(distance):
    """Return the distance in whole kilometres, rounded up (ceiling rounding).

    Args:
        distance: distance in meters.

    Returns:
        Integer number of billable kilometres.
    """
    _validate_distance(distance)
    return math.ceil(distance / 1000)


def Sum_money(distance):
    """Return the subway fare in yuan for a trip of *distance* meters.

    Args:
        distance: total travel distance in meters.

    Returns:
        Fare as an integer number of yuan.
    """
    km = billable_kilometres(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    # Beyond 32 km: base fare of 7 yuan plus 1 yuan per further full 20 km.
    extra_steps = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return EXTENSION_BASE_FARE + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line changes.

    Returns:
        Estimated time in minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    ride_minutes = (distance / 1000.0) / RIDE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MIN
    return round(ride_minutes + transfer_minutes, 1)
