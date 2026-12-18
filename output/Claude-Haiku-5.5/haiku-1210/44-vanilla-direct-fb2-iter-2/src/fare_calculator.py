"""Beijing Subway fare and travel time calculation.

Fare tiers (left-closed, right-open intervals, distances in meters after
ceiling rounding):
    [0, 6000)        3 yuan
    [6000, 12000)    4 yuan
    [12000, 22000)   5 yuan
    [22000, 32000)   6 yuan
    [32000, ...)     7 yuan, +1 yuan for every further 20 km
"""

import math

FARE_BREAKPOINTS = ((0, 3), (6000, 4), (12000, 5), (22000, 6))
EXTENDED_START_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _ceil_meters(distance):
    """Validate a distance in meters and round it up to a whole meter."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance cannot be negative")
    return math.ceil(distance)


def Sum_money(distance):
    """Return the fare in yuan for ``distance`` given in meters.

    Fractional distances are rounded up first, so 5999.2 m is charged as 6000 m
    and therefore falls into the 4-yuan tier.
    """
    meters = _ceil_meters(distance)
    if meters >= EXTENDED_START_M:
        return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M
    fare = FARE_BREAKPOINTS[0][1]
    for start, price in FARE_BREAKPOINTS:
        if meters >= start:
            fare = price
    return fare


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes from distance (meters) and transfer count.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.
    """
    meters = _ceil_meters(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    minutes = (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
    return round(minutes, 2)
