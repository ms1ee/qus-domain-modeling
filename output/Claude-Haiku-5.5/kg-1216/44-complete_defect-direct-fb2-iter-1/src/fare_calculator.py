"""Beijing Subway fare and travel time calculations.

Input validation follows Python conventions: a value of the wrong type raises
TypeError, while a value of the right type but outside the valid range raises
ValueError.
"""

import math

METERS_PER_KM = 1000

# Progressive tiers: (upper bound in km inclusive, fare in yuan).
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
BASE_FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_THRESHOLD_KM = 32      # beyond this distance the extended rule applies
EXTENSION_STEP_KM = 20           # every started 20 km beyond the threshold...
EXTENSION_STEP_FARE = 1          # ...adds 1 yuan

AVERAGE_SPEED_KMH = 35.0         # average in-train speed used for time estimates
TRANSFER_TIME_MIN = 3.0          # average walking time per transfer, in minutes


def _validate_distance(distance):
    """Validate a distance in meters and return it as float.

    Raises:
        TypeError: If distance is not a real number.
        ValueError: If distance is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return float(distance)


def billable_kilometers(distance):
    """Convert meters to billable kilometers, rounding fractional km up.

    Args:
        distance: Distance in meters.

    Returns:
        int: Ceiling of the distance in kilometers.
    """
    meters = _validate_distance(distance)
    return int(math.ceil(meters / METERS_PER_KM))


def Sum_money(distance):
    """Calculate the subway fare in yuan for a trip of the given distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative, NaN or infinite.
    """
    km = billable_kilometers(distance)
    for upper_km, fare in BASE_FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_km = km - EXTENSION_THRESHOLD_KM
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return BASE_FARE_TIERS[-1][1] + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        TypeError: If an argument has the wrong type.
        ValueError: If an argument is out of range.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    riding_minutes = (meters / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MIN
