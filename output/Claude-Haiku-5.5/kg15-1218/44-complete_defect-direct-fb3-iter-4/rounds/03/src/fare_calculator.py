"""Fare and travel-time calculations for the Beijing Subway."""

import math

# Tier lower bounds in meters (inclusive) and the fare charged from that bound.
# A distance exactly on a boundary is charged at the higher tier.
FARE_TIER_BOUNDS_M = ((0, 3), (6000, 4), (12000, 5), (22000, 6))
EXTENSION_START_M = 32000    # distance beyond which the extended fare applies
EXTENSION_STEP_M = 20000     # every 20 km (or part thereof) ...
EXTENSION_STEP_FARE = 1      # ... adds 1 yuan
AVERAGE_SPEED_KMH = 35.0     # average in-service speed used for time estimates
TRANSFER_TIME_MINUTES = 5.0  # time cost of each transfer


class DistanceValueError(TypeError, ValueError):
    """Raised for invalid distance inputs.

    Subclasses both TypeError (wrong type) and ValueError (invalid value),
    so callers can catch either.
    """


def _validate_distance(distance):
    """Validate a distance in meters and return it as float.

    Raises:
        DistanceValueError: If the distance is not a real number, is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise DistanceValueError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise DistanceValueError("distance must be a non-negative number")
    return float(distance)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance in meters.

    Tiers (lower bound inclusive):
        [0, 6 km): 3 yuan; [6 km, 12 km): 4 yuan;
        [12 km, 22 km): 5 yuan; [22 km, 32 km): 6 yuan.
    Beyond 32 km, 1 extra yuan is added for every 20 km (or part thereof),
    with fractional distances rounded up.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        DistanceValueError: If distance is not numeric, negative or NaN
            (a TypeError and ValueError subclass).
    """
    meters = _validate_distance(distance)
    fare = FARE_TIER_BOUNDS_M[0][1]
    for lower_m, tier_fare in FARE_TIER_BOUNDS_M:
        if meters >= lower_m:
            fare = tier_fare
    if meters < EXTENSION_START_M:
        return fare
    base_fare = FARE_TIER_BOUNDS_M[-1][1]
    extra_m = meters - EXTENSION_START_M
    return base_fare + math.ceil(extra_m / EXTENSION_STEP_M) * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated time in minutes, rounded to one decimal place.

    Raises:
        DistanceValueError: For an invalid distance.
        ValueError: For an invalid transfer count.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    ride_minutes = meters / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    total = ride_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 1)
