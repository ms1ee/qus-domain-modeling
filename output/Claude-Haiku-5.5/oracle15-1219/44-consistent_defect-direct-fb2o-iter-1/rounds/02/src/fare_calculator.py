"""Beijing Subway fare calculation.

Fare structure (distances in meters). Tiers use the left-closed, right-open
interval rule: a boundary value belongs to the next higher price tier.

  * [0, 6 km)        : 3 yuan
  * [6 km, 12 km)    : 4 yuan
  * [12 km, 22 km)   : 5 yuan
  * [22 km, 32 km)   : 6 yuan
  * [32 km, ...)     : extended tier, 7 yuan at 32 km, plus 1 yuan for every
                       further started 20 km block
                       (e.g. [32 km, 52 km): 7 yuan, [52 km, 72 km): 8 yuan)
"""

import math

# Lower bounds (meters, inclusive) and fares of the fixed fare tiers.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)

EXTENDED_THRESHOLD_M = 32000
EXTENDED_BASE_FARE = 7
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

    if distance >= EXTENDED_THRESHOLD_M:
        # Extended tier: one extra yuan for each started 20 km block beyond 32 km.
        blocks = math.floor((distance - EXTENDED_THRESHOLD_M) / EXTENDED_STEP_M)
        return EXTENDED_BASE_FARE + int(blocks)

    fare = FARE_TIERS[0][1]
    for lower_bound, tier_fare in FARE_TIERS:
        if distance >= lower_bound:
            fare = tier_fare
    return fare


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
