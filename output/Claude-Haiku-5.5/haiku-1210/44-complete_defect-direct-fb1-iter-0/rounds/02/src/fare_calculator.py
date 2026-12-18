"""
Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0-6 km      : 3 yuan
    6-12 km     : 4 yuan
    12-22 km    : 5 yuan
    22-32 km    : 6 yuan
    > 32 km     : 6 yuan + 1 yuan for every further (or fractional) 20 km

Distances are rounded up to the next whole kilometre before the tier lookup,
so any fraction of a kilometre is charged as a full kilometre.
"""

import math

# (upper bound in km inclusive, fare in yuan) for the progressive tiers.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def _validate_distance(distance):
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: travelled distance in meters.

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if distance is not numeric.
        ValueError: if distance is negative.
    """
    _validate_distance(distance)
    km = math.ceil(distance / 1000.0)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_steps = math.ceil((km - EXTENSION_THRESHOLD_KM) / EXTENSION_STEP_KM)
    return FARE_TIERS[-1][1] + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line transfers.

    Returns:
        float: estimated travel time in minutes.
    """
    _validate_distance(distance)
    if not isinstance(transfer_count, int) or isinstance(transfer_count, bool) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return travel_minutes + transfer_count * TRANSFER_TIME_MIN


def fare_tier_table():
    """Return the fare tiers as a list of (description, fare) tuples."""
    table = []
    lower = 0
    for upper, fare in FARE_TIERS:
        table.append((f"{lower}-{upper} km", fare))
        lower = upper
    table.append((f"over {EXTENSION_THRESHOLD_KM} km", f"{FARE_TIERS[-1][1]} + 1 per {EXTENSION_STEP_KM} km"))
    return table
