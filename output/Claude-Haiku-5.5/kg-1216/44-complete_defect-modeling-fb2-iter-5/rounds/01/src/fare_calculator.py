"""Fare calculation for the Beijing Subway.

Fare structure:
    0-6 km: 3 yuan, 6-12 km: 4 yuan, 12-22 km: 5 yuan, 22-32 km: 6 yuan.
    Beyond 32 km: +1 yuan for every further 20 km (a partial block counts as a full block).
Distances are rounded up to whole kilometres (ceiling) before the tier is looked up.
All boundary arithmetic is performed in whole meters to avoid floating point errors.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from models import DEFAULT_TRANSFER_TIME_MINUTES

AVERAGE_SPEED_KMH = 35.0


@dataclass(frozen=True)
class FareTier:
    """A distance band and its fare.

    Attributes:
        min_km: Lower bound of the band in kilometres (exclusive, except for the first band).
        max_km: Upper bound of the band in kilometres (inclusive).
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
        extension_start_km: Distance after which the extension rule applies.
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
        billed_distance_km: Distance used for billing (rounded up, in km).
    """

    fare_yuan: int
    billed_distance_km: float


def _validate_distance(distance_m):
    """Ensure the distance is a finite, non-negative number."""
    if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)):
        raise ValueError("distance must be a number of meters")
    if not math.isfinite(distance_m) or distance_m < 0:
        raise ValueError("distance must be a finite, non-negative number of meters")


def _ceil_units(value_m, unit_m):
    """Return ceil(value_m / unit_m) using exact integer arithmetic when possible.

    A tiny tolerance is applied to floats so that values such as 6000.0000000001
    meters are not billed as an extra unit.
    """
    if isinstance(value_m, int) and isinstance(unit_m, int):
        return -((-value_m) // unit_m)
    ratio = value_m / unit_m
    return math.ceil(round(ratio, 9))


class FareCalculator:
    """Converts a travelled distance into a fare using a FareStructure.

    Attributes:
        structure: FareStructure in use.
        rounding_mode: Rounding applied to fractional kilometres ("ceil").
    """

    def __init__(self, structure=BEIJING_FARE_STRUCTURE, rounding_mode="ceil"):
        if rounding_mode != "ceil":
            raise ValueError(f"Unsupported rounding mode '{rounding_mode}'")
        self.structure = structure
        self.rounding_mode = rounding_mode

    def _unit_m(self):
        """Return the length of one kilometre in meters as an integer."""
        return 1000

    def billed_km(self, distance_m):
        """Return the billed distance in whole kilometres (ceiling rounding)."""
        _validate_distance(distance_m)
        return float(_ceil_units(distance_m, self._unit_m()))

    def calculate(self, distance_m):
        """Compute the fare for a distance given in meters.

        Returns:
            FareResult with the fare and billed distance.
        """
        _validate_distance(distance_m)
        billed = _ceil_units(distance_m, self._unit_m())
        tiers = self.structure.tiers
        start_km = int(round(self.structure.extension_start_km))
        step_km = int(round(self.structure.extension_step_km))

        if billed <= start_km:
            fare = tiers[-1].fare_yuan
            for tier in tiers:
                if billed <= tier.max_km:
                    fare = tier.fare_yuan
                    break
        else:
            base = tiers[-1].fare_yuan
            extra_km = billed - start_km
            steps = -((-extra_km) // step_km)
            fare = base + steps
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
