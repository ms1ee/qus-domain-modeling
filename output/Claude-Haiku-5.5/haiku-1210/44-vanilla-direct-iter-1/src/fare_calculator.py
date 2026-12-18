"""Beijing Subway fare calculation and travel time estimation.

Fare tiers (distance in meters, left-closed right-open intervals):
    [0, 6000)          3 yuan
    [6000, 12000)      4 yuan
    [12000, 22000)     5 yuan
    [22000, 32000)     6 yuan
    [32000, 52000)     7 yuan
    then +1 yuan for every additional 20 km:
    [52000, 72000)     8 yuan, [72000, 92000) 9 yuan, ...
Fractional distances are rounded up (ceiling) to the next whole meter.
"""

import math

# (lower bound in meters, fare in yuan) for the basic and progressive tiers.
FARE_TIERS = (
    (0, 3),
    (6000, 4),
    (12000, 5),
    (22000, 6),
)

EXTENDED_TIER_START = 32000   # meters
EXTENDED_TIER_FARE = 7        # yuan for [32000, 52000)
EXTENDED_TIER_STEP = 20000    # meters per additional yuan

# Travel time model.
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: travelled distance in meters (int or float).

    Returns:
        int: fare in yuan.

    Raises:
        TypeError: if distance is not a real number.
        ValueError: if distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance cannot be negative")

    meters = math.ceil(distance)

    if meters >= EXTENDED_TIER_START:
        return EXTENDED_TIER_FARE + (meters - EXTENDED_TIER_START) // EXTENDED_TIER_STEP

    fare = FARE_TIERS[0][1]
    for lower_bound, price in FARE_TIERS:
        if meters >= lower_bound:
            fare = price
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers on the route.

    Returns:
        float: estimated time in minutes (about 1.5 min/km plus 5 min/transfer).

    Raises:
        TypeError / ValueError: for invalid arguments.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer_count cannot be negative")
    return (distance / 1000.0) * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
