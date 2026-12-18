"""Fare and travel-time calculation for the Beijing Subway.

Fare tiers (distance in meters, intervals are left-open/right-closed or
left-closed as required by the boundary rules of the PRD):

* distance <= 6 km               -> 3 yuan
* 6 km < distance <= 12 km       -> 4 yuan   (12 km itself -> 4 yuan)
* 12 km < distance < 22 km       -> 5 yuan
* 22 km <= distance <= 32 km     -> 6 yuan   (22 km -> 6 yuan, 32 km -> 6 yuan)
* distance > 32 km               -> 6 yuan + 1 yuan per started 20 km
                                    (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)
"""

import math

BASE_FARE = 3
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

    Fractional distances are handled by ceiling rounding in the extended tier.
    """
    _validate_distance(distance)
    if distance <= 6000:
        return 3
    if distance <= 12000:
        return 4
    if distance < 22000:
        return 5
    if distance <= 32000:
        return 6
    return 6 + math.ceil((distance - 32000) / EXTENSION_STEP_M)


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
