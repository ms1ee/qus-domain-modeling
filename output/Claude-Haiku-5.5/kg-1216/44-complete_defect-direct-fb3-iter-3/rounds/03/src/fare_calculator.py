"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distance is rounded up to whole kilometers first):

    0 km  - 6 km   : 3 yuan
    6 km  - 12 km  : 4 yuan
    12 km - 22 km  : 5 yuan
    22 km - 32 km  : 6 yuan
    over 32 km     : 6 yuan, plus 1 yuan for every full 20 km beyond 32 km
                     (fare increases by 1 yuan each time another 20 km is completed)
"""

import math

# Fare tiers as (upper bound in whole kilometers inclusive, fare in yuan).
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
BASE_EXTENSION_KM = 32          # distance after which the extended fare rule applies
EXTENSION_STEP_KM = 20          # every full 20 km ...
EXTENSION_STEP_FARE = 1         # ... beyond 32 km adds 1 yuan

METERS_PER_KM = 1000.0
AVERAGE_SPEED_KMH = 35.0        # average operating speed including stops
TRANSFER_TIME_MIN = 4.0         # average time lost per line transfer (minutes)


class DistanceValueError(TypeError, ValueError):
    """Raised for invalid distance or count arguments.

    It is both a TypeError (wrong type) and a ValueError (invalid value), so
    callers may catch either exception type.
    """


def _validate_distance(distance):
    """Ensure ``distance`` is a finite, non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise DistanceValueError(
            f"distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise DistanceValueError("distance must be a finite number")
    if distance < 0:
        raise DistanceValueError("distance must be non-negative")


def ceil_kilometers(distance_m) -> int:
    """Round a distance in meters up to whole kilometers (ceiling rounding)."""
    _validate_distance(distance_m)
    kilometers = distance_m / METERS_PER_KM
    # round() guards against floating point noise such as 6.000000000001 km.
    return int(math.ceil(round(kilometers, 9)))


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Raises:
        DistanceValueError: If distance is not a number, or is negative,
            NaN or infinite. It is also a ValueError and a TypeError.
    """
    km = ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_km = km - BASE_EXTENSION_KM
    steps = extra_km // EXTENSION_STEP_KM
    return FARE_TIERS[-1][1] + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise DistanceValueError("transfer_count must be an integer")
    if transfer_count < 0:
        raise DistanceValueError("transfer_count must be non-negative")

    riding_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    total = riding_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(float(total), 2)
