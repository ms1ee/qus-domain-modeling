"""Beijing Subway fare calculation based on travelled distance."""

import math

# Left-closed, right-open tier boundaries (meters): a distance equal to a
# boundary belongs to the next higher price tier.
TIER_BOUNDARIES_M = (6000, 12000, 22000, 32000)
TIER_FARES = (3, 4, 5, 6)      # fares for [0,6), [6,12), [12,22), [22,32) km
EXTENDED_THRESHOLD_M = 32000   # extended tier starts at 32 km
EXTENDED_STEP_M = 20000        # one extra yuan per 20 km beyond the threshold
EXTENDED_BASE_FARE = 7         # fare of [32 km, 52 km)


def Sum_money(distance) -> int:
    """Calculate the fare (yuan) for a distance in meters.

    Tiers (left-closed, right-open):
        [0, 6 km): 3 yuan; [6, 12 km): 4 yuan; [12, 22 km): 5 yuan;
        [22, 32 km): 6 yuan; [32, 52 km): 7 yuan; [52, 72 km): 8 yuan; ...

    Fractional distances are rounded up to the next whole meter before the
    tier lookup.

    Args:
        distance: Distance in meters (int or float), must be non-negative.

    Returns:
        Fare in yuan (int).

    Raises:
        ValueError: If distance is negative or not a finite number.
    """
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise ValueError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance) or distance < 0:
        raise ValueError("distance must be a finite non-negative number")

    meters = math.ceil(distance)
    for boundary, fare in zip(TIER_BOUNDARIES_M, TIER_FARES):
        if meters < boundary:
            return fare
    # Extended tier: left-closed steps of 20 km starting at 32 km.
    steps = (meters - EXTENDED_THRESHOLD_M) // EXTENDED_STEP_M
    return EXTENDED_BASE_FARE + steps


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate travel time in minutes.

    Uses roughly 1.5 minutes per kilometre plus about 5 minutes per transfer.

    Args:
        distance: Distance in meters.
        transfer_count: Number of transfers.

    Returns:
        Estimated time in minutes (float).
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("distance and transfer count must be non-negative")
    return (distance / 1000.0) * 1.5 + transfer_count * 5.0
