"""Beijing Subway fare calculation.

Fare schedule (distances are rounded up to whole meters first):
    0 - 6 km (inclusive)          : 3 yuan
    6 km (excl.) - 12 km (incl.)  : 4 yuan
    12 km (excl.) - 22 km (excl.) : 5 yuan
    22 km (incl.) - 32 km (incl.) : 6 yuan
    over 32 km                    : 7 yuan from (32, 52) km, 8 yuan from [52, 72) km,
                                    and so on, one extra yuan per 20 km (left-closed).

The boundary values listed in the PRD are reproduced exactly:
6000 m -> 3 yuan, 12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan.
"""

import math

from models import FareTier

# Informational description of the basic fare tiers (distances in meters).
BASIC_FARE_TIERS = (
    FareTier(0, 6000, 3, 0),
    FareTier(6000, 12000, 4, 0),
    FareTier(12000, 22000, 5, 0),
    FareTier(22000, 32000, 6, 0),
)

EXTENDED_THRESHOLD_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_YUAN = 6
EXTENDED_INCREMENT_YUAN = 1


def Sum_money(distance):
    """Return the subway fare in yuan for a travelled distance.

    Args:
        distance: travelled distance in meters (fractional values are rounded up).

    Returns:
        int: fare in yuan.

    Raises:
        ValueError: if the distance is not a finite, non-negative number.
    """
    try:
        meters = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid distance: {distance!r}") from exc
    if math.isnan(meters) or math.isinf(meters) or meters < 0:
        raise ValueError(f"Distance must be a finite non-negative number: {distance!r}")

    rounded = math.ceil(meters)

    if rounded <= 6000:
        return 3
    if rounded <= 12000:
        return 4
    if rounded < 22000:
        return 5
    if rounded <= EXTENDED_THRESHOLD_METERS:
        return 6

    # Extended tier (left-closed): the boundary value starts the next yuan step,
    # e.g. 32001-51999 m -> 7 yuan, 52000-71999 m -> 8 yuan.
    steps = (rounded - EXTENDED_THRESHOLD_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_BASE_YUAN + EXTENDED_INCREMENT_YUAN + steps * EXTENDED_INCREMENT_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses about 1.5 minutes per kilometre plus about 5 minutes per transfer.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of transfers.

    Returns:
        float: estimated travel time in minutes.
    """
    if distance < 0:
        raise ValueError("Distance cannot be negative")
    if transfer_count < 0:
        raise ValueError("Transfer count cannot be negative")
    return (float(distance) / 1000.0) * 1.5 + transfer_count * 5.0
