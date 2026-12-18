"""Fare calculation based on the Beijing Subway fare structure.

Fare structure (distance measured in kilometers, rounded up when
``rounding_mode`` is ``"ceil"``):

* 0-6 km: 3 yuan
* 6-12 km: 4 yuan
* 12-22 km: 5 yuan
* 22-32 km: 6 yuan
* Over 32 km: 6 yuan plus 1 yuan for every additional 20 km (or part thereof)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

EXTENSION_STEP_KM: float = 20.0
EXTENSION_STEP_FARE: int = 1
AVERAGE_SPEED_KMH: float = 35.0
TRANSFER_TIME_MINUTES: float = 4.0


@dataclass(frozen=True)
class FareRule:
    """A distance band and its corresponding fare.

    Attributes:
        min_distance_km: Lower bound of the band (exclusive, except for the first band).
        max_distance_km: Upper bound of the band (inclusive).
        fare_yuan: Fare in yuan for distances in this band.
    """

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


DEFAULT_FARE_RULES: tuple[FareRule, ...] = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)


class FareCalculator:
    """Maps travelled distance to a fare according to the fare rules."""

    VALID_ROUNDING_MODES = ("ceil", "exact")

    def __init__(
        self,
        rounding_mode: str = "ceil",
        rules: Optional[tuple[FareRule, ...]] = None,
    ) -> None:
        if rounding_mode not in self.VALID_ROUNDING_MODES:
            raise ValueError(f"Unsupported rounding mode: {rounding_mode}")
        self.rounding_mode = rounding_mode
        self.rules: tuple[FareRule, ...] = tuple(rules) if rules else DEFAULT_FARE_RULES

    def calculate(self, distance_meters: float) -> int:
        """Return the fare in yuan for a distance given in meters.

        Raises:
            TypeError: If the distance is not a real number.
            ValueError: If the distance is negative or not finite.
        """
        if isinstance(distance_meters, bool) or not isinstance(distance_meters, (int, float)):
            raise TypeError("Distance must be a number of meters")
        if math.isnan(distance_meters) or math.isinf(distance_meters):
            raise ValueError("Distance must be a finite number")
        if distance_meters < 0:
            raise ValueError("Distance must not be negative")

        km = distance_meters / 1000.0
        # Ceiling rounding: any fraction of a kilometer counts as a full kilometer.
        effective_km = math.ceil(km) if self.rounding_mode == "ceil" else km

        for rule in self.rules:
            if effective_km <= rule.max_distance_km:
                return rule.fare_yuan

        last_rule = self.rules[-1]
        over_km = effective_km - last_rule.max_distance_km
        steps = math.ceil(over_km / EXTENSION_STEP_KM)
        return last_rule.fare_yuan + steps * EXTENSION_STEP_FARE


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance: float) -> int:
    """Compute the subway fare in yuan for a distance in meters."""
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes (average speed plus transfer time).
    """
    if distance < 0:
        raise ValueError("Distance must not be negative")
    if transfer_count < 0:
        raise ValueError("Transfer count must not be negative")
    km = distance / 1000.0
    travel_minutes = km / AVERAGE_SPEED_KMH * 60.0
    return float(travel_minutes + transfer_count * TRANSFER_TIME_MINUTES)
