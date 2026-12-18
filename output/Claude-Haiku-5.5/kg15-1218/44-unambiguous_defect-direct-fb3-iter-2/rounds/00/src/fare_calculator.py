"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance in meters, fractional meters rounded up):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km
"""

import math

# (upper bound in meters, fare in yuan). A distance strictly below the bound
# falls into that tier, so exact boundaries enter the next tier.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_TIER_START_M = 32000
EXTENDED_TIER_FARE = 7
EXTENDED_STEP_M = 20000

# Travel model parameters used for time estimation.
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 3.0
TRANSFER_MINUTES = 5.0


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (int or float).

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is negative, NaN, or infinite.
        TypeError: If the distance is not numeric.
    """
    if isinstance(distance, bool):
        raise TypeError("distance must be numeric, not bool")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(value)  # round fractional meters up

    for upper_bound, fare in FARE_TIERS:
        if meters < upper_bound:
            return fare

    extra_steps = (meters - EXTENDED_TIER_START_M) // EXTENDED_STEP_M
    return EXTENDED_TIER_FARE + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    The estimate combines in-vehicle time at an average speed, a fixed
    boarding allowance, and a fixed time penalty per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")

    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + BOARDING_MINUTES + transfer_count * TRANSFER_MINUTES
    return round(total, 2)
