"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distance in meters):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km
Boundary values enter the next tier (6000 m -> 4 yuan, 12000 m -> 5 yuan,
22000 m -> 6 yuan, 32000 m -> 7 yuan). Fractional meters are truncated
(floored) so that a distance strictly below a tier boundary stays in the
lower tier.
"""

import math

# (exclusive upper bound in meters, fare in yuan) for the basic/progressive tiers.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_METERS = 32000
EXTENDED_START_FARE = 7
EXTENDED_STEP_METERS = 20000
EXTENDED_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0      # average operating speed of the network
BOARDING_MINUTES = 3.0        # fixed time to enter the platform and board
TRANSFER_MINUTES = 5.0        # time spent per transfer


def _is_number(value) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float))


def Sum_money(distance) -> int:
    """Calculate the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters (int or float; fractions are
            truncated to whole meters).

    Returns:
        The fare in yuan as an integer.

    Raises:
        TypeError: If ``distance`` is not a number.
        ValueError: If ``distance`` is negative or NaN.
    """
    if not _is_number(distance):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance):
        raise ValueError("distance must not be NaN")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.floor(distance)
    for upper_bound, fare in FARE_TIERS:
        if meters < upper_bound:
            return fare
    # Extended tier: starts at 7 yuan at 32 km and grows by 1 yuan per 20 km.
    steps = (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_START_FARE + steps * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route (integer-valued).

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        TypeError: If the arguments are not numbers.
        ValueError: If the distance or transfer count is negative or the
            transfer count is not a whole number.
    """
    if not _is_number(distance):
        raise TypeError("distance must be a number of meters")
    if not _is_number(transfer_count) or transfer_count != int(transfer_count):
        raise TypeError("transfer_count must be an integer")
    transfer_count = int(transfer_count)
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer_count must be non-negative")

    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_MINUTES + riding_minutes + transfer_count * TRANSFER_MINUTES
    return round(total, 1)
