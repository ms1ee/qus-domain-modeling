"""Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0 - < 6 km        : 3 yuan
    6 - < 12 km       : 4 yuan
    12 - < 22 km      : 5 yuan
    22 - < 32 km      : 6 yuan
    >= 32 km          : 7 yuan, plus 1 yuan for every further 20 km

Distances are given in meters. Fractional meters are rounded up, so that any
distance that partly enters a tier is charged at that tier.
"""

import math

# (exclusive upper bound in meters, fare in yuan) for the basic/progressive tiers.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_M = 32000       # extended tier starts at 32 km
EXTENDED_BASE_FARE = 7         # fare at the start of the extended tier
EXTENDED_STEP_M = 20000        # every 20 km beyond 32 km...
EXTENDED_STEP_FARE = 1         # ...adds 1 yuan

AVERAGE_SPEED_KMH = 35.0       # average running speed including station stops
TRANSFER_TIME_MIN = 5.0        # walking/waiting time per transfer


def _normalize_distance(distance):
    """Validate a distance in meters and round it up to a whole meter."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    return int(math.ceil(distance))


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    meters = _normalize_distance(distance)
    for upper_bound, fare in FARE_TIERS:
        if meters < upper_bound:
            return fare
    extra_steps = (meters - EXTENDED_START_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + extra_steps * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate is the running time at an average speed of 35 km/h plus a
    fixed time penalty of 5 minutes for each transfer.

    Args:
        distance: Travelled distance in meters (non-negative number).
        transfer_count: Number of transfers (non-negative integer).

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        TypeError: If the arguments are not numeric.
        ValueError: If the distance or transfer count is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    running_min = (float(distance) / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return float(running_min + transfer_count * TRANSFER_TIME_MIN)
