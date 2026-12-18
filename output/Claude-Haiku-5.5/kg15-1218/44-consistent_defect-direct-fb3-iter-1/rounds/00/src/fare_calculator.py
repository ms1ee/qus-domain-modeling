"""Fare calculation based on the Beijing Subway fare structure.

Fare tiers (distance in meters, values rounded up to whole meters):
    - Boundary values listed explicitly by the PRD use their specified fare:
      6000 m -> 3 yuan, 12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan.
    - Otherwise right-closed tiers apply:
      up to 6 km -> 3 yuan, up to 12 km -> 4 yuan, up to 22 km -> 5 yuan,
      up to 32 km -> 6 yuan.
    - Above 32 km: 7 yuan for 32-52 km, 8 yuan for 52-72 km, and so on
      (+1 yuan for every additional 20 km, i.e. 32000 m + k * 20000 m).
"""

import math

BOUNDARY_FARES = {
    6000: 3,
    12000: 4,
    22000: 6,
    32000: 6,
}

EXTENDED_STEP_METERS = 20000
EXTENDED_START_METERS = 32000
EXTENDED_BASE_FARE = 6

WALKING_SPEED_FREE_NOTE = "1.5 min/km + 5 min per transfer"
MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def Sum_money(distance):
    """Return the subway fare in yuan for a travel distance given in meters.

    The distance is rounded up to a whole meter before the tier is chosen.
    Raises ValueError for negative or non-numeric distances.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if distance < 0 or math.isnan(distance):
        raise ValueError("Distance must be a non-negative number of meters")

    meters = math.ceil(distance)
    if meters in BOUNDARY_FARES:
        return BOUNDARY_FARES[meters]
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters <= 22000:
        return 5
    if meters <= EXTENDED_START_METERS:
        return 6
    extra_steps = math.ceil((meters - EXTENDED_START_METERS) / EXTENDED_STEP_METERS)
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometer plus about 5 minutes per transfer.
    distance is in meters.
    """
    if distance < 0:
        raise ValueError("Distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
