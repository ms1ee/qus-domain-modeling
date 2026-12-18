"""Beijing Subway fare calculation and travel time estimation."""
import math

# Fare tiers: (upper bound in whole kilometres, fare in yuan). Inclusive upper bounds.
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
# Beyond the last tier: +1 yuan for every started 20 km.
EXTENSION_THRESHOLD_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_STEP = 1

AVERAGE_SPEED_KMH = 35.0      # average in-service speed used for time estimates
TRANSFER_TIME_MIN = 4.0       # walking and waiting time per line change
BOARDING_TIME_MIN = 2.0       # fixed time for boarding the first train


def _validate_distance(distance):
    """Validate that distance is a finite, non-negative number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number")
    if distance < 0:
        raise ValueError("distance must not be negative")


def _ceil_kilometres(distance):
    """Convert meters to whole kilometres, rounding any fraction upwards."""
    if isinstance(distance, int):
        return -(-distance // 1000)
    # Round to 9 decimals first to avoid floating point noise such as 6000.000000001.
    return math.ceil(round(distance / 1000.0, 9))


def Sum_money(distance):
    """Calculate the subway fare for a trip.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        TypeError: If distance is not a number.
        ValueError: If distance is negative or not finite.
    """
    _validate_distance(distance)
    km = _ceil_kilometres(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_steps = math.ceil((km - EXTENSION_THRESHOLD_KM) / EXTENSION_STEP_KM)
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_FARE_STEP


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes.

    Returns:
        float: Estimated travel time in minutes, rounded to two decimals.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must not be negative")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = BOARDING_TIME_MIN + travel_minutes + transfer_count * TRANSFER_TIME_MIN
    return round(total, 2)
