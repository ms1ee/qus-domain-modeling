"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (distances in meters, tiers are lower-inclusive):
    [0, 6000)          : 3 yuan
    [6000, 12000)      : 4 yuan
    [12000, 22000)     : 5 yuan
    [22000, 32000)     : 6 yuan
    [32000, ...)       : 7 yuan at 32 km, plus 1 yuan at every further
                         20 km step (52 km, 72 km, ...)

Fractional distances are handled by comparing the exact distance against the
tier boundaries, so any distance at or above a boundary is charged the higher
tier.
"""

# (lower bound in meters inclusive, fare in yuan), in ascending order.
FARE_TIERS = [(0, 3), (6000, 4), (12000, 5), (22000, 6)]
EXTENSION_BASE_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_BASE_FARE = 7

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance):
    """Return the fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative.
    """
    _validate_distance(distance)
    if distance >= EXTENSION_BASE_M:
        steps = int((distance - EXTENSION_BASE_M) // EXTENSION_STEP_M)
        return EXTENSION_BASE_FARE + steps
    fare = FARE_TIERS[0][1]
    for lower, tier_fare in FARE_TIERS:
        if distance >= lower:
            fare = tier_fare
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate is the in-vehicle time at an average speed of 35 km/h plus a
    fixed allowance of 4 minutes for every transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the trip.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    in_vehicle = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_time = transfer_count * TRANSFER_TIME_MIN
    return round(in_vehicle + transfer_time, 2)
