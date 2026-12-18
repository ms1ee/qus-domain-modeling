"""Fare and travel time calculation based on the Beijing Subway fare structure.

Fare structure used (distances in meters):
    0 - 6 km (inclusive)        : 3 yuan
    6 km - 12 km (inclusive)    : 4 yuan
    12 km - 22 km (exclusive)   : 5 yuan
    22 km - 32 km (inclusive)   : 6 yuan
    over 32 km                  : 7 yuan for (32 km, 52 km), 8 yuan for [52 km, 72 km), ...
                                  i.e. 7 + one extra yuan per 20 km (left-closed, right-open)
Fractional distances are rounded up to the next whole meter before lookup.
"""

import math

BASIC_FARE = 3
MAX_BASE_DISTANCE_M = 32000
EXTENDED_FARE_STEP_M = 20000
EXTENDED_BASE_FARE = 7       # fare for distances just above 32 km

TRANSFER_TIME_MIN = 5.0          # minutes per transfer
TRAVEL_TIME_MIN_PER_KM = 1.5     # minutes per kilometer


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: travelled distance in meters.

    Returns:
        int: fare in yuan.

    Raises:
        ValueError: if the distance is negative or not a finite number.
    """
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid distance: {distance!r}") from exc

    if not math.isfinite(value) or value < 0:
        raise ValueError(f"Distance must be a non-negative finite number: {distance!r}")

    # Round fractional meters up so that any partial unit is charged.
    meters = math.ceil(value)

    if meters <= 6000:
        return BASIC_FARE
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= MAX_BASE_DISTANCE_M:
        return 6

    # Extended tier: boundary values belong to the next higher tier (left-closed),
    # so 32 km < d < 52 km -> 7 yuan, 52 km <= d < 72 km -> 8 yuan, ...
    extra_steps = (meters - MAX_BASE_DISTANCE_M) // EXTENDED_FARE_STEP_M
    return EXTENDED_BASE_FARE + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers along the route.

    Returns:
        float: estimated time in minutes (about 1.5 min per km plus 5 min per transfer).
    """
    distance_km = max(float(distance), 0.0) / 1000.0
    return distance_km * TRAVEL_TIME_MIN_PER_KM + max(int(transfer_count), 0) * TRANSFER_TIME_MIN
