"""Beijing Subway fare and travel time calculations."""

import math

from errors import FareCalculationError

METERS_PER_KM = 1000

# Progressive tiers: (upper bound in km inclusive, fare in yuan).
# 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
BASE_FARE_TIERS = ((6, 3), (12, 4), (22, 5), (32, 6))
EXTENSION_THRESHOLD_KM = 32      # beyond this distance the extended rule applies
EXTENSION_STEP_KM = 20           # every full 20 km beyond the threshold...
EXTENSION_STEP_FARE = 1          # ...adds 1 yuan

AVERAGE_SPEED_KMH = 35.0         # average in-train speed used for time estimates
TRANSFER_TIME_MIN = 3.0          # average walking time per transfer, in minutes


def _validate_distance(distance):
    """Validate a distance in meters and return it as float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"distance must be a number of meters, got {distance!r}")
    if math.isnan(distance) or math.isinf(distance):
        raise FareCalculationError("distance must be a finite number")
    if distance < 0:
        raise FareCalculationError("distance must not be negative")
    return float(distance)


def billable_kilometers(distance):
    """Convert meters to billable kilometers, rounding fractional km up.

    Args:
        distance: Distance in meters.

    Returns:
        int: Ceiling of the distance in kilometers.
    """
    meters = _validate_distance(distance)
    return int(math.ceil(meters / METERS_PER_KM))


def Sum_money(distance):
    """Calculate the subway fare in yuan for a trip of the given distance.

    Fare rules:
      * 0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan
        (upper bounds inclusive, fractional km rounded up).
      * Beyond 32 km: 6 yuan plus 1 yuan for every full 20 km travelled
        beyond 32 km.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        FareCalculationError: If the distance is invalid.
    """
    km = billable_kilometers(distance)
    for upper_km, fare in BASE_FARE_TIERS:
        if km <= upper_km:
            return fare
    extra_km = km - EXTENSION_THRESHOLD_KM
    steps = extra_km // EXTENSION_STEP_KM
    return BASE_FARE_TIERS[-1][1] + steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        FareCalculationError: If the inputs are invalid.
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) \
            or transfer_count < 0:
        raise FareCalculationError("transfer_count must be a non-negative integer")
    riding_minutes = (meters / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MIN
