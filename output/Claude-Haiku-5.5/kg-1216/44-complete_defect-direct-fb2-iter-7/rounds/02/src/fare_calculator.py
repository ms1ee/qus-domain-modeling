"""Fare and travel time calculation for Beijing Subway trips.

Fare structure:
    0-6 km:        3 yuan
    6-12 km:       4 yuan
    12-22 km:      5 yuan
    22-32 km:      6 yuan
    above 32 km:   7 yuan for the first 20 km block past 32 km, then
                   +1 yuan for every further 20 km block (or part thereof)

Distances are rounded up to whole kilometres before the tier is chosen, so
any fraction of a kilometre counts as a full kilometre.
"""

import math

METERS_PER_KM = 1000

# (upper bound in km inclusive, fare in yuan). Ordered by distance.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
LAST_TIER_UPPER_KM = FARE_TIERS[-1][0]
LAST_TIER_FARE = FARE_TIERS[-1][1]
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

# Parameters for the travel time estimate.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 4.0


def _validate_distance(distance):
    """Validate a distance in meters and return it unchanged."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return distance


def ceil_kilometers(distance):
    """Return the distance in meters rounded up to whole kilometres."""
    return math.ceil(_validate_distance(distance) / METERS_PER_KM)


def Sum_money(distance):
    """Calculate the subway fare in yuan for a trip of ``distance`` meters.

    Args:
        distance: trip distance in meters (non-negative).

    Returns:
        Fare as an integer number of yuan.

    Raises:
        TypeError: if distance is not numeric.
        ValueError: if distance is negative, NaN or infinite.
    """
    km = ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    # Beyond 32 km: the first 20 km block past 32 km adds one yuan, and every
    # further block of 20 km (or part thereof) adds one more yuan.
    extra_km = km - LAST_TIER_UPPER_KM
    extra_steps = extra_km // EXTENSION_STEP_KM + 1
    return LAST_TIER_FARE + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: trip distance in meters.
        transfer_count: number of line transfers on the trip.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.

    Raises:
        ValueError: if the transfer count is negative or distance is invalid.
    """
    _validate_distance(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    total = travel_minutes + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
