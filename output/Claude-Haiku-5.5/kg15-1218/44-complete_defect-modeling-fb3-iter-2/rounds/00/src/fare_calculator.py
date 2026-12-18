"""Beijing Subway fare calculation and travel-time estimation."""

import math

# Fare tiers: (upper bound in km inclusive, fare in yuan).
# Distances up to 6 km cost 3 yuan.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_STEP_KM = 20
EXTENSION_FARE_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
MINUTES_PER_TRANSFER = 4.0


def Sum_money(distance):
    """Compute the subway fare for a travel distance.

    The distance is converted to kilometers and rounded up to the next whole
    kilometer before tier lookup, so fractional distances are charged at the
    higher tier when they cross a boundary.

    Args:
        distance: Travel distance in meters.

    Returns:
        Fare in yuan (int).

    Raises:
        TypeError: if distance is not a number.
        ValueError: if distance is negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance cannot be negative")

    km_rounded = math.ceil(distance / 1000.0)
    for max_km, fare in FARE_TIERS:
        if km_rounded <= max_km:
            return fare

    last_boundary_km, last_fare = FARE_TIERS[-1]
    extra_steps = math.ceil((km_rounded - last_boundary_km) / EXTENSION_STEP_KM)
    return last_fare + extra_steps * EXTENSION_FARE_YUAN


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes (float).
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if distance < 0:
        raise ValueError("distance cannot be negative")
    if transfer_count < 0:
        raise ValueError("transfer_count cannot be negative")

    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * MINUTES_PER_TRANSFER
    return float(riding_minutes + transfer_minutes)
