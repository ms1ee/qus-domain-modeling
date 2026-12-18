"""Fare calculation for the Beijing Subway.

Fare tiers (distance in meters, after rounding fractional meters up):

* 0 - 6 km ............ 3 yuan (a distance of exactly 6 km is still 3 yuan)
* 6 km - 12 km ........ 4 yuan (a distance of exactly 12 km is 4 yuan)
* 12 km - 22 km ....... 5 yuan
* 22 km - 32 km ....... 6 yuan (a distance of exactly 22 km enters this tier)
* over 32 km .......... 7 yuan for 32-52 km, then +1 yuan for every further
                        20 km (52-72 km: 8 yuan, 72-92 km: 9 yuan, ...)
"""

import math

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

BASIC_LIMIT_M = 6000
PROGRESSIVE_LIMIT_M = 12000
SECOND_TIER_LIMIT_M = 22000
THIRD_TIER_LIMIT_M = 32000
EXTENSION_STEP_M = 20000

FARE_TIERS = (
    ("0-6 km", 3),
    ("6-12 km", 4),
    ("12-22 km", 5),
    ("22-32 km", 6),
    ("over 32 km", "7 yuan plus 1 yuan per additional 20 km"),
)


def Sum_money(distance):
    """Return the fare in yuan for a distance given in meters.

    Fractional distances are rounded up to the next whole meter before the
    tier is determined.

    Args:
        distance: Distance in meters (int or float, non-negative).

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance) or distance < 0:
        raise ValueError("distance must be a finite, non-negative number of meters")
    meters = math.ceil(distance)
    if meters <= BASIC_LIMIT_M:
        return 3
    if meters <= PROGRESSIVE_LIMIT_M:
        return 4
    if meters < SECOND_TIER_LIMIT_M:
        return 5
    if meters <= THIRD_TIER_LIMIT_M:
        return 6
    return 7 + (meters - THIRD_TIER_LIMIT_M) // EXTENSION_STEP_M


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Approximately 1.5 minutes per kilometer plus 5 minutes per transfer.

    Args:
        distance: Distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated time in minutes.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)) or distance < 0:
        raise ValueError("distance must be a non-negative number of meters")
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
