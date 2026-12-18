"""Beijing Subway fare calculation and travel-time estimation."""

import math

# Distance tiers in kilometers (inclusive upper bound) and corresponding fares in yuan.
# The first tier covers 0-6 km, so a zero-distance query falls into the base tier.
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0

# Decimal places kept before ceiling, to remove floating-point noise on boundaries.
_KM_PRECISION = 9


def Sum_money(distance):
    """Compute the subway fare for a trip.

    Args:
        distance: travelled distance in meters.

    Returns:
        Fare in yuan (int). Fractional kilometers are rounded up, tier upper
        bounds are inclusive, and a distance of 0 is charged the base fare.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance != distance or distance < 0:
        raise ValueError("distance must be a non-negative number")

    km = math.ceil(round(distance / 1000.0, _KM_PRECISION))
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    base_fare = FARE_TIERS[-1][1]
    extra_steps = math.ceil((km - FARE_TIERS[-1][0]) / EXTENSION_STEP_KM)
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
