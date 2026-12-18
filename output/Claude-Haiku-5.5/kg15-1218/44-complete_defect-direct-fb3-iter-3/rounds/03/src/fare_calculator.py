"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (distance measured in meters, bands are half-open ranges):
    [0, 6 km)      : 3 yuan   (base fare, also the minimum fare for any trip)
    [6 km, 12 km)  : 4 yuan
    [12 km, 22 km) : 5 yuan
    [22 km, 32 km) : 6 yuan
    [32 km, ...)   : 6 yuan + 1 yuan for every complete 20 km beyond 32 km

Fractional distances are rounded up (ceiling) to the next whole meter before
the tier is determined. This means a distance that is fractionally below a
boundary is charged to the tier that starts at that boundary.
"""

import math

# (lower bound in meters inclusive, fare in yuan) for the progressive tiers.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
MINIMUM_FARE = FARE_TIERS[0][1]        # every trip costs at least the base fare
EXTENSION_BASE_M = 32000               # distance from which the extended fare applies
EXTENSION_BASE_FARE = 6                # fare at the start of the extension
EXTENSION_STEP_M = 20000               # every 20 km ...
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
            values are rounded up to the next meter before tier lookup.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If ``distance`` is not a number.
        ValueError: If ``distance`` is negative, NaN or infinite.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)  # ceiling rounding for fractional distances

    if meters >= EXTENSION_BASE_M:
        blocks = (meters - EXTENSION_BASE_M) // EXTENSION_STEP_M
        return EXTENSION_BASE_FARE + blocks * EXTENSION_STEP_FARE

    fare = FARE_TIERS[0][1]
    for lower_bound, tier_fare in FARE_TIERS:
        if meters >= lower_bound:
            fare = tier_fare
    return fare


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
