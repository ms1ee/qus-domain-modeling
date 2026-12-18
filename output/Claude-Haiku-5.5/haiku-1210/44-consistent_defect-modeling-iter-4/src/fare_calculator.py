"""Fare calculation and travel-time estimation for the Beijing Subway.

Fare structure (distances in meters, applied after rounding the distance up
to the next whole meter):

    up to 6 km           : 3 yuan
    6 km  .. 12 km       : 4 yuan
    12 km .. 22 km       : 5 yuan
    22 km .. 32 km       : 6 yuan
    over 32 km           : 7 yuan, +1 yuan for every further 20 km
                           (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary values follow the explicit examples of the PRD:
6 km -> 3 yuan, 12 km -> 4 yuan, 22 km -> 6 yuan, 32 km -> 6 yuan.
"""

import math

MINUTES_PER_KM = 1.5        # estimated travel time per kilometer
MINUTES_PER_TRANSFER = 5.0  # estimated time spent per transfer

_EXTENSION_STEP_M = 20000
_EXTENSION_START_M = 32000


def _validate_distance(distance):
    """Return ``distance`` as a finite, non-negative float or raise."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must not be negative")
    return value


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters."""
    meters = math.ceil(_validate_distance(distance))  # ceiling rounding of fractional meters
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= 32000:
        return 6
    # Extended tier: +1 yuan every 20 km beyond 32 km.
    extra_steps = math.ceil((meters - _EXTENSION_START_M) / _EXTENSION_STEP_M) - 1
    return 7 + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes from distance (meters) and transfer count."""
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an int")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
