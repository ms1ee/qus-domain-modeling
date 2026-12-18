"""Beijing Subway fare calculation and travel-time estimation."""

import math

# Distance tiers in kilometers (inclusive upper bound) and corresponding fares in yuan.
FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 5.0

# Digits used to remove floating-point noise before ceiling (e.g. 6000.0000000001 m).
_KM_PRECISION = 9


def _ceil_km(distance):
    """Convert meters to kilometers and round up, ignoring float noise."""
    km = distance / 1000.0
    return math.ceil(round(km, _KM_PRECISION))


def Sum_money(distance):
    """Compute the subway fare for a trip.

    Args:
        distance: travelled distance in meters.

    Returns:
        Fare in yuan (int). Fractional kilometers are rounded up.
        A distance of 0 falls into the base (0-6 km) tier and returns 3 yuan.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance != distance or distance < 0:
        raise ValueError("distance must be a non-negative number")

    km = _ceil_km(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare

    base_fare = FARE_TIERS[-1][1]
    extra_steps = math.ceil(round((km - FARE_TIERS[-1][0]) / EXTENSION_STEP_KM, _KM_PRECISION))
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
