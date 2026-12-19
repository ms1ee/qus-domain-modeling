"""Fare and travel-time calculation for Beijing Subway trips.

Fare structure:
  0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan,
  beyond 32 km: +1 yuan for every full 20 km travelled beyond 32 km.
Distances are rounded up to whole kilometers before the fare is determined.
"""

import math

# (upper bound in km inclusive, fare in yuan)
FARE_TIERS = (
    (6, 3),
    (12, 4),
    (22, 5),
    (32, 6),
)
EXTENSION_START_KM = 32
EXTENSION_STEP_KM = 20
EXTENSION_STEP_FARE = 1

AVERAGE_SPEED_KMH = 35.0        # average running speed including stops
TRANSFER_TIME_MINUTES = 5.0     # walking/waiting time per transfer


class FareCalculationError(ValueError):
    """Raised when a fare cannot be calculated from the given input."""


def Sum_money(distance):
    """Return the fare in yuan for ``distance`` given in meters.

    Fractional kilometers are rounded up (ceiling rounding).

    Raises:
        FareCalculationError: if the distance is not a non-negative number.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise FareCalculationError(f"Distance must be a number, got {distance!r}")
    if math.isnan(distance) or distance < 0:
        raise FareCalculationError(f"Distance must be a non-negative number, got {distance!r}")

    kilometers = math.ceil(distance / 1000)
    for upper_km, fare in FARE_TIERS:
        if kilometers <= upper_km:
            return fare

    # Beyond 32 km: +1 yuan for every full 20 km travelled past 32 km.
    extra_steps = (kilometers - EXTENSION_START_KM) // EXTENSION_STEP_KM
    return FARE_TIERS[-1][1] + extra_steps * EXTENSION_STEP_FARE


def calculate_estimated_time(distance, transfer_count):
    """Estimate the travel time in minutes.

    Args:
        distance: total travelled distance in meters.
        transfer_count: number of line transfers.
    """
    if distance < 0 or transfer_count < 0:
        raise FareCalculationError("Distance and transfer count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
