"""Fare and travel time calculation based on the Beijing Subway fare structure.

Fare structure used (distances in meters, boundaries follow the PRD examples):
    0 - 6 km (inclusive)        : 3 yuan
    6 km - 12 km (inclusive)    : 4 yuan
    12 km - 22 km (exclusive)   : 5 yuan
    22 km - 32 km (inclusive)   : 6 yuan
    over 32 km                  : 6 yuan + 1 yuan per additional 20 km
                                  (fractional steps are rounded up)
Fractional distances are rounded up to the next whole meter before lookup.
"""

import math

BASIC_FARE = 3
FARE_STEP_TIERS = (
    (6000, 4),    # (6 km, 12 km]  -> 4 yuan
    (12000, 5),   # (12 km, 22 km) -> 5 yuan
    (22000, 6),   # [22 km, 32 km] -> 6 yuan
)
MAX_BASE_DISTANCE_M = 32000
EXTENDED_FARE_STEP_M = 20000
EXTENDED_BASE_FARE = 6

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

    # Extended tier: one extra yuan for every additional 20 km (rounded up).
    extra_steps = math.ceil((meters - MAX_BASE_DISTANCE_M) / EXTENDED_FARE_STEP_M)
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
