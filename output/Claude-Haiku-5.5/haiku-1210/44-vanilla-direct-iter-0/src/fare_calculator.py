"""Fare calculation for the Beijing Subway fare structure and time estimation."""

import math

# Fare tiers as (exclusive upper bound in meters, fare in yuan), left-closed,
# right-open intervals: 0-6km -> 3, 6-12km -> 4, 12-22km -> 5, 22-32km -> 6.
FARE_TIERS = (
    (6000, 3),
    (12000, 4),
    (22000, 5),
    (32000, 6),
)
EXTENDED_START_M = 32000      # extended tier starts at 32 km (fare 7 yuan)
EXTENDED_FARE_BASE = 7        # fare at the beginning of the extended tier
EXTENDED_STEP_M = 20000       # every extra 20 km adds 1 yuan

AVERAGE_MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Distances are rounded up to the next whole meter (ceiling rounding), and
    boundary values belong to the next higher tier (left-closed, right-open):
    6000 m -> 4, 12000 m -> 5, 22000 m -> 6, 32000 m -> 7.

    Args:
        distance: Travelled distance in meters (int or float, >= 0).

    Returns:
        Fare in yuan (int).

    Raises:
        TypeError: If distance is not a real number.
        ValueError: If distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance):
        raise ValueError("distance must be finite")
    if distance < 0:
        raise ValueError("distance must not be negative")

    meters = math.ceil(distance)
    for upper_bound, fare in FARE_TIERS:
        if meters < upper_bound:
            return fare
    return EXTENDED_FARE_BASE + (meters - EXTENDED_START_M) // EXTENDED_STEP_M


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Approximately 1.5 minutes per kilometer plus approximately 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated travel time in minutes (float).

    Raises:
        ValueError: If distance or transfer_count is negative.
    """
    if distance < 0:
        raise ValueError("distance must not be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    kilometers = distance / 1000.0
    return kilometers * AVERAGE_MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
