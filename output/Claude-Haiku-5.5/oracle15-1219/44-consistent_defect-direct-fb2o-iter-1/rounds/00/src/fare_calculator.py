"""Beijing Subway fare calculation.

Fare structure (distances in meters):
  * 0 - 6 km           : 3 yuan
  * 6 km - 12 km       : 4 yuan
  * 12 km - 22 km      : 5 yuan
  * 22 km - 32 km      : 6 yuan
  * over 32 km         : 6 yuan plus 1 yuan for every further 20 km
                         (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary values follow the rules stated in the product requirements:
6 km -> 3 yuan, 12 km -> 4 yuan, 22 km -> 6 yuan and 32 km -> 6 yuan.
Fractional distances beyond 32 km are rounded up to the next 20 km step.
"""

import math

# Exact boundary distances (meters) with their prescribed fare.
BOUNDARY_FARES = {
    6000: 3,
    12000: 4,
    22000: 6,
    32000: 6,
}

EXTENDED_THRESHOLD_M = 32000
EXTENDED_STEP_M = 20000
ESTIMATED_MINUTES_PER_KM = 1.5
ESTIMATED_MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Trip distance in meters (int or float, non-negative).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If ``distance`` is not a number.
        ValueError: If ``distance`` is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    if distance in BOUNDARY_FARES:
        return BOUNDARY_FARES[distance]
    if distance < 6000:
        return 3
    if distance < 12000:
        return 4
    if distance < 22000:
        return 5
    if distance < EXTENDED_THRESHOLD_M:
        return 6
    # Extended tier: ceiling rounding of every started 20 km block.
    extra_blocks = math.ceil((distance - EXTENDED_THRESHOLD_M) / EXTENDED_STEP_M)
    return 6 + int(extra_blocks)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.

    Args:
        distance: Trip distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated travel time in minutes.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * ESTIMATED_MINUTES_PER_KM + (
        transfer_count * ESTIMATED_MINUTES_PER_TRANSFER
    )
