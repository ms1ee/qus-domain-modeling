"""Fare calculation based on the Beijing Subway fare structure.

Distances are converted to kilometers and rounded UP to whole kilometers
(ceiling rounding for fractional distances). The rounded value is then mapped
onto half-open fare bands:
    [0, 6) km: 3 yuan, [6, 12) km: 4 yuan, [12, 22) km: 5 yuan, [22, 32) km: 6 yuan.
    From 32 km on: 6 yuan plus 1 yuan for every started 20 km beyond 32 km.
"""

import math
from dataclasses import dataclass

METERS_PER_KM = 1000.0
AVERAGE_SPEED_KMH = 35.0
BOARDING_MINUTES = 2.0
TRANSFER_MINUTES = 5.0


@dataclass(frozen=True)
class FareTier:
    """A distance band in whole km (lower bound inclusive, upper bound exclusive) and its fare in yuan."""

    min_km: float
    max_km: float
    fare: int


DEFAULT_FARE_TIERS = (
    FareTier(0.0, 6.0, 3),
    FareTier(6.0, 12.0, 4),
    FareTier(12.0, 22.0, 5),
    FareTier(22.0, 32.0, 6),
)


class FareCalculator:
    """Maps travel distances to fares using tiers and an extension rule."""

    def __init__(self, tiers=DEFAULT_FARE_TIERS, extension_threshold_km: float = 32.0,
                 extension_step_km: float = 20.0, extension_increment_yuan: int = 1) -> None:
        tier_list = sorted(tiers, key=lambda tier: tier.min_km)
        if not tier_list:
            raise ValueError("at least one fare tier is required")
        if extension_step_km <= 0:
            raise ValueError("extension step must be positive")
        self.tiers = tuple(tier_list)
        self.extension_threshold_km = extension_threshold_km
        self.extension_step_km = extension_step_km
        self.extension_increment_yuan = extension_increment_yuan

    def fare_for_km(self, distance_km: float) -> int:
        """Return the fare in yuan for a distance given in kilometers.

        The distance is rounded up to whole kilometers before the fare is looked up.
        """
        if isinstance(distance_km, bool) or not isinstance(distance_km, (int, float)):
            raise TypeError("distance must be a number")
        if math.isnan(distance_km) or distance_km < 0:
            raise ValueError("distance must be a non-negative number")

        km = math.ceil(round(distance_km, 9))

        if km >= self.extension_threshold_km:
            base_fare = self.tiers[-1].fare
            excess = km - self.extension_threshold_km
            steps = math.ceil(excess / self.extension_step_km)
            return int(base_fare + steps * self.extension_increment_yuan)

        for tier in self.tiers:
            if tier.min_km <= km < tier.max_km:
                return tier.fare
        return self.tiers[0].fare

    def fare_for_meters(self, distance_meters: float) -> int:
        """Return the fare in yuan for a distance given in meters."""
        if isinstance(distance_meters, bool) or not isinstance(distance_meters, (int, float)):
            raise TypeError("distance must be a number")
        return self.fare_for_km(distance_meters / METERS_PER_KM)


DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance) -> int:
    """Return the subway fare in yuan for a distance in meters."""
    return DEFAULT_CALCULATOR.fare_for_meters(distance)


def calculate_estimated_time(distance, transfer_count) -> float:
    """Estimate the travel time in minutes.

    Args:
        distance: Travelled distance in meters.
        transfer_count: Number of transfers on the route.

    Returns:
        Estimated travel time in minutes, rounded to two decimals.
    """
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer count must be non-negative")
    travel = (distance / METERS_PER_KM) / AVERAGE_SPEED_KMH * 60.0
    total = travel + BOARDING_MINUTES + transfer_count * TRANSFER_MINUTES
    return round(total, 2)
