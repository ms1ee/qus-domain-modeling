"""Fare and travel-time calculation for the Beijing Subway.

Fare structure (distances in meters, left-closed intervals):
    [0, 6000)          3 yuan
    [6000, 12000)      4 yuan
    [12000, 22000)     5 yuan
    [22000, 32000)     6 yuan
    (32000, ...)       6 yuan plus 1 yuan per further 20 km
                       (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary values explicitly specified by the PRD are fixed by
``BOUNDARY_FARES`` and take precedence over the interval rule.
Fractional meters are rounded up before the fare is determined.
"""

import math

BASE_FARE = 3
# (inclusive lower bound in meters, fare in yuan) for the first tiers.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)
# Explicit boundary values from the PRD.
BOUNDARY_FARES = {
    6000: 3,
    12000: 4,
    22000: 6,
    32000: 6,
}
EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_BASE_FARE = 6

# Travel-time model constants.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a real number.
        ValueError: If distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")

    meters = math.ceil(distance)

    if meters in BOUNDARY_FARES:
        return BOUNDARY_FARES[meters]

    if meters > EXTENDED_START_M:
        extra_steps = (meters - EXTENDED_START_M) // EXTENDED_STEP_M
        return EXTENDED_BASE_FARE + extra_steps + 1

    fare = BASE_FARE
    for lower_bound, tier_fare in FARE_TIERS:
        if meters >= lower_bound:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).
    """
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
