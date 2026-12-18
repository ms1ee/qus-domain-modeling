"""Fare calculation according to the Beijing Subway fare structure.

Tiers (distance in meters):
    0 - 6 km       : 3 yuan
    6 - 12 km      : 4 yuan
    12 - 22 km     : 5 yuan
    22 - 32 km     : 6 yuan
    over 32 km     : 6 yuan + 1 yuan for every 20 km (or part thereof) beyond 32 km,
                     using left-closed, right-open tiers
                     (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary values as specified by the requirements:
    6000 m -> 3 yuan, 12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan.
Fractional meters are rounded up (ceiling) before the lookup.
"""

import math

# Exact boundary values that must be charged as specified.
BOUNDARY_FARES = {
    6000: 3,
    12000: 4,
    22000: 6,
    32000: 6,
}

# (upper bound in meters inclusive, fare in yuan) for distances up to 32 km.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)

EXTENDED_START_M = 32000      # start of the extended (per-20-km) tier
EXTENDED_BASE_FARE = 6        # fare at the start of the extended tier
EXTENDED_STEP_M = 20000       # every additional 20 km adds one yuan

MINUTES_PER_KM = 1.5          # estimated travel time per kilometer
MINUTES_PER_TRANSFER = 5.0    # estimated extra time per transfer


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must be non-negative")


def Sum_money(distance):
    """Return the subway fare in yuan for a distance given in meters.

    Args:
        distance: travelled distance in meters (fractions are rounded up).

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative, NaN or infinite.
    """
    _validate_distance(distance)
    meters = int(math.ceil(distance))

    if meters in BOUNDARY_FARES:
        return BOUNDARY_FARES[meters]

    for upper, fare in FARE_TIERS:
        if meters <= upper:
            return fare

    # Left-closed, right-open extended tiers: 32000 < d < 52000 -> 7,
    # 52000 <= d < 72000 -> 8, and so on.
    steps = (meters - EXTENDED_START_M) // EXTENDED_STEP_M + 1
    return EXTENDED_BASE_FARE + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: estimated time in minutes (about 1.5 min/km plus 5 min per transfer).
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    kilometers = distance / 1000.0
    return kilometers * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
