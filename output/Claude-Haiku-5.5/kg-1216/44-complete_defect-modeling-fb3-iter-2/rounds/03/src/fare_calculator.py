"""Fare calculation based on the Beijing Subway fare structure."""
import math
from dataclasses import dataclass
from typing import Tuple


@dataclass(frozen=True)
class FareRule:
    """A half-open distance band [start_km, end_km) and its fare in yuan."""

    start_km: float
    end_km: float
    fare_yuan: int


# Basic fare table: [0,6) km 3 yuan, [6,12) km 4 yuan, [12,22) km 5 yuan, [22,32) km 6 yuan.
FARE_RULES: Tuple[FareRule, ...] = (
    FareRule(0.0, 6.0, 3),
    FareRule(6.0, 12.0, 4),
    FareRule(12.0, 22.0, 5),
    FareRule(22.0, 32.0, 6),
)

# Extended fare: from 32 km on, +1 yuan for every started 20 km block past 32 km.
EXTENSION_START_KM = 32.0
EXTENSION_INTERVAL_KM = 20.0
EXTENSION_FARE_YUAN = 1

# Travel-time model used for the estimated time.
AVERAGE_SPEED_KMH = 35.0
TRANSFER_TIME_MINUTES = 5.0


def ceil_km(distance_meters: float) -> int:
    """Convert meters to whole kilometers, rounding any fractional kilometer up."""
    if distance_meters < 0:
        raise ValueError("distance must be non-negative")
    return math.ceil(distance_meters / 1000.0)


def Sum_money(distance: float) -> int:
    """Return the subway fare in yuan for a travelled distance in meters.

    Bands are half-open on the actual distance: a trip of exactly 6 km enters
    the 6-12 km band. Beyond 32 km, one extra yuan is added for every started
    20 km block past 32 km, with the fractional part rounded up.
    """
    try:
        meters = float(distance)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid distance: {distance!r}") from exc
    if math.isnan(meters) or math.isinf(meters):
        raise ValueError("distance must be a finite number")
    if meters < 0:
        raise ValueError("distance must be non-negative")

    km = meters / 1000.0
    for rule in FARE_RULES:
        if km < rule.end_km:
            return rule.fare_yuan

    base = FARE_RULES[-1].fare_yuan
    extra_blocks = math.ceil((km - EXTENSION_START_KM) / EXTENSION_INTERVAL_KM)
    return base + extra_blocks * EXTENSION_FARE_YUAN


def calculate_estimated_time(distance: float, transfer_count: int) -> float:
    """Estimate travel time in minutes from distance (meters) and transfers."""
    if distance < 0:
        raise ValueError("distance must be non-negative")
    if transfer_count < 0:
        raise ValueError("transfer count must be non-negative")
    riding_minutes = (distance / 1000.0) / AVERAGE_SPEED_KMH * 60.0
    return riding_minutes + transfer_count * TRANSFER_TIME_MINUTES
