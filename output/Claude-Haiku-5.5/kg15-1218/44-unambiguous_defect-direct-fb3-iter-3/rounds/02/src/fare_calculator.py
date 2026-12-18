"""Beijing Subway fare calculation and travel time estimation.

Fare structure:
    0  < d < 6 km      : 3 yuan
    6  <= d < 12 km    : 4 yuan
    12 <= d < 22 km    : 5 yuan
    22 <= d < 32 km    : 6 yuan
    d >= 32 km         : 7 yuan, plus 1 yuan for every full 20 km beyond 32 km
Boundary values enter the higher tier (e.g. exactly 6000 m costs 4 yuan).
"""

import math

BASIC_FARE = 3
EXTENDED_BASE_FARE = 7
EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000

# (lower bound inclusive in meters, upper bound exclusive in meters, fare, description)
FARE_TIERS = (
    (0, 6000, 3, "Basic tier (0-6 km)"),
    (6000, 12000, 4, "Progressive tier (6-12 km)"),
    (12000, 22000, 5, "Progressive tier (12-22 km)"),
    (22000, 32000, 6, "Progressive tier (22-32 km)"),
    (32000, None, 7, "Extended tier (over 32 km)"),
)

# Travel time model parameters.
AVERAGE_SPEED_KMH = 35.0     # average in-service speed including station stops
TRANSFER_TIME_MIN = 5.0      # walking and waiting time per transfer


def _validate_distance(distance):
    """Validate and convert a distance in meters to float.

    Accepts any real-number type convertible with float() (int, float,
    Decimal, Fraction, ...). Booleans and non-convertible values are rejected.

    Raises:
        TypeError: If the value is not a usable number.
        ValueError: If the value is NaN or negative.
    """
    if isinstance(distance, bool) or distance is None:
        raise TypeError("distance must be a number of meters")
    try:
        value = float(distance)
    except (TypeError, ValueError) as exc:
        raise TypeError("distance must be a number of meters") from exc
    if math.isnan(value):
        raise ValueError("distance must not be NaN")
    if value < 0:
        raise ValueError("distance must not be negative")
    return value


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (fractional values allowed).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative or NaN.
    """
    d = _validate_distance(distance)
    if d < 6000:
        return 3
    if d < 12000:
        return 4
    if d < 22000:
        return 5
    if d < 32000:
        return 6
    # Extended tier: 1 yuan for every full 20 km beyond 32 km.
    extra_steps = math.floor((d - EXTENDED_START_M) / EXTENDED_STEP_M)
    return EXTENDED_BASE_FARE + extra_steps


def get_fare_tier(distance):
    """Return a human-readable description of the fare tier for a distance."""
    d = _validate_distance(distance)
    for lower, upper, _fare, description in FARE_TIERS:
        if upper is None or d < upper:
            return description
    return FARE_TIERS[-1][3]


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate is the in-train time at an average speed plus a fixed
    penalty for each transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes (non-negative integer).

    Returns:
        float: Estimated travel time in minutes, rounded to 0.1 minute.
    """
    d = _validate_distance(distance)
    if isinstance(transfer_count, bool) or transfer_count is None:
        raise TypeError("transfer_count must be an integer")
    try:
        transfers = int(transfer_count)
    except (TypeError, ValueError) as exc:
        raise TypeError("transfer_count must be an integer") from exc
    if transfers < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (d / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfers * TRANSFER_TIME_MIN
    return round(total, 1)
