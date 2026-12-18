"""
Fare calculation for the Beijing Subway.

Fare structure:
  - 0-6 km:    3 yuan
  - 6-12 km:   4 yuan
  - 12-22 km:  5 yuan
  - 22-32 km:  6 yuan
  - over 32 km: 6 yuan plus 1 yuan for every further 20 km (or part thereof)

Distances are rounded up to the next whole kilometre before tier lookup.
"""

import math

# (upper bound in km, fare in yuan) for each base tier, inclusive upper bound.
BASE_FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Parameters for the travel time estimate.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance):
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance != distance or distance < 0:  # NaN or negative
        raise ValueError("distance must be a non-negative number")


def _ceil_km(distance_m):
    """Round a distance in meters up to whole kilometres."""
    return math.ceil(round(distance_m, 6) / 1000.0)


def Sum_money(distance):
    """
    Calculate the subway fare for a distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or NaN.
    """
    _validate_distance(distance)
    km = _ceil_km(distance)
    for upper_km, fare in BASE_FARE_TIERS:
        if km <= upper_km:
            return fare
    base_fare = BASE_FARE_TIERS[-1][1]
    extra_km = km - EXTENSION_START_KM
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return base_fare + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        TypeError / ValueError: On invalid inputs.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    travel = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfers = transfer_count * TRANSFER_TIME_MINUTES
    return round(travel + transfers, 2)
