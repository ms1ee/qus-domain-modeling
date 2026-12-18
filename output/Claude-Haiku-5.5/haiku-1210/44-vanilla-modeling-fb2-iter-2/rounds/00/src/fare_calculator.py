"""Beijing Subway fare calculation and travel-time estimation.

Fare structure (left-closed, right-open intervals):
    [0, 6) km        -> 3 yuan
    [6, 12) km       -> 4 yuan
    [12, 22) km      -> 5 yuan
    [22, 32) km      -> 6 yuan
    [32, ...) km     -> 7 yuan, plus 1 yuan for every additional 20 km
                        (32-52 km: 7, 52-72 km: 8, ...)

Fractional distances are rounded up (ceiling) to a whole meter before the
tier lookup, so any non-integer distance is priced at the next unit.
"""

import math

FARE_TIERS = (
    (0, 6000, 3),
    (6000, 12000, 4),
    (12000, 22000, 5),
    (22000, 32000, 6),
)
EXTENDED_START_METERS = 32000
EXTENDED_STEP_METERS = 20000
EXTENDED_BASE_FARE_YUAN = 7

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance):
    """Validate a distance in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number, got {type(distance).__name__}")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("Distance must be a finite number")
    if value < 0:
        raise ValueError("Distance cannot be negative")
    return value


def round_up_distance_meters(distance):
    """Round a distance in meters up to the next whole meter (ceiling rounding)."""
    return int(math.ceil(_validate_distance(distance)))


def Sum_money(distance):
    """Calculate the subway fare for a distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative or not finite.
    """
    meters = round_up_distance_meters(distance)
    for lower, upper, fare in FARE_TIERS:
        if lower <= meters < upper:
            return fare
    extra_steps = (meters - EXTENDED_START_METERS) // EXTENDED_STEP_METERS
    return EXTENDED_BASE_FARE_YUAN + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Approximately 1.5 minutes per kilometer plus 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated travel time in minutes.
    """
    km = _validate_distance(distance) / 1000.0
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")
    return km * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
