"""Fare and travel-time calculation for the Beijing Subway.

Fare tiers follow the PRD boundary rule: a boundary value belongs to the next
higher tier (left-closed, right-open intervals). Distance is in meters and
fractional distances are rounded up to the next whole meter.

* [0, 6000)                 -> 3 yuan
* [6000, 12000)             -> 4 yuan
* [12000, 22000)            -> 5 yuan
* [22000, 32000]            -> 6 yuan   (32 km is still in the 22-32 km tier)
* (32000, ...)              -> 7 yuan for (32 km, 52 km), then 1 more yuan
                               for every started 20 km (52-72 km: 8 yuan, ...)
"""

import math

EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000   # one extra yuan per 20 km beyond 32 km
AVERAGE_MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")


def Sum_money(distance) -> int:
    """Return the subway fare (in yuan) for a travel distance given in meters.

    Fractional distances are rounded up to the next whole meter first.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= EXTENSION_START_M:
        return 6
    # Above 32 km: 7 yuan for (32 km, 52 km), then +1 yuan per 20 km boundary crossed.
    return 6 + (meters - EXTENSION_START_M - 1) // EXTENSION_STEP_M + 1


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line transfers.

    Returns:
        Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * AVERAGE_MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
