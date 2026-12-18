"""Beijing Subway fare calculation and travel time estimation."""

from __future__ import annotations

import math

# Basic and progressive tiers: (lower bound in meters inclusive, fare in yuan).
# Left-closed, right-open intervals: 6000 m is charged as the 4-yuan tier, etc.
FARE_TIERS = (
    (0, 3),       # 0 - 6 km
    (6000, 4),    # 6 - 12 km
    (12000, 5),   # 12 - 22 km
    (22000, 6),   # 22 - 32 km
)

# Extended tier: from 32 km onwards, +1 yuan for every additional 20 km.
EXTENDED_THRESHOLD_M = 32000
EXTENDED_STEP_M = 20000
EXTENDED_BASE_FARE = 7

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Fractional distances are rounded up to the next whole meter before the
    tier lookup, so 5999.2 m is charged as 4 yuan.

    Raises:
        TypeError: if distance is not a real number.
        ValueError: if distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")

    meters = math.ceil(distance)
    if meters >= EXTENDED_THRESHOLD_M:
        return EXTENDED_BASE_FARE + (meters - EXTENDED_THRESHOLD_M) // EXTENDED_STEP_M

    fare = FARE_TIERS[0][1]
    for lower_bound, price in FARE_TIERS:
        if meters >= lower_bound:
            fare = price
    return fare


def calculate_fare(distance) -> int:
    """Alias of Sum_money with a descriptive name."""
    return Sum_money(distance)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        Estimated time in minutes (about 1.5 min per km plus 5 min per transfer).
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
