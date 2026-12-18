"""Fare and travel-time calculations for the Beijing Subway."""

import math

# (upper bound in whole kilometers, inclusive, fare in yuan)
FARE_TIERS_KM = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_START_KM = 32      # distance beyond which the extended fare applies
EXTENSION_STEP_KM = 20       # every 20 km (or part thereof) ...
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
        DistanceValueError: If the distance is not a finite real number,
            is negative, or is NaN/infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise DistanceValueError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise DistanceValueError("distance must be a finite number")
    if distance < 0:
        raise DistanceValueError("distance must be a non-negative number")
    return float(distance)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance in meters.

    The distance is rounded up to whole kilometers before applying the tiers:
        0-6 km: 3 yuan (also the minimum fare, including zero distance);
        6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan;
        beyond 32 km: 1 extra yuan for every 20 km (or part thereof).

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        DistanceValueError: If distance is not a finite non-negative number
            (a TypeError and ValueError subclass).
    """
    meters = _validate_distance(distance)
    km = math.ceil(meters / 1000.0)
    for upper_km, fare in FARE_TIERS_KM:
        if km <= upper_km:
            return fare
    base_fare = FARE_TIERS_KM[-1][1]
    extra_km = km - EXTENSION_START_KM
    return base_fare + math.ceil(extra_km / EXTENSION_STEP_KM) * EXTENSION_STEP_FARE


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
