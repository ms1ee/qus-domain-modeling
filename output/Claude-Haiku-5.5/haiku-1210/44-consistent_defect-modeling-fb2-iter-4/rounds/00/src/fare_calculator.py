"""
Fare calculation for the Beijing Subway.

Tier rules (distances in meters, ceiling-rounded to whole meters first):
  - Basic / progressive tiers use left-closed, right-open intervals:
      [0, 6000) -> 3 yuan, [6000, 12000) -> 4 yuan,
      [12000, 22000) -> 5 yuan, [22000, 32000) -> 6 yuan
  - Boundary values listed explicitly in the PRD take precedence:
      6000 m -> 3 yuan, 12000 m -> 4 yuan, 22000 m -> 6 yuan, 32000 m -> 6 yuan
  - Extended tier (over 32 km): 7 yuan, +1 yuan for every further 20 km,
    i.e. [32000, 52000) -> 7 yuan, [52000, 72000) -> 8 yuan, ...
"""

import math
from dataclasses import dataclass

MINUTES_PER_KM = 1.5
MINUTES_PER_TRANSFER = 5.0

EXTENDED_START_METERS = 32000
EXTENDED_BASE_FARE = 7
EXTENDED_STEP_METERS = 20000


@dataclass(frozen=True)
class FareTier:
    """A distance band and the fare charged within it."""

    min_distance_meters: float
    max_distance_meters: float   # exclusive upper bound
    fare_yuan: int


@dataclass(frozen=True)
class Fare:
    """A computed fare amount."""

    amount_yuan: int

    def __str__(self):
        return f"Fare: {self.amount_yuan} yuan"


DEFAULT_TIERS = (
    FareTier(0, 6000, 3),
    FareTier(6000, 12000, 4),
    FareTier(12000, 22000, 5),
    FareTier(22000, 32000, 6),
)

# Exact boundary values specified explicitly in the PRD.
DEFAULT_BOUNDARY_FARES = {6000: 3, 12000: 4, 22000: 6, 32000: 6}


class FareCalculator:
    """Maps a travelled distance in meters to a fare in yuan."""

    def __init__(self, tiers=DEFAULT_TIERS, boundary_fares=None,
                 extended_start=EXTENDED_START_METERS,
                 extended_base_fare=EXTENDED_BASE_FARE,
                 extended_step_meters=EXTENDED_STEP_METERS):
        self.tiers = list(tiers)
        self.boundary_fares = dict(DEFAULT_BOUNDARY_FARES if boundary_fares is None
                                   else boundary_fares)
        self.extended_start = extended_start
        self.extended_base_fare = extended_base_fare
        self.extended_step_meters = extended_step_meters

    def calculate(self, distance_meters):
        """Return the fare (int yuan) for a distance in meters."""
        if distance_meters is None or not math.isfinite(distance_meters):
            raise ValueError(f"Invalid distance: {distance_meters}")
        if distance_meters < 0:
            raise ValueError(f"Distance must be non-negative, got {distance_meters}")

        # Ceiling rounding for fractional distances.
        distance = math.ceil(distance_meters)

        if distance in self.boundary_fares:
            return self.boundary_fares[distance]
        if distance > self.extended_start:
            extra_steps = (distance - self.extended_start) // self.extended_step_meters
            return self.extended_base_fare + extra_steps
        for tier in self.tiers:
            if tier.min_distance_meters <= distance < tier.max_distance_meters:
                return tier.fare_yuan
        # Fallback for distances at the very top of the last tier.
        return self.tiers[-1].fare_yuan


_DEFAULT_CALCULATOR = FareCalculator()


def Sum_money(distance):
    """
    Calculate the subway fare for a distance.

    Args:
        distance: travelled distance in meters.

    Returns:
        Fare amount in yuan (int).
    """
    return _DEFAULT_CALCULATOR.calculate(distance)


def calculate_estimated_time(distance, transfer_count):
    """
    Estimate travel time in minutes.

    Args:
        distance: travelled distance in meters.
        transfer_count: number of line transfers.

    Returns:
        Estimated time in minutes (float), about 1.5 min per km plus 5 min per transfer.
    """
    if distance < 0 or transfer_count < 0:
        raise ValueError("Distance and transfer count must be non-negative")
    return (distance / 1000.0) * MINUTES_PER_KM + transfer_count * MINUTES_PER_TRANSFER
