"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure:
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every (started) 20 km beyond 32 km

Boundary values follow the lower tier: 6000 m costs 4 yuan, 12000 m costs
5 yuan, 22000 m costs 6 yuan and 32000 m costs 7 yuan.
"""

import math


class FareError(ValueError):
    """Raised when a fare cannot be calculated for the given input."""


# (exclusive upper bound in meters, fare in yuan) for the basic and progressive tiers.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

# Travel time model parameters.
AVERAGE_SPEED_KMH = 35.0      # average speed including station stops
BOARDING_TIME_MIN = 3.0       # waiting and boarding time for the whole trip
TRANSFER_TIME_MIN = 5.0       # walking and waiting time per transfer


def _validate_distance(distance):
    """Validate a distance in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareError(f"Distance must be a number, got {distance!r}")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise FareError("Distance must be a finite number")
    if value < 0:
        raise FareError("Distance must not be negative")
    return value


def Sum_money(distance):
    """Return the subway fare (in yuan) for a trip of the given distance.

    Args:
        distance: travelled distance in meters (int or float). Fractional
                  meters are handled by the tier comparisons; in the extended
                  tier any started 20 km step is charged.

    Returns:
        int fare in yuan.

    Raises:
        FareError: if the distance is not a valid non-negative number.
    """
    value = _validate_distance(distance)
    for upper, fare in FARE_TIERS:
        if value < upper:
            return fare
    extra_steps = math.ceil((value - EXTENDED_START_M) / EXTENDED_STEP_M)
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers on the route.

    Returns:
        float estimated duration in minutes.

    Raises:
        FareError: if the distance is invalid.
        ValueError: if transfer_count is negative or not an integer.
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise ValueError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel = value / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    return float(BOARDING_TIME_MIN + travel + transfer_count * TRANSFER_TIME_MIN)
