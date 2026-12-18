"""Fare and travel time calculation for the Beijing Subway.

Fare structure:
    0 - 6 km          : 3 yuan
    6 - 12 km         : 4 yuan
    12 - 22 km        : 5 yuan
    22 - 32 km        : 6 yuan
    over 32 km        : 7 yuan, plus 1 yuan for every further 20 km

Boundary values follow the PRD: 6000 m -> 4 yuan, 12000 m -> 5 yuan,
22000 m -> 6 yuan, 32000 m -> 7 yuan. Fractional meters are rounded up.
"""

import math
from numbers import Real

# (lower bound in meters, fare in yuan) for the fixed tiers, ascending.
FARE_TIER_BOUNDARIES_M = ((0, 3), (6000, 4), (12000, 5), (22000, 6))
EXTENDED_TIER_START_M = 32000
EXTENDED_TIER_BASE_FARE = 7
EXTENDED_TIER_STEP_M = 20000

# Average operating speed including station stops, in km/h.
AVERAGE_SPEED_KMH = 35.0
# Average extra time spent per transfer, in minutes.
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance):
    if not isinstance(distance, Real) or isinstance(distance, bool):
        raise TypeError("Distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance must not be negative")
    return value


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance given in meters.

    Args:
        distance: travel distance in meters (fractional values are rounded up).

    Returns:
        The fare as an integer number of yuan.
    """
    meters = math.ceil(_validate_distance(distance))
    if meters >= EXTENDED_TIER_START_M:
        extra_steps = (meters - EXTENDED_TIER_START_M) // EXTENDED_TIER_STEP_M
        return EXTENDED_TIER_BASE_FARE + int(extra_steps)
    fare = FARE_TIER_BOUNDARIES_M[0][1]
    for lower_bound, tier_fare in FARE_TIER_BOUNDARIES_M:
        if meters >= lower_bound:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("Transfer count must be a non-negative integer")
    riding_minutes = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(riding_minutes + transfer_minutes, 2)
