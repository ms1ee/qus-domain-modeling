"""
Fare calculation and travel time estimation for the Beijing Subway.

Fare structure (distance in meters):
    0 – 6 km          : 3 yuan   (boundary 6 km included)
    6 – 12 km         : 4 yuan   (boundary 12 km included)
    12 – 22 km        : 5 yuan
    22 – 32 km        : 6 yuan
    over 32 km        : 6 yuan + 1 yuan for every further 20 km (fractions round up)

Boundary values listed explicitly in the requirements (22 km -> 6 yuan) are
handled by ``BOUNDARY_OVERRIDES``.
"""

import math

# (upper bound in meters, inclusive, price in yuan), sorted ascending.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)

# Exact boundary distances (meters) whose fare is defined explicitly.
BOUNDARY_OVERRIDES = {
    22000: 6,  # 22 km is charged as entering the 22-32 km tier
}

EXTENDED_START_M = 32000
EXTENDED_BASE_PRICE = 6
EXTENDED_STEP_M = 20000  # one extra yuan per 20 km beyond 32 km


def Sum_money(distance):
    """
    Calculate the fare for a trip.

    Args:
        distance: Travel distance in meters (int or float). Fractional
                  distances beyond 32 km are rounded up to the next step.

    Returns:
        int: Fare in yuan.

    Raises:
        ValueError: If the distance is negative or not a finite number.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must not be negative")

    if distance in BOUNDARY_OVERRIDES:
        return BOUNDARY_OVERRIDES[distance]

    for upper_bound, price in FARE_TIERS:
        if distance <= upper_bound:
            return price

    extra = distance - EXTENDED_START_M
    steps = math.ceil(extra / EXTENDED_STEP_M)
    return EXTENDED_BASE_PRICE + steps


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate the travel time of a route.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated time in minutes (1.5 min per km + 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    return distance / 1000.0 * 1.5 + transfer_count * 5.0
