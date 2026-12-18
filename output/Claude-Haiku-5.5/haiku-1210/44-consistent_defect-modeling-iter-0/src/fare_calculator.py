"""Beijing Subway fare calculation.

Fare structure implemented:

* 0 - 6 km      : 3 yuan
* 6 - 12 km     : 4 yuan
* 12 - 22 km    : 5 yuan
* 22 - 32 km    : 6 yuan
* over 32 km    : 7 yuan, plus 1 yuan for every further 20 km
                  (32-52 km: 7 yuan, 52-72 km: 8 yuan, ...)

Fractional distances are rounded up to the next whole kilometre before the
tier is selected (ceiling rounding). Boundary values follow the examples in
the PRD: 6 km -> 3 yuan, 12 km -> 4 yuan, 22 km -> 6 yuan, 32 km -> 6 yuan.
"""

import math
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class FareTier:
    """Description of one fare tier (used for documentation and reference)."""

    min_distance_km: float
    max_distance_km: Optional[float]
    base_fare_yuan: int
    extension_step_km: float


FARE_TIERS = (
    FareTier(0.0, 6.0, 3, 0.0),
    FareTier(6.0, 12.0, 4, 0.0),
    FareTier(12.0, 22.0, 5, 0.0),
    FareTier(22.0, 32.0, 6, 0.0),
    FareTier(32.0, None, 7, 20.0),
)

# Extension tier parameters: base fare for the first extension band and the band length.
EXTENSION_BASE_FARE_YUAN = 7
EXTENSION_STEP_KM = 20


def _validate_distance(distance):
    """Validate a distance in meters and return it as a float."""
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise TypeError("distance must be a number of meters")
    value = float(distance)
    if math.isnan(value) or math.isinf(value):
        raise ValueError("distance must be a finite number")
    if value < 0:
        raise ValueError("distance must be non-negative")
    return value


def Sum_money(distance):
    """Calculate the subway fare in yuan for a travelled distance.

    Args:
        distance: Travelled distance in meters.

    Returns:
        Fare in whole yuan (int).

    Raises:
        TypeError: If distance is not numeric.
        ValueError: If distance is negative, NaN or infinite.
    """
    meters = _validate_distance(distance)
    km_units = math.ceil(meters / 1000.0)  # ceiling rounding of fractional kilometres

    if km_units <= 6:
        return 3
    if km_units <= 12:
        return 4
    if km_units < 22:
        return 5
    if km_units <= 32:
        return 6
    # Extended tier: 7 yuan at 32+ km, +1 yuan for every further 20 km.
    return EXTENSION_BASE_FARE_YUAN + (km_units - 32) // EXTENSION_STEP_KM


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Uses roughly 1.5 minutes per kilometre plus roughly 5 minutes per transfer.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers (non-negative int).

    Returns:
        Estimated time in minutes (float).
    """
    meters = _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    return (meters / 1000.0) * 1.5 + transfer_count * 5.0
