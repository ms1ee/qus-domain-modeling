"""Beijing Subway fare calculation and travel time estimation.

Fare structure (distances in meters, rounded up to whole kilometres for
fractional distances before the tier is looked up):
    below 6 km      : 3 yuan
    6 km to 12 km   : 4 yuan
    12 km to 22 km  : 5 yuan
    22 km to 32 km  : 6 yuan
    32 km and above : 7 yuan, plus 1 yuan for every further full 20 km
                      travelled beyond 32 km

Each tier's lower boundary belongs to that tier, so a trip of exactly
6000 m costs 4 yuan.
"""

import math


# Lower bounds of the progressive tiers in kilometres, with their fares.
# Tier i covers [lower_km, next_lower_km).
FARE_TIERS = (
    (0, 3),
    (6, 4),
    (12, 5),
    (22, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_BASE_FARE = 7      # fare at 32 km and above
EXTENSION_STEP_FARE = 1

RIDE_SPEED_KMH = 35.0        # average in-service speed of urban subway trains
TRANSFER_TIME_MIN = 5.0      # walking and waiting time per line change


def _validate_distance(distance):
    """Ensure *distance* is a finite, non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def billable_kilometres(distance):
    """Return the distance in whole kilometres, rounded up (ceiling rounding).

    Args:
        distance: distance in meters.

    Returns:
        Integer number of billable kilometres.
    """
    _validate_distance(distance)
    return math.ceil(distance / 1000)


def Sum_money(distance):
    """Return the subway fare in yuan for a trip of *distance* meters.

    Args:
        distance: total travel distance in meters.

    Returns:
        Fare as an integer number of yuan.
    """
    _validate_distance(distance)
    # Tier lookup uses the exact distance in meters, so boundaries are
    # half-open: a trip of exactly a tier boundary enters the next tier.
    for lower_km, fare in reversed(FARE_TIERS):
        if distance >= lower_km * 1000 and not (lower_km == 0 and distance < 0):
            if lower_km == 0 or distance >= lower_km * 1000:
                if lower_km == 0 and distance >= FARE_TIERS[1][0] * 1000:
                    continue
                return fare
    # 32 km and above: base fare plus 1 yuan per further full 20 km
    # (billable kilometres are rounded up for the extension calculation).
    km = billable_kilometres(distance)
    extra_steps = max(0, (km - EXTENSION_START_KM) // EXTENSION_STEP_KM)
    return EXTENSION_BASE_FARE + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line changes.

    Returns:
        Estimated time in minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    ride_minutes = (distance / 1000.0) / RIDE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MIN
    return round(ride_minutes + transfer_minutes, 1)
