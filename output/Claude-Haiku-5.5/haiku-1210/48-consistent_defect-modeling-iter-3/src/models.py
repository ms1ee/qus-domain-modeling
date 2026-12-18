"""Lightweight result data structures shared across modules."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np


@dataclass
class GenerationResult:
    """Output of a maze generation algorithm."""

    maze_matrix: np.ndarray
    generation_time: float
    start_point: List[int]
    end_point: List[int]
    algorithm: str = ""


@dataclass
class SearchResult:
    """Output of a pathfinding algorithm.

    ``path`` is the continuous solution path from start to end (list of [row, col]).
    ``visit_order`` contains every node in the order it was visited.
    """

    path: List[List[int]]
    nodes_explored: int
    search_time: float
    path_length: int
    found: bool = False
    visit_order: List[List[int]] = field(default_factory=list)
    peak_memory_entries: int = 0
    error: Optional[str] = None

    @classmethod
    def failure(cls, error: str) -> "SearchResult":
        """Build an empty, unsuccessful result carrying an error message."""
        return cls(
            path=[],
            nodes_explored=0,
            search_time=0.0,
            path_length=0,
            found=False,
            visit_order=[],
            peak_memory_entries=0,
            error=error,
        )


@dataclass
class ValidationResult:
    """Outcome of maze validation."""

    is_valid: bool
    error_messages: List[str] = field(default_factory=list)
