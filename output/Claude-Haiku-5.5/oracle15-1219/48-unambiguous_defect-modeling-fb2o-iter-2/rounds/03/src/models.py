"""Lightweight data containers shared across modules."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Tuple


@dataclass
class SearchResult:
    """Result of a single pathfinding run."""

    path: List[Tuple[int, int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
