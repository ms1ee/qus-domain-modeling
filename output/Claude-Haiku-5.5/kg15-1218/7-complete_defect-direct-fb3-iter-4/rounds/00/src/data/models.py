"""Structured data models for battle records."""

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class GameRecord:
    """Battle metadata record containing 12 fields."""

    game_id: int
    game_type: str
    player1_id: int
    player2_id: int
    start_time: int
    end_time: Optional[int]
    total_moves: int
    winner_id: Optional[int]
    result_type: Optional[str]
    move_sequence: str
    status: str
    created_at: int

    @classmethod
    def from_row(cls, row: Dict[str, Any]) -> "GameRecord":
        """Build a record from a database row dictionary."""
        return cls(**{name: row[name] for name in cls.__dataclass_fields__})
