"""Fare calculation and travel time estimation for Beijing Subway.

Fare structure (distances in meters, after rounding up to a whole meter):
    up to 6 km:       3 yuan
    6 km to 12 km:    4 yuan
    12 km to 22 km:   5 yuan
    22 km to 32 km:   6 yuan
    over 32 km:       6 yuan + 1 yuan per started 20 km
                      (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Boundary values follow the explicit examples given in the PRD:
    6 km -> 3 yuan, 12 km -> 4 yuan, 22 km -> 6 yuan, 32 km -> 6 yuan.
"""
import math

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

BASE_FARE = 3
EXTENSION_START_METERS = 32000
EXTENSION_STEP_METERS = 20000

# Exact boundary distances (meters) with their PRD-specified fares.
BOUNDARY_FARES = {6000: 3, 12000: 4, 22000: 6, 32000: 6}


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Args:
        distance: Distance in meters (fractional values are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must be non-negative")

    meters = math.ceil(distance)
    if meters in BOUNDARY_FARES:
        return BOUNDARY_FARES[meters]
    if meters < 6000:
        return 3
    if meters < 12000:
        return 4
    if meters < 22000:
        return 5
    if meters < EXTENSION_START_METERS:
        return 6
    steps = (meters - EXTENSION_START_METERS + EXTENSION_STEP_METERS - 1) // EXTENSION_STEP_METERS
    return 6 + steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated minutes (about 1.5 min per km plus 5 min per transfer).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
