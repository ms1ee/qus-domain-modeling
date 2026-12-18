"""Lightweight data model classes used by the analytics layer."""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class WinRateStatistic:
    game_type: str
    period_type: str
    period_label: str
    opponent_level: Optional[int]
    wins: int
    total_games: int
    win_rate: float


@dataclass
class MoveSequencePattern:
    sequence: str
    support: int
    game_type: str


@dataclass
class OpeningHeatmap:
    game_type: str
    ascii_rendering: str
    generated_at: float
    patterns: List[MoveSequencePattern] = field(default_factory=list)


@dataclass
class ExportFile:
    file_path: str
    format: str
    header_description: str
    exported_at: float
