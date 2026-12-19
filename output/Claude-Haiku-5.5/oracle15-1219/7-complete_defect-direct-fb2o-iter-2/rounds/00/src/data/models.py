"""Structured data model for battle records."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class GameRecord:
    """A battle record with 12 metadata fields."""
    game_id: int
    game_type: str
    player1_id: int
    player2_id: int
    start_time: int
    end_time: Optional[int]
    total_moves: int
    winner_id: Optional[int]
    move_sequence: str
    status: str
    result: str
    updated_at: int

    def moves_list(self):
        """Return the key move sequence as a list of move tokens."""
        return self.move_sequence.split() if self.move_sequence else []
