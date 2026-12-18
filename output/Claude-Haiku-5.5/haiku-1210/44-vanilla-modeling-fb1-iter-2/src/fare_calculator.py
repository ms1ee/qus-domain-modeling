"""Fare and travel-time calculation for the Beijing Subway.

Fare structure:
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    >= 32 km      : 7 yuan, plus 1 yuan for every further 20 km
                    (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Tiers are left-closed, right-open: a boundary value belongs to the higher tier.
Fractional meters are rounded up (ceiling) before the tier lookup.
"""

import math

# (upper bound in km, fare in yuan) for the base and progressive tiers.
BASE_TIERS_KM = ((6.0, 3), (12.0, 4), (22.0, 5), (32.0, 6))
EXTENDED_START_KM = 32.0
EXTENDED_BASE_FARE = 7
EXTENSION_STEP_KM = 20.0

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance_m(distance):
    """Validate a distance in meters and round fractional meters upward.

    Raises:
        TypeError: If the distance is not a real number.
        ValueError: If the distance is negative, NaN or infinite.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance cannot be negative")
    return math.ceil(distance)


def Sum_money(distance):
    """Calculate the subway fare for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = _validate_distance_m(distance)
    km = meters / 1000.0
    for upper_km, fare in BASE_TIERS_KM:
        if km < upper_km:
            return fare
    extra_steps = int(math.floor((km - EXTENDED_START_KM) / EXTENSION_STEP_KM))
    return EXTENDED_BASE_FARE + extra_steps


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers.

    Returns:
        float: Estimated minutes (about 1.5 min per km plus 5 min per transfer).

    Raises:
        TypeError / ValueError: For invalid inputs.
    """
    meters = _validate_distance_m(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (meters / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
