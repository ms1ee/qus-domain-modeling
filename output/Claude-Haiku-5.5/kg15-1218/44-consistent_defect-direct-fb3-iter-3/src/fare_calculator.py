"""Fare calculation according to the Beijing Subway fare structure.

Tiers (distance in meters, left-closed / right-open intervals, so a boundary
value is charged at the next higher tier):
    0 - 6 km       : 3 yuan        (0 <= d < 6000)
    6 - 12 km      : 4 yuan        (6000 <= d < 12000)
    12 - 22 km     : 5 yuan        (12000 <= d < 22000)
    22 - 32 km     : 6 yuan        (22000 <= d < 32000)
    over 32 km     : 7 yuan for 32000 <= d < 52000, 8 yuan for 52000 <= d < 72000, ...
                     i.e. 6 yuan + 1 yuan for every 20 km (or part) beyond 32 km.

Fractional meters are rounded up (ceiling) before the lookup.
"""

import math

# (exclusive upper bound in meters, fare in yuan) for distances below 32 km.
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

    for upper, fare in FARE_TIERS:
        if meters < upper:
            return fare

    # Left-closed, right-open extended tiers: 32000 <= d < 52000 -> 7,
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
