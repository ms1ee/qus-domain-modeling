"""Fare and travel time calculation for Beijing Subway trips.

Fare structure (distances in meters):
    0 - 6 km        : 3 yuan
    6 - 12 km       : 4 yuan
    12 - 22 km      : 5 yuan
    22 - 32 km      : 6 yuan
    32 km and above : 7 yuan, plus 1 yuan for every further 20 km

Fractional meters are rounded up before the tier lookup, so the lower bound
of each tier is included in the higher tier (6000 m costs 4 yuan).
"""

import math


# (upper bound in meters, fare in yuan) for the basic and progressive tiers.
BASE_FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_BASE_FARE = 7

AVERAGE_SPEED_KMH = 35.0   # average in-service speed including stops
BOARDING_MINUTES = 2.0     # time to enter the system and board
TRANSFER_MINUTES = 4.0     # walking and waiting time per transfer


def _validate_distance(distance):
    """Return the distance as a float after validating it.

    Raises:
        ValueError: if the value is not a finite, non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError(f"distance must be a number, got {distance!r}")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance cannot be negative")
    return value


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travel distance.

    Args:
        distance: travel distance in meters.

    Returns:
        Fare in yuan as an integer.

    Raises:
        ValueError: if the distance is invalid.
    """
    meters = math.ceil(_validate_distance(distance))
    for upper_bound, fare in BASE_FARE_TIERS:
        if meters < upper_bound:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate the trip duration in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        ValueError: for an invalid distance or transfer count.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise ValueError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")
    speed_m_per_min = AVERAGE_SPEED_KMH * 1000.0 / 60.0
    minutes = (
        meters / speed_m_per_min
        + BOARDING_MINUTES
        + transfer_count * TRANSFER_MINUTES
    )
    return round(minutes, 1)
