"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distance in meters):
    0 - 6 km      : 3 yuan   (basic tier)
    6 - 12 km     : 4 yuan   (progressive tier)
    12 - 22 km    : 5 yuan   (progressive tier)
    22 - 32 km    : 6 yuan   (progressive tier)
    over 32 km    : 7 yuan, plus 1 yuan for every further 20 km (extended tier)

Boundaries belong to the higher tier, e.g. 6000 m costs 4 yuan. Fractional
distances are rounded up to the next whole meter before the lookup.
"""

import math
from bisect import bisect_right

# (lower bound in meters, fare in yuan), sorted ascending.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
    (32000, 7),
)
EXTENDED_TIER_START_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_STEP_FARE = 1

_TIER_STARTS = tuple(start for start, _ in FARE_TIERS)

# Travel time model parameters.
AVERAGE_SPEED_KMH = 35.0
BOARDING_TIME_MIN = 3.0
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance):
    """Validate a distance value in meters and return it."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return distance


def Sum_money(distance):
    """Return the subway fare in yuan for ``distance`` meters."""
    value = _validate_distance(distance)
    metres = math.ceil(value)
    if metres < EXTENDED_TIER_START_M:
        index = bisect_right(_TIER_STARTS, metres) - 1
        return FARE_TIERS[index][1]
    base_fare = FARE_TIERS[-1][1]
    steps = (metres - EXTENDED_TIER_START_M) // EXTENDED_STEP_M
    return base_fare + steps * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Estimate = boarding allowance + in-vehicle time at an average speed
    + a fixed penalty per transfer.
    """
    value = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    in_vehicle = (value / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + in_vehicle + transfer_count * TRANSFER_TIME_MIN
    return round(total, 1)
