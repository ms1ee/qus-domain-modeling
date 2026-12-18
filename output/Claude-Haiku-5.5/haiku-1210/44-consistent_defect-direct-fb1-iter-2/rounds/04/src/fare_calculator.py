"""Fare and travel-time calculation for the Beijing Subway.

Distances are given in meters. Fractional distances are rounded UP to whole
kilometres (ceiling rounding) before the fare is determined.

Fare structure (in whole kilometres ``km``):
    km <= 6            3 yuan
    6 < km <= 12       4 yuan
    12 < km <= 22      5 yuan
    22 < km <= 32      6 yuan
    km > 32            6 yuan plus 1 yuan per further 20 km
                       (32 < km <= 52: 7 yuan, 52 < km <= 72: 8 yuan, ...)

Boundary values explicitly specified by the PRD are fixed by
``BOUNDARY_FARES_KM`` (6 km -> 3, 12 km -> 4, 22 km -> 6, 32 km -> 6).
"""

import math

# Right-closed tier table on whole kilometres: (upper bound km, fare yuan).
FARE_TIERS_KM = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
# Explicit boundary values from the PRD (whole kilometres).
BOUNDARY_FARES_KM = {
    6: 3,
    12: 4,
    22: 6,
    32: 6,
}
EXTENDED_START_KM = 32
EXTENDED_STEP_KM = 20
EXTENDED_BASE_FARE = 6

# Travel-time model constants.
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (fractional kilometres are
            rounded up to the next whole kilometre).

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

    km = math.ceil(distance / 1000)

    if km in BOUNDARY_FARES_KM:
        return BOUNDARY_FARES_KM[km]

    if km > EXTENDED_START_KM:
        extra_steps = math.ceil((km - EXTENDED_START_KM) / EXTENDED_STEP_KM)
        return EXTENDED_BASE_FARE + extra_steps

    for upper_km, fare in FARE_TIERS_KM:
        if km <= upper_km:
            return fare
    return EXTENDED_BASE_FARE  # unreachable, kept for safety


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min/km plus 5 min per transfer).
    """
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
