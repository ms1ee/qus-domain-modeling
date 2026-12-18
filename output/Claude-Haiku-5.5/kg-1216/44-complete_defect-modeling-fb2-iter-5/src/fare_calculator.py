"""Fare calculation for the Beijing Subway.

Fare structure (distances are given in meters):
    0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
    Beyond 32 km: +1 yuan for every further 20 km.

Distances are converted to whole kilometres by truncation (the fractional
part is dropped) before the tier is looked up. Tier lower bounds are
inclusive, so an exact 6 km trip falls in the 4-yuan band.

Input validation: non-numeric (or boolean) distances raise TypeError;
negative, NaN or infinite distances raise ValueError.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from models import DEFAULT_TRANSFER_TIME_MINUTES

AVERAGE_SPEED_KMH = 35.0
METERS_PER_KM = 1000


@dataclass(frozen=True)
class FareTier:
    """A distance band and its fare.

    Attributes:
        min_km: Lower bound of the band in kilometres (inclusive).
        max_km: Upper bound of the band in kilometres (exclusive).
        fare_yuan: Fare charged within the band.
    """

    min_km: float
    max_km: float
    fare_yuan: int


@dataclass(frozen=True)
class FareStructure:
    """Complete fare rules.

    Attributes:
        currency: Currency label.
        extension_start_km: Distance from which the extension rule applies.
        extension_step_km: Length of each extension block in kilometres.
        tiers: Tuple of FareTier in ascending order.
    """

    currency: str
    extension_start_km: float
    extension_step_km: float
    tiers: tuple


BEIJING_FARE_STRUCTURE = FareStructure(
    currency="yuan",
    extension_start_km=32.0,
    extension_step_km=20.0,
    tiers=(
        FareTier(0.0, 6.0, 3),
        FareTier(6.0, 12.0, 4),
        FareTier(12.0, 22.0, 5),
        FareTier(22.0, 32.0, 6),
    ),
)


@dataclass
class FareResult:
    """Outcome of a fare calculation.

    Attributes:
        fare_yuan: Fare in yuan.
        billed_distance_km: Distance in whole kilometres used for billing.
    """

    fare_yuan: int
    billed_distance_km: float


def _validate_distance(distance_m):
    """Ensure the distance is a finite, non-negative real number of meters.

    Raises:
        TypeError: If the distance is not an int or float (booleans rejected).
        ValueError: If the distance is NaN, infinite or negative.
    """
    if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)):
        raise TypeError("distance must be a number of meters")
    if not math.isfinite(distance_m):
        raise ValueError("distance must be a finite number of meters")
    if distance_m < 0:
        raise ValueError("distance must be non-negative")


class FareCalculator:
    """Converts a travelled distance into a fare using a FareStructure.

    Attributes:
        structure: FareStructure in use.
        rounding_mode: How fractional kilometres are converted ("floor").
    """

    def __init__(self, structure=BEIJING_FARE_STRUCTURE, rounding_mode="floor"):
        if rounding_mode != "floor":
            raise ValueError(f"Unsupported rounding mode '{rounding_mode}'")
        self.structure = structure
        self.rounding_mode = rounding_mode

    def billed_km(self, distance_m):
        """Return the billed distance in whole kilometres (truncated)."""
        _validate_distance(distance_m)
        return float(int(distance_m // METERS_PER_KM))

    def calculate(self, distance_m):
        """Compute the fare for a distance given in meters.

        Returns:
            FareResult with the fare and billed distance.
        """
        _validate_distance(distance_m)
        billed = int(distance_m // METERS_PER_KM)
        tiers = self.structure.tiers
        start_km = int(round(self.structure.extension_start_km))
        step_km = int(round(self.structure.extension_step_km))

        if billed < start_km:
            fare = tiers[-1].fare_yuan
            for tier in tiers:
                if tier.min_km <= billed < tier.max_km:
                    fare = tier.fare_yuan
                    break
        else:
            base = tiers[-1].fare_yuan
            extra_km = billed - start_km
            fare = base + extra_km // step_km
        return FareResult(fare_yuan=int(fare), billed_distance_km=float(billed))


DEFAULT_FARE_CALCULATOR = FareCalculator()


def Sum_money(distance):
    """Return the fare in yuan for a distance given in meters."""
    return DEFAULT_FARE_CALCULATOR.calculate(distance).fare_yuan


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        float: Estimated time in minutes (riding time plus transfer time).
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    riding = distance / 1000.0 / AVERAGE_SPEED_KMH * 60.0
    transfers = transfer_count * DEFAULT_TRANSFER_TIME_MINUTES
    return round(riding + transfers, 2)
