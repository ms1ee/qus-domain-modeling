"""Fare and travel time calculation for the Beijing Subway.

Fare structure (distance rounded up to whole kilometers; every band is a
half-open interval [lower, upper) in kilometers):
    [0, 6)     : 3 yuan
    [6, 12)    : 4 yuan
    [12, 22)   : 5 yuan
    [22, 32)   : 6 yuan
    [32, 52)   : 7 yuan   (over 32 km: +1 yuan for every 20 km band)
    [52, 72)   : 8 yuan
    ...
"""

import math


# Lower bounds (km, inclusive) and fares of the base bands.
BASE_FARE_BANDS = (
    (0, 3),
    (6, 4),
    (12, 5),
    (22, 6),
)
EXTENDED_START_KM = 32
EXTENDED_BASE_FARE = 6
EXTENDED_STEP_KM = 20
EXTENDED_STEP_YUAN = 1

METERS_PER_KM = 1000.0
# Tolerance used when rounding up, so floating point noise such as
# 6000.0000000001 m does not move a trip into the next fare band.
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
    if km >= EXTENDED_START_KM:
        steps = (km - EXTENDED_START_KM) // EXTENDED_STEP_KM
        return EXTENDED_BASE_FARE + EXTENDED_STEP_YUAN + steps * EXTENDED_STEP_YUAN
    fare = BASE_FARE_BANDS[0][1]
    for lower_km, band_fare in BASE_FARE_BANDS:
        if km >= lower_km:
            fare = band_fare
    return fare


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
