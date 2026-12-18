"""Fare and travel time calculation for the Beijing Subway."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class FareRule:
    """A distance band and its fare in yuan (upper bound inclusive)."""

    min_distance_km: float
    max_distance_km: float
    fare_yuan: int


FARE_RULES = (
    FareRule(0, 6, 3),
    FareRule(6, 12, 4),
    FareRule(12, 22, 5),
    FareRule(22, 32, 6),
)
EXTENSION_STEP_KM = 20
EXTENSION_FARE_YUAN = 1

AVERAGE_SPEED_KMH = 35.0
MINUTES_PER_TRANSFER = 5.0


def _validate_distance(distance_m):
    if isinstance(distance_m, bool) or not isinstance(distance_m, (int, float)):
        raise TypeError("distance must be a number of meters")
    if math.isnan(distance_m) or distance_m < 0:
        raise ValueError("distance must be a non-negative number of meters")


class FareCalculator:
    """Maps travel distance to a Beijing Subway fare.

    Attributes:
        round_up_fractional_km: If True, any fractional kilometre is rounded up
            before the fare band is looked up.
        rules: Tuple of FareRule objects, ordered by distance.
    """

    def __init__(self, round_up_fractional_km=True, rules=FARE_RULES):
        self.round_up_fractional_km = round_up_fractional_km
        self.rules = tuple(rules)

    def fare_for_distance(self, distance_m):
        """Return the fare in yuan for a distance given in meters."""
        _validate_distance(distance_m)
        km = distance_m / 1000.0
        if self.round_up_fractional_km:
            km = math.ceil(round(km, 9))
        for rule in self.rules:
            if km <= rule.max_distance_km:
                return rule.fare_yuan
        last = self.rules[-1]
        extra_units = math.ceil(round((km - last.max_distance_km) / EXTENSION_STEP_KM, 9))
        return last.fare_yuan + extra_units * EXTENSION_FARE_YUAN


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance):
    """Return the subway fare in yuan for ``distance`` meters."""
    return _DEFAULT_CALCULATOR.fare_for_distance(distance)


def calculate_estimated_time(distance, transfer_count):
    """Estimate travel time in minutes.

    Args:
        distance: Travel distance in meters.
        transfer_count: Number of line transfers.

    Returns:
        Estimated time in minutes as a float.
    """
    _validate_distance(distance)
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValueError("transfer_count must be a non-negative integer")
    travel_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return float(travel_minutes + transfer_count * MINUTES_PER_TRANSFER)
