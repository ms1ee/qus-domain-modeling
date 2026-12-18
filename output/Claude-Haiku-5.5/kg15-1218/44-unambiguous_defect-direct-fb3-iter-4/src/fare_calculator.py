"""Fare calculation and travel time estimation for the Beijing Subway.

Fare structure:
    0 - under 6 km     : 3 yuan
    6 - under 12 km    : 4 yuan
    12 - under 22 km   : 5 yuan
    22 - under 32 km   : 6 yuan
    32 km and above    : 7 yuan, plus 1 yuan for every further 20 km

Boundary values belong to the higher tier (e.g. exactly 6000 m costs 4 yuan).
Fractional meters are rounded up before the tier is determined.
"""

import math

# (upper bound in meters exclusive, fare in yuan) for the basic/progressive tiers.
BASE_FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)

EXTENDED_START_M = 32000     # extended tier starts at 32 km
EXTENDED_BASE_FARE = 7       # fare at exactly 32 km
EXTENDED_STEP_M = 20000      # +1 yuan for every 20 km beyond 32 km

AVERAGE_SPEED_KMH = 35.0     # average speed including station stops
BOARDING_MINUTES = 2.0       # fixed boarding/alighting overhead
TRANSFER_MINUTES = 5.0       # walking/waiting time per transfer


def _normalize_distance(distance):
    """Validate a distance in meters and round it up to a whole meter."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    return int(math.ceil(distance))


def Sum_money(distance):
    """Return the subway fare in yuan for a travelled distance in meters.

    Args:
        distance: Travelled distance in meters (int or float).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = _normalize_distance(distance)
    for upper, fare in BASE_FARE_TIERS:
        if meters < upper:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate combines in-train time at an average operating speed, a fixed
    boarding overhead, and a penalty for each transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.
    """
    meters = _normalize_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    travel_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + travel_minutes + transfer_count * TRANSFER_MINUTES
    return round(total, 1)
