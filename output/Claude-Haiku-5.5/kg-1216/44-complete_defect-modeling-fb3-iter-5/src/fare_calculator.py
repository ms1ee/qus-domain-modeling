"""Beijing Subway fare calculation and travel time estimation."""

import math
from dataclasses import dataclass


class InvalidDistanceError(TypeError, ValueError):
    """Raised when a distance or count argument is invalid.

    Subclasses both TypeError (wrong type) and ValueError (wrong value) so
    that callers may catch either.
    """


@dataclass(frozen=True)
class FareTier:
    """A distance band with a fixed fare.

    Bands are half-open: a distance equal to ``min_km`` belongs to this band
    only if it is the first band, otherwise to the band starting there, i.e.
    the band covers [min_km, max_km).

    Attributes:
        min_km: Lower bound of the band in kilometers (inclusive).
        max_km: Upper bound of the band in kilometers (exclusive).
        fare_yuan: Fare for the band in yuan.
        extension_km_step: Kilometers per additional yuan beyond the last band
            (0 for fixed-fare bands).
    """

    min_km: float
    max_km: float
    fare_yuan: int
    extension_km_step: float = 0.0


# Fixed-fare progressive tiers: [0,6)=3, [6,12)=4, [12,22)=5, [22,32)=6 yuan.
FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)

# Extension tier: from 32 km onward, +1 yuan for every completed 20 km.
EXTENSION_TIER = FareTier(32.0, math.inf, 6, 20.0)

# Average operating speed used for time estimation (35 km/h).
AVERAGE_SPEED_M_PER_MIN = 35_000.0 / 60.0
# Average extra time spent per line change, in minutes.
TRANSFER_TIME_MIN = 4.0
# Fixed boarding and initial acceleration time, in minutes.
BOARDING_TIME_MIN = 2.0


def _validate_distance(distance):
    """Ensure distance is a finite, non-negative real number of meters.

    Raises:
        InvalidDistanceError: If the value is not a number, is NaN/infinite,
            or is negative.
    """
    if isinstance(distance, bool) or not isinstance(distance, (int, float)):
        raise InvalidDistanceError("distance must be a number of meters")
    if math.isnan(distance) or math.isinf(distance):
        raise InvalidDistanceError("distance must be a finite number")
    if distance < 0:
        raise InvalidDistanceError("distance must be a non-negative number")


def Sum_money(distance):
    """Compute the subway fare for a travelled distance.

    Bands are half-open, so a distance exactly on a boundary is charged at
    the higher band. Beyond 32 km, one extra yuan is added for every completed
    20 km.

    Args:
        distance: Travelled distance in meters.

    Returns:
        int: Fare in yuan.

    Raises:
        InvalidDistanceError: If the distance is invalid.
    """
    _validate_distance(distance)
    km = distance / 1000.0
    for tier in FARE_TIERS:
        if km < tier.max_km:
            return tier.fare_yuan
    ext = EXTENSION_TIER
    extra_steps = math.floor((km - ext.min_km) / ext.extension_km_step)
    return ext.fare_yuan + 1 + int(extra_steps)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of line changes along the route.

    Returns:
        float: Estimated travel time in minutes.

    Raises:
        InvalidDistanceError: If an argument is invalid.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int):
        raise InvalidDistanceError("transfer_count must be an integer")
    if transfer_count < 0:
        raise InvalidDistanceError("transfer_count must not be negative")
    riding = distance / AVERAGE_SPEED_M_PER_MIN
    transfers = transfer_count * TRANSFER_TIME_MIN
    return float(riding + transfers + BOARDING_TIME_MIN)
