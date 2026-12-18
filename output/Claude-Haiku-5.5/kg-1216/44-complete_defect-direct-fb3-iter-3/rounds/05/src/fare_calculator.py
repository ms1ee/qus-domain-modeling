"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distances in meters, as stated in the PRD):

    0 m      <= d <= 6000 m    : 3 yuan
    6000 m    < d <= 12000 m   : 4 yuan
    12000 m   < d <= 22000 m   : 5 yuan
    22000 m   < d <= 32000 m   : 6 yuan
    d > 32000 m                : 6 yuan plus 1 yuan for every started
                                 20000 m beyond 32000 m

Fractional distances are rounded up (ceiling) to whole meters before the
tier lookup, so any distance strictly inside a tier takes that tier's fare.
"""

import math

# Tier upper bounds in meters (inclusive) and the fare charged up to that bound.
FARE_TIERS_M = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
EXTENSION_START_M = 32000       # extended rule applies above this distance
EXTENSION_STEP_M = 20000        # every started 20 km beyond the start ...
EXTENSION_STEP_FARE = 1         # ... adds 1 yuan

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
    # round() guards against floating point noise such as 6000.0000000001 m.
    return int(math.ceil(round(distance_m / 1000.0, 9)))


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Raises:
        DistanceValueError: If distance is not a number, or is negative,
            NaN or infinite. It is also a ValueError and a TypeError.
    """
    _validate_distance(distance)
    meters = math.ceil(round(distance, 9))
    for upper_m, fare in FARE_TIERS_M:
        if meters <= upper_m:
            return fare
    steps = math.ceil((meters - EXTENSION_START_M) / EXTENSION_STEP_M)
    return FARE_TIERS_M[-1][1] + steps * EXTENSION_STEP_FARE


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

    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = riding_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(float(total), 2)
