"""Beijing Subway fare calculation and travel-time estimation.

Fare structure (distance is the total ridden distance in meters):
    0 - 6 km      : 3 yuan
    6 - 12 km     : 4 yuan
    12 - 22 km    : 5 yuan
    22 - 32 km    : 6 yuan
    >= 32 km      : 7 yuan, plus 1 yuan for every started 20 km beyond 32 km
                    (extended tier)

Boundaries are lower-inclusive, so exactly 6000 m costs 4 yuan, 12000 m costs
5 yuan, 22000 m costs 6 yuan and 32000 m costs 7 yuan. Fractional distances
are rounded up to the next whole meter, so any distance beyond a boundary
is charged at the higher tier.
"""

import math
from dataclasses import dataclass
from typing import Iterable, Tuple

AVERAGE_SPEED_KMH = 35.0          # average operating speed including stops
INITIAL_WAIT_MINUTES = 3.0        # expected waiting time before boarding
TRANSFER_TIME_MINUTES = 5.0       # walking and waiting time per line change


@dataclass(frozen=True)
class FareRule:
    """A distance band with a fixed fare.

    Attributes:
        min_distance_m: inclusive lower bound in meters.
        max_distance_m: exclusive upper bound in meters.
        fare_yuan: fare charged inside the band, in yuan.
    """

    min_distance_m: float
    max_distance_m: float
    fare_yuan: int


DEFAULT_FARE_RULES: Tuple[FareRule, ...] = (
    FareRule(0, 6000, 3),
    FareRule(6000, 12000, 4),
    FareRule(12000, 22000, 5),
    FareRule(22000, 32000, 6),
)

EXTENSION_START_M = 32000
EXTENSION_BASE_FARE_YUAN = 7
EXTENSION_STEP_M = 20000
EXTENSION_STEP_FARE_YUAN = 1


def normalize_distance(distance_m) -> int:
    """Validate a distance in meters and round it up to a whole meter.

    Raises:
        ValueError: if the value is not a finite, non-negative number.
    """
    if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)):
        raise ValueError("Distance must be a number of meters")
    if math.isnan(distance_m) or math.isinf(distance_m):
        raise ValueError("Distance must be a finite number")
    if distance_m < 0:
        raise ValueError("Distance cannot be negative")
    return int(math.ceil(distance_m))


class FareCalculator:
    """Maps a distance to a fare using banded rules and an extended tier."""

    def __init__(
        self,
        rules: Iterable[FareRule] = DEFAULT_FARE_RULES,
        extension_start_m: int = EXTENSION_START_M,
        extension_base_fare: int = EXTENSION_BASE_FARE_YUAN,
        extension_step_m: int = EXTENSION_STEP_M,
        extension_step_fare: int = EXTENSION_STEP_FARE_YUAN,
    ) -> None:
        self.rules: Tuple[FareRule, ...] = tuple(sorted(rules, key=lambda r: r.min_distance_m))
        self.extension_start_m = extension_start_m
        self.extension_base_fare = extension_base_fare
        self.extension_step_m = extension_step_m
        self.extension_step_fare = extension_step_fare

    def calculate(self, distance_m) -> int:
        """Return the fare in yuan for a distance in meters."""
        distance = normalize_distance(distance_m)
        for rule in self.rules:
            if rule.min_distance_m <= distance < rule.max_distance_m:
                return rule.fare_yuan
        if distance >= self.extension_start_m:
            excess = distance - self.extension_start_m
            # Any started block of extension_step_m beyond the start adds one step.
            steps = -((-excess) // self.extension_step_m)
            return self.extension_base_fare + int(steps) * self.extension_step_fare
        raise ValueError(f"No fare rule covers a distance of {distance} m")


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance) -> int:
    """Return the Beijing Subway fare in yuan for ``distance`` meters."""
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the door-to-door travel time in minutes.

    The estimate is the in-vehicle time at the average speed, plus an initial
    boarding wait, plus a fixed allowance for each line change.

    Args:
        distance: total distance in meters.
        transfer_count: number of line changes on the route.

    Returns:
        Estimated time in minutes, rounded to two decimals.
    """
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    meters = normalize_distance(distance)
    in_vehicle = (meters / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    total = INITIAL_WAIT_MINUTES + in_vehicle + transfer_count * TRANSFER_TIME_MINUTES
    return round(total, 2)
