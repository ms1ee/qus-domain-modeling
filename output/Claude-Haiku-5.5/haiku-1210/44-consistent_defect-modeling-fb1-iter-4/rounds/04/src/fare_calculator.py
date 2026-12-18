"""Beijing Subway fare calculation.

Fare table (distance in meters, boundaries follow the PRD examples):
    0 - 6 km        : 3 yuan   (6 km itself -> 3 yuan)
    6 - 12 km       : 4 yuan   (12 km itself -> 4 yuan)
    12 - 22 km      : 5 yuan   (22 km itself enters the next tier)
    22 - 32 km      : 6 yuan   (32 km itself -> 6 yuan)
    over 32 km      : 7 yuan for (32 km, 52 km), 8 yuan for [52 km, 72 km),
                      and +1 yuan for every further 20 km (left-closed tiers)
Fractional meters are rounded up before the tier lookup.
"""

import math

BASIC_TIER_LIMIT_M = 6000
PROGRESSIVE_TIER_1_LIMIT_M = 12000
PROGRESSIVE_TIER_2_LIMIT_M = 22000
PROGRESSIVE_TIER_3_LIMIT_M = 32000
EXTENDED_STEP_M = 20000


def Sum_money(distance: float) -> int:
    """Return the fare in yuan for a distance given in meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")

    meters = math.ceil(distance)  # ceiling rounding of fractional meters
    if meters <= BASIC_TIER_LIMIT_M:
        return 3
    if meters <= PROGRESSIVE_TIER_1_LIMIT_M:
        return 4
    if meters < PROGRESSIVE_TIER_2_LIMIT_M:
        return 5
    if meters <= PROGRESSIVE_TIER_3_LIMIT_M:
        return 6
    # Extended tier (left-closed): 7 yuan for (32 km, 52 km), 8 yuan for [52 km, 72 km), ...
    steps = (meters - PROGRESSIVE_TIER_3_LIMIT_M) // EXTENDED_STEP_M
    return 7 + int(steps)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimated travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.
    ``distance`` is in meters.
    """
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * 1.5 + transfer_count * 5.0
