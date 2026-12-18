"""Fare calculation for the Beijing Subway.

Fare tiers (distance in meters):
    0 - 6 km      : 3 yuan   (boundary 6000 m -> 3 yuan)
    6 - 12 km     : 4 yuan   (boundary 12000 m -> 4 yuan)
    12 - 22 km    : 5 yuan   (boundary 22000 m -> 6 yuan, enters the next tier)
    22 - 32 km    : 6 yuan   (boundary 32000 m -> 6 yuan)
    over 32 km    : 7 yuan for 32-52 km, then +1 yuan per further 20 km
Fractional distances are rounded up (ceiling) to whole meters before lookup.
"""
import math


FARE_TIER_LIMITS_M = (6000, 12000, 22000, 32000)  # upper bounds of the fixed tiers
BASE_FARE = 3
EXTENSION_START_M = 32000
EXTENSION_STEP_M = 20000
EXTENSION_START_FARE = 7

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _to_meters(distance):
    """Validate a distance and round it up to whole meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if isinstance(distance, float) and (math.isnan(distance) or math.isinf(distance)):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")
    return int(math.ceil(distance))


def Sum_money(distance):
    """Return the fare in yuan (int) for a distance given in meters.

    Boundary values follow the rules listed in the module docstring, e.g.
    6000 m -> 3, 12000 m -> 4, 22000 m -> 6, 32000 m -> 6, 52000 m -> 7,
    52001 m -> 8.
    """
    meters = _to_meters(distance)
    if meters <= FARE_TIER_LIMITS_M[0]:
        return BASE_FARE
    if meters <= FARE_TIER_LIMITS_M[1]:
        return BASE_FARE + 1
    if meters < FARE_TIER_LIMITS_M[2]:
        return BASE_FARE + 2
    if meters <= FARE_TIER_LIMITS_M[3]:
        return BASE_FARE + 3
    extra = meters - EXTENSION_START_M
    # ceil(extra / 20 km) - 1 extra yuan on top of the 7 yuan starting fare
    steps = (extra - 1) // EXTENSION_STEP_M
    return EXTENSION_START_FARE + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimated travel time in minutes.

    Approximately 1.5 minutes per kilometre plus 5 minutes per transfer.
    distance is in meters.
    """
    meters = _to_meters(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
