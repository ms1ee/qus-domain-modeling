"""Fare and travel time estimation based on Beijing Subway fare rules."""

import math

from models import FareCalculationError

# Basic and progressive fare tiers: (upper bound exclusive in meters, fare in yuan).
# 0-6 km: 3 yuan; 6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan.
BASIC_FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_M = 32000     # extended tier starts here (7 yuan)
EXTENDED_BASE_FARE = 7       # fare at the start of the extended tier
EXTENDED_STEP_M = 20000      # +1 yuan for every 20 km beyond 32 km

AVERAGE_SPEED_KMH = 35.0     # average operating speed including station stops
TRANSFER_MINUTES = 5.0       # average time lost per line change


def _validate_distance(distance):
    """Raise FareCalculationError if distance is not a finite non-negative number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"distance must be a number, got {type(distance).__name__}")
    if not math.isfinite(distance):
        raise FareCalculationError("distance must be finite")
    if distance < 0:
        raise FareCalculationError("distance must not be negative")


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Boundary rules (distance in meters):
        d < 6000            -> 3 yuan
        6000 <= d < 12000   -> 4 yuan
        12000 <= d < 22000  -> 5 yuan
        22000 <= d < 32000  -> 6 yuan
        d >= 32000          -> 7 yuan, plus 1 yuan for every full 20 km beyond 32 km

    Fractional meters are rounded up to the next whole meter before lookup.

    Args:
        distance: travel distance in meters.

    Returns:
        int: fare in yuan.

    Raises:
        FareCalculationError: if the distance is invalid.
    """
    _validate_distance(distance)
    meters = math.ceil(distance)
    for upper, fare in BASIC_FARE_TIERS:
        if meters < upper:
            return fare
    return EXTENDED_BASE_FARE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    The estimate is the in-vehicle time at an average operating speed of
    35 km/h, plus a fixed penalty of 5 minutes for each line change.
    A trip with no distance and no transfers takes zero time.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line changes.

    Returns:
        float: estimated travel time in minutes (unrounded).

    Raises:
        FareCalculationError: if the arguments are invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("transfer_count must be a non-negative integer")
    travel = distance / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    return float(travel + transfer_count * TRANSFER_MINUTES)
