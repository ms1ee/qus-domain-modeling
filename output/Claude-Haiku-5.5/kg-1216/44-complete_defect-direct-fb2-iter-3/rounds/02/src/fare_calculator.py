"""Fare and travel-time calculation for Beijing Subway trips."""

import math

from errors import FareCalculationError

# Progressive tiers: (upper bound in km inclusive, fare in yuan).
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
FARE_TIERS = [(6, 3), (12, 4), (22, 5), (32, 6)]
LAST_TIER_UPPER_KM = FARE_TIERS[-1][0]
LAST_TIER_FARE = FARE_TIERS[-1][1]

# Beyond 32 km: +1 yuan for every full 20 km travelled past 32 km.
EXTENDED_STEP_KM = 20
EXTENDED_STEP_FARE = 1

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MIN = 4.0


def _ceil_km(distance):
    """Round a distance in meters up to a whole number of kilometers."""
    if isinstance(distance, int):
        return -(-distance // 1000)  # exact integer ceiling division
    return math.ceil(distance / 1000)


def Sum_money(distance):
    """Calculate the subway fare for a trip of the given length.

    The distance is rounded up to the next whole kilometre before the tier
    lookup, so any fractional part counts as a full kilometre. Beyond 32 km,
    the fare increases by 1 yuan for every complete 20 km past 32 km.

    Args:
        distance: Trip distance in meters (int or float).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        FareCalculationError: (a ValueError) If the distance is negative,
            NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, got {distance!r}")
    if isinstance(distance, float) and (math.isnan(distance) or math.isinf(distance)):
        raise FareCalculationError(f"distance must be a finite number, got {distance!r}")
    if distance < 0:
        raise FareCalculationError(f"distance must be non-negative, got {distance!r}")

    km = _ceil_km(distance)
    for upper, fare in FARE_TIERS:
        if km <= upper:
            return fare
    extra_km = km - LAST_TIER_UPPER_KM
    return LAST_TIER_FARE + (extra_km // EXTENDED_STEP_KM) * EXTENDED_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Trip distance in meters.
        transfer_count: Number of line changes on the trip.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise FareCalculationError(f"distance must be a non-negative number of meters, got {distance!r}")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError(f"transfer_count must be a non-negative integer, got {transfer_count!r}")
    travel_min = distance / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    transfer_min = transfer_count * TRANSFER_TIME_MIN
    return round(travel_min + transfer_min, 2)
