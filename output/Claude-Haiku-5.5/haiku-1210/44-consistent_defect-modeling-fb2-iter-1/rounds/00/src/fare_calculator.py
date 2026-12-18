"""Fare calculation and travel-time estimation for the Beijing Subway.

Fare structure (distances in meters):
  * 0 - 6 km (inclusive of 6 km)          : 3 yuan
  * over 6 km - 12 km (inclusive)         : 4 yuan
  * over 12 km - 22 km (exclusive)        : 5 yuan
  * 22 km - 32 km (inclusive)             : 6 yuan
  * over 32 km                            : 6 yuan + 1 yuan per additional
                                            20 km (fractional steps round up)

The boundary values follow the examples given in the product requirements
(6 km -> 3 yuan, 12 km -> 4 yuan, 22 km -> 6 yuan, 32 km -> 6 yuan).
"""

import math

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0


def _to_meters(distance):
    """Validate a distance value and return it as a float number of meters."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError(f"distance must be a number of meters, "
                        f"got {type(distance).__name__}")
    if math.isnan(distance) or math.isinf(distance):
        raise ValueError("distance must be a finite number of meters")
    if distance < 0:
        raise ValueError("distance must be non-negative")
    return float(distance)


def Sum_money(distance):
    """Return the fare in yuan for a travel distance given in meters."""
    meters = _to_meters(distance)
    if meters <= 6000:
        return 3
    if meters <= 12000:
        return 4
    if meters < 22000:
        return 5
    if meters <= 32000:
        return 6
    # Extended tier: +1 yuan for every (started) 20 km beyond 32 km.
    return 6 + math.ceil((meters - 32000) / 20000)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: travel distance in meters.
        transfer_count: number of line transfers.

    Returns:
        Estimated time in minutes (about 1.5 minutes per km plus 5 minutes per transfer).
    """
    meters = _to_meters(distance)
    if transfer_count < 0:
        raise ValueError("transfer_count must be non-negative")
    return meters / 1000.0 * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
