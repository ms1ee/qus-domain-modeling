"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure (Beijing Subway, as described in the PRD):
    0-6 km:       3 yuan
    6-12 km:      4 yuan
    12-22 km:     5 yuan
    22-32 km:     6 yuan
    over 32 km:   6 yuan + 1 yuan for every full further 20 km

Distances are given in meters. Fractional kilometers are rounded up
(ceiling) before the tier is looked up, so 6.2 km is charged as 7 km and
falls in the 4-yuan tier.

Error conventions:
    TypeError  - the distance or transfer count is not a number/integer.
    ValueError - the value is a number but out of range (negative, NaN, inf).
    FareCalculationError is a ValueError subclass used for domain errors.
"""

import math

# (inclusive upper bound in whole kilometers, fare in yuan).
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_START_KM = 32          # extension applies to distances over this value
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0     # average operating speed including stops
BOARDING_MINUTES = 2.0       # fixed overhead for entering and boarding
TRANSFER_MINUTES = 5.0       # walking and waiting for each transfer


class FareCalculationError(ValueError):
    """Raised when a fare or time cannot be calculated from the given input."""


def _validate_distance(distance):
    """Validate a distance in meters.

    Raises:
        TypeError: If ``distance`` is not an int or float (bool is rejected).
        ValueError: If ``distance`` is NaN, infinite or negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"Distance must be a number of meters, got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("Distance must be a finite number")
    if distance < 0:
        raise ValueError("Distance must not be negative")


def _ceil_kilometers(distance):
    """Round a distance in meters up to whole kilometers."""
    # round() guards against floating point noise such as 6000.0000000001 m.
    return math.ceil(round(distance / 1000.0, 9))


def Sum_money(distance):
    """Calculate the subway fare for a trip.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in yuan as an integer.

    Raises:
        TypeError: If the distance is not a number.
        ValueError: If the distance is negative, NaN or infinite.
    """
    _validate_distance(distance)
    km = _ceil_kilometers(distance)
    for upper_km, fare in FARE_TIERS:
        if km <= upper_km:
            return fare
    base_fare = FARE_TIERS[-1][1]
    extra_steps = (km - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return base_fare + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to one decimal place.

    Raises:
        TypeError: If the inputs are not numbers / integers.
        ValueError: If the distance is out of range or transfer_count is negative.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise TypeError("transfer_count must be an integer")
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = riding_minutes + BOARDING_MINUTES + transfer_count * TRANSFER_MINUTES
    return round(total, 1)


def describe_fare_structure():
    """Return human readable lines describing the fare tiers."""
    return [
        "0-6 km: 3 yuan",
        "6-12 km: 4 yuan",
        "12-22 km: 5 yuan",
        "22-32 km: 6 yuan",
        f"over {EXTENSION_START_KM} km: +{EXTENSION_STEP_FARE} yuan per "
        f"{EXTENSION_STEP_KM} km (full blocks)",
    ]
