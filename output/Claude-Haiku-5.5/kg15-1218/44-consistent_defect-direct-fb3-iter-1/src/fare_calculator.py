"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in meters, rounded up to whole meters). Boundary values
follow the PRD's left-closed, right-open rule, so a boundary value enters the
next higher tier:
    [0, 6000)          -> 3 yuan
    [6000, 12000)      -> 4 yuan
    [12000, 22000)     -> 5 yuan
    [22000, 32000)     -> 6 yuan
    [32000, 52000)     -> 7 yuan   (extended tier, +1 yuan per 20 km)
    [52000, 72000)     -> 8 yuan
    ...
"""

import math

BASIC_TIERS = [
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
]

EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_START_FARE = 7

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance given in meters.

    The distance is rounded up to a whole meter before the tier is chosen.
    Raises ValueError for negative or non-numeric distances.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("Distance must be a non-negative number of meters")

    meters = math.ceil(distance)
    for upper, fare in BASIC_TIERS:
        if meters < upper:
            return fare
    steps = (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_START_FARE + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.
    distance is in meters.
    """
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
