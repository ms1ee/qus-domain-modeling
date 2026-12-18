"""Beijing Subway fare calculation.

Fare tiers (left-closed, right-open intervals, distances in meters):
    [0, 6000)          -> 3 yuan
    [6000, 12000)      -> 4 yuan
    [12000, 22000)     -> 5 yuan
    [22000, 32000)     -> 6 yuan
    [32000, ...)       -> 7 yuan, plus 1 yuan for every further 20 km
"""

import math

BASE_FARE = 3
BOUNDARY_TIERS = (
    (6000, 4),
    (12000, 5),
    (22000, 6),
    (32000, 7),
)
EXTENDED_STEP_METERS = 20000


def Sum_money(distance):
    """Return the fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters. Fractional distances are
            rounded up (ceiling) to whole meters before the tier lookup.

    Returns:
        int: The fare in yuan.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("distance must be a number of meters")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError("distance must be a finite non-negative number")

    meters = math.ceil(distance)
    if meters < BOUNDARY_TIERS[0][0]:
        return BASE_FARE
    if meters < BOUNDARY_TIERS[1][0]:
        return BOUNDARY_TIERS[0][1]
    if meters < BOUNDARY_TIERS[2][0]:
        return BOUNDARY_TIERS[1][1]
    if meters < BOUNDARY_TIERS[3][0]:
        return BOUNDARY_TIERS[2][1]
    # Extended tier: 7 yuan from 32 km, +1 yuan per 20 km thereafter.
    base_fare = BOUNDARY_TIERS[3][1]
    return base_fare + (meters - BOUNDARY_TIERS[3][0]) // EXTENDED_STEP_METERS


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometre plus about 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated travel time in minutes, rounded to one decimal place.
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer count must be non-negative")
    minutes = (distance / 1000.0) * 1.5 + transfer_count * 5.0
    return round(minutes, 1)
