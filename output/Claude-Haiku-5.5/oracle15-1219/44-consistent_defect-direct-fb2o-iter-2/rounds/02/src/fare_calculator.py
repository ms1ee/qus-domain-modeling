"""Fare and travel-time calculation for the Beijing Subway.

Fare rules (distances in meters, left-closed right-open intervals as stated in the PRD):
  * [0, 6000) m               -> 3 yuan
  * [6000, 12000) m           -> 4 yuan
  * [12000, 22000) m          -> 5 yuan
  * [22000, 32000) m          -> 6 yuan
  * >= 32000 m                -> 7 yuan for 32-52 km, plus 1 yuan for each
                                 further started-and-completed 20 km step
                                 (52-72 km: 8 yuan, 72-92 km: 9 yuan, ...)
Boundary values belong to the next higher tier, e.g. 32000 m -> 7 yuan.
"""
import math

BASE_FARE_YUAN = 3
EXTENDED_STEP_METERS = 20000
EXTENDED_THRESHOLD_METERS = 32000
EXTENDED_BASE_FARE_YUAN = 7

# Average travel time: 1.5 minutes per kilometer, 5 minutes per transfer.
MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the fare in yuan for a travel distance given in meters.

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative or NaN.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")

    d = float(distance)
    if d < 6000:
        return 3
    if d < 12000:
        return 4
    if d < 22000:
        return 5
    if d < EXTENDED_THRESHOLD_METERS:
        return 6
    # Extended tier: each completed 20 km step beyond 32 km adds 1 yuan.
    steps = math.floor((d - EXTENDED_THRESHOLD_METERS) / EXTENDED_STEP_METERS)
    return EXTENDED_BASE_FARE_YUAN + int(steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of transfers.

    Returns:
        Estimated time in minutes (float).
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    kilometers = distance / 1000.0
    return kilometers * MINUTES_PER_KILOMETER + transfer_count * MINUTES_PER_TRANSFER
