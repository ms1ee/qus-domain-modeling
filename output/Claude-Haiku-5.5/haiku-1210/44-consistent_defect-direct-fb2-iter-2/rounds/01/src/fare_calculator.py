"""Beijing Subway fare calculation based on travelled distance."""

import math

# Explicit fares for PRD-specified boundary distances (meters).
BOUNDARY_FARES = {
    6000: 3,
    12000: 4,
    22000: 6,
    32000: 6,
}

EXTENDED_THRESHOLD_M = 32000   # extended tier starts after this distance
EXTENDED_STEP_M = 20000        # one extra yuan per 20 km beyond the threshold
EXTENDED_BASE_FARE = 7         # fare of the first extended tier (32-52 km)


def Sum_money(distance) -> int:
    """Calculate the fare (yuan) for a distance in meters.

    Tiers:
        0-6 km: 3 yuan; 6-12 km: 4 yuan; 12-22 km: 5 yuan; 22-32 km: 6 yuan.
        Beyond 32 km the fare is 7 yuan for [32 km, 52 km), 8 yuan for
        [52 km, 72 km), and so on (left-closed, right-open steps of 20 km).

    Boundary values follow the PRD (for example 6000 m -> 3 yuan,
    12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan). Fractional
    distances are rounded up to the next whole meter before lookup.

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
    if meters in BOUNDARY_FARES:
        return BOUNDARY_FARES[meters]
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters <= 22000:
        return 5
    if meters <= EXTENDED_THRESHOLD_M:
        return 6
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
