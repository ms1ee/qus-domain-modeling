"""Fare and estimated travel time calculations for the Beijing Subway."""
from __future__ import annotations

import math

from errors import FareCalculationError

METERS_PER_KM = 1000

# Tier upper bounds in whole kilometers (inclusive) and their fares in yuan:
#   0-6 km -> 3 yuan, 6-12 km -> 4 yuan, 12-22 km -> 5 yuan, 22-32 km -> 6 yuan.
BASE_FARE_TIERS: tuple[tuple[int, int], ...] = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_THRESHOLD_KM = 32     # beyond this distance the surcharge applies
EXTENSION_STEP_KM = 20          # every started 20 km block beyond the threshold...
EXTENSION_STEP_FARE = 1         # ...adds one yuan

AVERAGE_SPEED_KMH = 35.0        # average operating speed including station stops
TRANSFER_TIME_MIN = 5.0         # average walking and waiting time per transfer


def _validate_distance(distance: float) -> float:
    """Ensure a distance in meters is a finite, non-negative number."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError("Distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise FareCalculationError("Distance must be a finite, non-negative number of meters")
    return distance


def Sum_money(distance: float) -> int:
    """Calculate the subway fare in yuan for a trip of ``distance`` meters.

    A zero-length trip involves no travel and costs nothing. Otherwise the distance is
    rounded up to the next whole kilometer (ceiling rounding) and mapped onto the tiered
    fare structure. Beyond 32 km, one extra yuan is charged for every started 20 km block.

    Examples:
        0 m -> 0 yuan, 1 m -> 3 yuan, 6000 m -> 3 yuan, 6001 m -> 4 yuan,
        32000 m -> 6 yuan, 32001 m -> 7 yuan.

    Args:
        distance: Travelled distance in meters.

    Returns:
        The fare in yuan as an integer.

    Raises:
        FareCalculationError: If the distance is not a valid non-negative number
            (a ValueError subclass).
    """
    meters = _validate_distance(distance)
    if meters == 0:
        return 0

    km = math.ceil(meters / METERS_PER_KM)

    for upper_km, fare in BASE_FARE_TIERS:
        if km <= upper_km:
            return fare

    base_fare = BASE_FARE_TIERS[-1][1]
    started_blocks = math.ceil((km - EXTENSION_THRESHOLD_KM) / EXTENSION_STEP_KM)
    return base_fare + started_blocks * EXTENSION_STEP_FARE


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes.

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise FareCalculationError("Transfer count must be a non-negative integer")

    riding_minutes = (meters / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return float(riding_minutes + transfer_count * TRANSFER_TIME_MIN)
