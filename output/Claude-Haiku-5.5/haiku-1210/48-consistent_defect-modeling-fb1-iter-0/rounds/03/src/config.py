"""Configuration management for the maze generation and solving project."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

DEFAULT_MAZE_SIZE: int = 21
DEFAULT_DFS_START_POINT: List[int] = [0, 0]
DEFAULT_PRIM_START_POINT: List[int] = [1, 1]
DEFAULT_ALGORITHMS: List[str] = ["dfs", "bfs", "astar"]
DEFAULT_ITERATIONS: int = 5
SUPPORTED_GENERATORS = ("dfs", "prim")
SUPPORTED_SOLVERS = ("dfs", "bfs", "astar")


@dataclass
class Config:
    """Holds default settings used across the project."""

    default_size: int = DEFAULT_MAZE_SIZE
    default_start_point: List[int] = field(
        default_factory=lambda: list(DEFAULT_DFS_START_POINT)
    )
    default_iterations: int = DEFAULT_ITERATIONS

    def validate(self) -> None:
        """Raise ValueError when the configuration is inconsistent."""
        if isinstance(self.default_size, bool) or not isinstance(self.default_size, int):
            raise TypeError("default_size must be an integer")
        if self.default_size < 3:
            raise ValueError("default_size must be at least 3")
        if len(self.default_start_point) != 2:
            raise ValueError("default_start_point must contain [row, column]")
        if self.default_iterations < 1:
            raise ValueError("default_iterations must be at least 1")


def default_start_for(algorithm: str) -> List[int]:
    """Return the default start point for a generation algorithm."""
    if str(algorithm).lower() == "prim":
        return list(DEFAULT_PRIM_START_POINT)
    return list(DEFAULT_DFS_START_POINT)
