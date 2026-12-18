"""Beijing Subway fare calculation and travel-time estimation."""

import math

# Fare bands in meters: a distance d is charged the fare of the first band whose
# upper bound is strictly greater than d (i.e. each band starts at its lower bound).
#   0-6 km -> 3 yuan, 6-12 km -> 4 yuan, 12-22 km -> 5 yuan, 22-32 km -> 6 yuan
FARE_BANDS_M = ((6000, 3), (12000, 4), (22000, 5), (32000, 6))
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_FARE_STEP = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0


def Sum_money(distance):
    """Compute the subway fare for a trip.

    Args:
        distance: travelled distance in meters.

    Returns:
        Fare in yuan (int).
        - below 6 km: 3 yuan
        - 6 km up to (but not including) 12 km: 4 yuan
        - 12 km up to 22 km: 5 yuan
        - 22 km up to 32 km: 6 yuan
        - beyond 32 km: 6 yuan plus 1 yuan for every started 20 km
          (fractional meters are rounded up).

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance != distance or distance < 0:
        raise ValueError("distance must be a non-negative number")

    for upper_m, fare in FARE_BANDS_M:
        if distance < upper_m:
            return fare

    base_fare = FARE_BANDS_M[-1][1]
    extra_distance = distance - EXTENSION_START_M
    extra_steps = math.ceil(extra_distance / EXTENSION_STEP_M)
    return base_fare + extra_steps * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers on the trip.

    Returns:
        Estimated travel time in minutes (float, one decimal place).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer count must be non-negative")
    travel_min = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_min = transfer_count * TRANSFER_TIME_MIN
    return round(travel_min + transfer_min, 1)
