"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distance is rounded up to whole kilometers first, then the
tiers are read as half-open ranges as written in the PRD):

    0 km  <= d < 6 km    : 3 yuan
    6 km  <= d < 12 km   : 4 yuan
    12 km <= d < 22 km   : 5 yuan
    22 km <= d < 32 km   : 6 yuan
    d >= 32 km           : 7 yuan, plus 1 yuan for every further (started)
                           20 km beyond 32 km
"""

import math

# Fare tiers as (lower bound in whole kilometers inclusive, fare in yuan).
FARE_TIERS = ((0, 3), (6, 4), (12, 5), (22, 6))
EXTENSION_START_KM = 32         # distance from which the extended rule applies
EXTENSION_BASE_FARE = 7         # fare at the start of the extended rule
EXTENSION_STEP_KM = 20          # every 20 km beyond the start ...
EXTENSION_STEP_FARE = 1         # ... adds 1 yuan

METERS_PER_KM = 1000.0
AVERAGE_SPEED_KMH = 35.0        # average operating speed including stops
TRANSFER_TIME_MIN = 4.0         # average time lost per line transfer (minutes)


def _validate_distance(distance):
    """Ensure ``distance`` is a finite, non-negative number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def ceil_kilometers(distance_m) -> int:
    """Round a distance in meters up to whole kilometers (ceiling rounding).

    Any started kilometer counts as a full kilometer for fare purposes.
    """
    _validate_distance(distance_m)
    kilometers = distance_m / METERS_PER_KM
    # round() guards against floating point noise such as 6.000000000001 km.
    return int(math.ceil(round(kilometers, 9)))


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    km = ceil_kilometers(distance)
    fare = FARE_TIERS[0][1]
    for lower_km, tier_fare in FARE_TIERS:
        if km >= lower_km:
            fare = tier_fare
    if km < EXTENSION_START_KM:
        return fare
    steps = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return EXTENSION_BASE_FARE + steps * EXTENSION_STEP_FARE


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
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    riding_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    total = riding_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(float(total), 2)
