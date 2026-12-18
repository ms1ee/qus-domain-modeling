"""Fare and travel-time calculation for the Beijing Subway.

Fare tiers (distance in meters). Boundary values follow the left-closed,
right-open rule: a boundary value enters the next higher tier.

* 0 to under 6 km: 3 yuan
* 6 km to under 12 km: 4 yuan
* 12 km to under 22 km: 5 yuan
* 22 km to under 32 km: 6 yuan
* 32 km and above (extended tier): 7 yuan for 32-52 km, 8 yuan for 52-72 km,
  i.e. one extra yuan for every 20 km band entered beyond 32 km.
"""

import math

BASIC_LIMIT_METERS = 6000.0
PROGRESSIVE_LIMIT_1_METERS = 12000.0
PROGRESSIVE_LIMIT_2_METERS = 22000.0
PROGRESSIVE_LIMIT_3_METERS = 32000.0
EXTENSION_STEP_METERS = 20000.0
EXTENSION_STEP_FARE = 1

MINUTES_PER_KILOMETER = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Calculate the subway fare for a travel distance.

    Args:
        distance: Travel distance in meters (int or float).

    Returns:
        int: The fare in yuan.

    Raises:
        ValueError: If the distance is not a finite non-negative number.
    """
    try:
        meters = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid distance: {distance!r}") from exc
    if math.isnan(meters) or math.isinf(meters) or meters < 0:
        raise ValueError("distance must be a finite non-negative number of meters")

    if meters < BASIC_LIMIT_METERS:
        return 3
    if meters < PROGRESSIVE_LIMIT_1_METERS:
        return 4
    if meters < PROGRESSIVE_LIMIT_2_METERS:
        return 5
    if meters < PROGRESSIVE_LIMIT_3_METERS:
        return 6

    # Extended tier (left-closed): 6 yuan base, plus 1 yuan for each 20 km band
    # entered from 32 km onward. 32-52 km -> 7 yuan, 52-72 km -> 8 yuan.
    bands = math.floor((meters - PROGRESSIVE_LIMIT_3_METERS) / EXTENSION_STEP_METERS) + 1
    return 6 + bands * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated time in minutes (about 1.5 min per km plus 5 min per transfer).
    """
    kilometers = float(distance) / 1000.0
    return kilometers * MINUTES_PER_KILOMETER + int(transfer_count) * MINUTES_PER_TRANSFER
