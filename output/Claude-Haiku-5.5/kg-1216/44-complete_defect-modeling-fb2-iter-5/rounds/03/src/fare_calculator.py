"""Fare calculation for the Beijing Subway.

Fare structure (distances are given in meters):
    [0, 6) km:   3 yuan
    [6, 12) km:  4 yuan
    [12, 22) km: 5 yuan
    [22, 32) km: 6 yuan
    >= 32 km:    6 yuan, plus 1 yuan for every started 20 km beyond 32 km
                 (32 km -> 6, 32.001 km -> 7, 52 km -> 7, 52.001 km -> 8, ...)
Tier bounds are half-open: min is included, max is excluded. Distances
beyond 32 km are rounded up to whole 20 km blocks. The billed distance
reported to callers is the distance rounded up to whole kilometres.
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
        min_km: Lower bound of the band in kilometres (included).
        max_km: Upper bound of the band in kilometres (excluded).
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
        billed_distance_km: Distance rounded up to whole kilometres.
    """

    fare_yuan: int
    billed_distance_km: float


def _validate_distance(distance_m):
    """Ensure the distance is a finite, non-negative number of meters."""
    if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)):
        raise ValueError("distance must be a number of meters")
    if not math.isfinite(distance_m) or distance_m < 0:
        raise ValueError("distance must be a finite, non-negative number of meters")


def _ceil_div(value, unit):
    """Return ceil(value / unit) for non-negative numbers.

    Integers use exact arithmetic; floats are rounded to 9 decimals first so
    that floating point noise does not add an extra block.
    """
    if isinstance(value, int) and isinstance(unit, int):
        return -((-value) // unit)
    return math.ceil(round(value / unit, 9))


class FareCalculator:
    """Converts a travelled distance into a fare using a FareStructure.

    Attributes:
        structure: FareStructure in use.
        rounding_mode: Rounding applied to fractional distances ("ceil").
    """

    def __init__(self, structure=BEIJING_FARE_STRUCTURE, rounding_mode="ceil"):
        if rounding_mode != "ceil":
            raise ValueError(f"Unsupported rounding mode '{rounding_mode}'")
        self.structure = structure
        self.rounding_mode = rounding_mode

    def billed_km(self, distance_m):
        """Return the distance rounded up to whole kilometres."""
        _validate_distance(distance_m)
        return float(_ceil_div(distance_m, METERS_PER_KM))

    def calculate(self, distance_m):
        """Compute the fare for a distance given in meters.

        Returns:
            FareResult with the fare and billed distance.
        """
        _validate_distance(distance_m)
        tiers = self.structure.tiers
        start_m = self.structure.extension_start_km * METERS_PER_KM
        step_m = self.structure.extension_step_km * METERS_PER_KM

        if distance_m < start_m:
            fare = tiers[-1].fare_yuan
            for tier in tiers:
                if tier.min_km * METERS_PER_KM <= distance_m < tier.max_km * METERS_PER_KM:
                    fare = tier.fare_yuan
                    break
        else:
            base = tiers[-1].fare_yuan
            blocks = _ceil_div(distance_m - start_m, step_m)
            fare = base + blocks
        return FareResult(
            fare_yuan=int(fare),
            billed_distance_km=self.billed_km(distance_m),
        )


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
