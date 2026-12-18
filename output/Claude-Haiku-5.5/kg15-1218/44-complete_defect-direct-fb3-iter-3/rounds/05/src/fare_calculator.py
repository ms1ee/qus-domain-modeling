"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (official Beijing convention, distance in meters):
    up to 6 km (inclusive)        : 3 yuan   (minimum fare for any trip)
    above 6 km up to 12 km        : 4 yuan
    above 12 km up to 22 km       : 5 yuan
    above 22 km up to 32 km       : 6 yuan
    above 32 km                   : 6 yuan + 1 yuan for every started 20 km
                                    beyond 32 km

Fractional distances are rounded up to the next whole kilometer before the
tier is determined, as required by the PRD's ceiling-rounding rule.
"""

import math

METERS_PER_KM = 1000

# (upper bound in kilometers inclusive, fare in yuan) for the progressive tiers.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
MINIMUM_FARE = FARE_TIERS[0][1]        # every trip costs at least the base fare
EXTENSION_BASE_KM = FARE_TIERS[-1][0]  # distance after which the extended fare applies
EXTENSION_STEP_KM = 20                 # every started 20 km ...
EXTENSION_STEP_FARE = 1                # ... adds 1 yuan

AVERAGE_SPEED_KMH = 35.0               # average in-train speed including stops
BOARDING_TIME_MIN = 2.0                # time to enter the system and board
TRANSFER_TIME_MIN = 5.0                # time spent per line change


def _validate_distance(distance, name="distance"):
    """Ensure a distance is a finite, non-negative real number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"{name} must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError(f"{name} must be a finite number")
    if distance < 0:
        raise ValueError(f"{name} must not be negative")


def Sum_money(distance):
    """Compute the subway fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Travelled distance in meters (int or float). Fractional
            kilometers are rounded up to the next whole kilometer.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If ``distance`` is not a number.
        ValueError: If ``distance`` is negative, NaN or infinite.
    """
    _validate_distance(distance)
    km = math.ceil(distance / METERS_PER_KM)  # ceiling rounding in kilometers

    for upper_bound, fare in FARE_TIERS:
        if km <= upper_bound:
            return fare

    extra_km = km - EXTENSION_BASE_KM
    blocks = -(-extra_km // EXTENSION_STEP_KM)  # started 20 km blocks
    return FARE_TIERS[-1][1] + blocks * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes on the trip.

    Returns:
        float: Estimated total travel time in minutes.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")

    ride_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return ride_minutes + BOARDING_TIME_MIN + transfer_count * TRANSFER_TIME_MIN
