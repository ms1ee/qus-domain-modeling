"""
Fare calculation for the Beijing Subway.

Distances are given in meters. Fractional distances are rounded up to the
next whole meter before lookup. Tiers follow the PRD rule that a boundary
value belongs to the next higher tier (left-closed, right-open intervals):

* [0, 6) km ............................. 3 yuan
* [6, 12) km ............................ 4 yuan
* [12, 22) km ........................... 5 yuan
* [22, 32) km ........................... 6 yuan
* [32, 52) km ........................... 7 yuan  (entering extended tier)
* beyond 32 km: +1 yuan for each started 20 km
  (52-72 km: 8 yuan, 72-92 km: 9 yuan, ...)
"""

import math

# (exclusive upper bound in meters, fare in yuan), left-closed intervals.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_THRESHOLD_M = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_M = 20000

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _normalise_distance(distance):
    """Validate a distance in meters and round it up to a whole meter."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("Distance must be a number of meters")
    if isinstance(distance, float) and math.isnan(distance):
        raise ValueError("Distance must not be NaN")
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    return math.ceil(distance)


def Sum_money(distance):
    """
    Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters (fractions are rounded up).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError / ValueError: If the distance is invalid.
    """
    meters = _normalise_distance(distance)
    for upper, fare in FARE_TIERS:
        if meters < upper:
            return fare
    # Extended tier: 7 yuan on entering it, then +1 yuan per started 20 km.
    return EXTENDED_BASE_FARE + (meters - EXTENDED_THRESHOLD_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers (non-negative int).

    Returns:
        float: Estimated time in minutes, rounded to two decimals.
    """
    meters = _normalise_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    minutes = (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
    return round(minutes, 2)


def format_fare(yuan):
    """Return the fare in the standard display format."""
    return f"Fare: {yuan} yuan"
