"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distances rounded up to whole kilometers, tiers are
half-open intervals [lower, upper)):
    0 - 6 km    : 3 yuan
    6 - 12 km   : 4 yuan
    12 - 22 km  : 5 yuan
    22 - 32 km  : 6 yuan
    > 32 km     : 6 yuan plus 1 yuan for every started 20 km beyond 32 km
"""

import math


# (exclusive upper bound in whole kilometers, fare in yuan)
BASE_FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENDED_STEP_KM = 20
EXTENDED_STEP_YUAN = 1

METERS_PER_KM = 1000.0
# Tolerance used when rounding up, so floating point noise such as
# 6000.0000000001 m does not move a trip into the next fare tier.
ROUNDING_TOLERANCE_KM = 1e-9
AVERAGE_SPEED_KMH = 35.0      # average operating speed used for time estimation
TRANSFER_TIME_MINUTES = 5.0   # average walking/waiting time per transfer


def _validate_distance(distance):
    """Validate a distance in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance cannot be negative")
    return float(distance)


def round_up_kilometers(distance):
    """Round a distance in meters up to whole kilometers (ceiling rounding)."""
    meters = _validate_distance(distance)
    km = meters / METERS_PER_KM
    return math.ceil(km - ROUNDING_TOLERANCE_KM)


def Sum_money(distance):
    """Return the fare in yuan (int) for a travelled distance given in meters."""
    km = round_up_kilometers(distance)
    for upper_km, fare in BASE_FARE_TIERS:
        if km < upper_km:
            return fare
    last_upper_km, last_fare = BASE_FARE_TIERS[-1]
    extra_km = km - last_upper_km
    if extra_km <= 0:
        return last_fare
    steps = math.ceil(extra_km / EXTENDED_STEP_KM)
    return last_fare + steps * EXTENDED_STEP_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes (float) for a distance in meters
    and a number of transfers."""
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise ValueError("Transfer count must be an integer")
    if transfer_count < 0:
        raise ValueError("Transfer count cannot be negative")
    travel_minutes = (meters / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return round(travel_minutes + transfer_count * TRANSFER_TIME_MINUTES, 2)
