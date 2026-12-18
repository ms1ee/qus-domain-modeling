"""Beijing Subway fare calculation."""

import math

# Distance tiers in kilometers (upper bound inclusive) and their fares in yuan.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
# Beyond 32 km: +1 yuan for every 20 km (or fraction thereof).
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

# Average operating speed and transfer walking time used for time estimates.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def _validate_distance(distance):
    """Ensure the distance is a non-negative finite number."""
    if not isinstance(distance, (int, float)) or isinstance(distance, bool):
        raise TypeError(f"distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def Sum_money(distance):
    """Compute the subway fare for a distance.

    Fractional kilometers are rounded up (ceiling), so any distance that
    falls inside a tier is charged that tier's fare.

    Args:
        distance: Travel distance in meters.

    Returns:
        int: Fare in yuan.
    """
    _validate_distance(distance)
    km = math.ceil(distance / 1000.0)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_km = km - EXTENSION_START_KM
    extra_steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        float: Estimated time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if not isinstance(transfer_count, int) or isinstance(transfer_count, bool) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(riding_minutes + transfer_minutes, 2)
