"""Fare and travel-time calculation for the Beijing Subway.

Fare tiers (distance in meters):

* up to 6 km: 3 yuan
* 6 km to 12 km: 4 yuan
* 12 km to 22 km: 5 yuan
* 22 km to 32 km: 6 yuan
* above 32 km: 6 yuan plus 1 yuan for every further 20 km (rounded up)

Boundary values follow the explicit examples of the PRD:
6000 m -> 3 yuan, 12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan.
Fractional distances beyond 32 km are rounded up to the next 20 km step.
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

    if meters <= BASIC_LIMIT_METERS:
        return 3
    if meters <= PROGRESSIVE_LIMIT_1_METERS:
        return 4
    if meters < PROGRESSIVE_LIMIT_2_METERS:
        return 5
    if meters <= PROGRESSIVE_LIMIT_3_METERS:
        return 6

    # Extended tier: round the excess distance up to whole 20 km steps.
    steps = math.ceil((meters - PROGRESSIVE_LIMIT_3_METERS) / EXTENSION_STEP_METERS)
    return 6 + steps * EXTENSION_STEP_FARE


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
