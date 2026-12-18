"""Beijing Subway fare calculation and travel-time estimation."""

import math
from numbers import Real

# Fare tiers by distance in whole kilometers (half-open ranges, lower bound inclusive):
#   0-6 km  -> 3 yuan (km < 6)
#   6-12 km -> 4 yuan (6 <= km < 12)
#   12-22 km -> 5 yuan (12 <= km < 22)
#   22-32 km -> 6 yuan (22 <= km < 32)
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
# Beyond 32 km: +1 yuan for every 20 km (any partial block counts as a full block).
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_FARE_INCREMENT = 1

# Travel-time model parameters.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


class FareInputError(TypeError, ValueError):
    """Raised for invalid distance input.

    Subclasses both TypeError and ValueError so that callers can catch
    either type for invalid types and invalid values.
    """


def _validate_distance(distance):
    """Validate that distance is a finite, non-negative real number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, Real):
        raise FareInputError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise FareInputError("distance must be a finite number")
    if distance < 0:
        raise FareInputError("distance cannot be negative")


def Sum_money(distance) -> int:
    """Compute the subway fare in yuan for a trip of the given distance.

    The distance is rounded up to the next whole kilometer (ceiling rounding)
    before the tier table is applied. Tier ranges are lower-bound inclusive,
    so a trip of exactly 6 km falls into the 4-yuan tier. Beyond 32 km, one
    extra yuan is added for every 20 km (or part thereof) past 32 km.

    Args:
        distance: Travel distance in meters.

    Returns:
        Fare in yuan (integer).

    Raises:
        FareInputError: If distance is not a finite, non-negative number.
            (Subclass of both TypeError and ValueError.)
    """
    _validate_distance(distance)
    km = math.ceil(distance / 1000.0)

    for upper_km, fare in FARE_TIERS:
        if km < upper_km:
            return fare

    extra_km = km - EXTENSION_START_KM
    if extra_km <= 0:
        return FARE_TIERS[-1][1]
    steps = math.ceil(extra_km / EXTENSION_STEP_KM)
    return FARE_TIERS[-1][1] + steps * EXTENSION_FARE_INCREMENT


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    transfer_minutes = transfer_count * TRANSFER_TIME_MINUTES
    return round(riding_minutes + transfer_minutes, 1)
