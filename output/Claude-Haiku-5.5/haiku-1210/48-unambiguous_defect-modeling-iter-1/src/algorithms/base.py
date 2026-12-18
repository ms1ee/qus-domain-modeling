"""Base classes and helpers shared by all pathfinding solvers."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from algorithms.common import Coord, normalize_maze, normalize_point


@dataclass
class PathResult:
    """Result of a pathfinding run.

    Attributes:
        path: list of ``[row, col]`` coordinates from start to end (empty if not found).
        nodes_explored: number of nodes expanded during the search.
        search_time: elapsed search time in seconds.
        path_length: number of steps in the path (``len(path) - 1``).
        found: whether a path was found.
    """

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False


def prepare_inputs(maze_matrix, start_point, end_point):
    """Validate a maze and its endpoints. Returns (maze, start, end)."""
    maze = normalize_maze(maze_matrix)
    start = normalize_point(start_point, maze.shape, "start_point")
    end = normalize_point(end_point, maze.shape, "end_point")
    if maze[start[0], start[1]] != 0:
        raise ValueError(f"start_point {start} is a wall cell")
    if maze[end[0], end[1]] != 0:
        raise ValueError(f"end_point {end} is a wall cell")
    return maze, start, end


def reconstruct_path(parent: Dict[Coord, Coord], start: Coord, end: Coord) -> List[Coord]:
    """Walk parent links from ``end`` back to ``start``."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return path


class PathSolver(ABC):
    """Abstract pathfinding solver."""

    name = "base"

    def __init__(self) -> None:
        self.start_point: Optional[List[int]] = None
        self.end_point: Optional[List[int]] = None

    def solve(self, maze_matrix, start_point, end_point) -> PathResult:
        """Find a path from ``start_point`` to ``end_point``."""
        maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)
        self.start_point = start
        self.end_point = end
        grid = maze.tolist()
        began = time.perf_counter()
        nodes, explored = self._search(grid, (start[0], start[1]), (end[0], end[1]))
        elapsed = time.perf_counter() - began
        if nodes is None:
            return PathResult(path=[], nodes_explored=explored, search_time=elapsed,
                              path_length=0, found=False)
        return PathResult(
            path=[[r, c] for r, c in nodes],
            nodes_explored=explored,
            search_time=elapsed,
            path_length=len(nodes) - 1,
            found=True,
        )

    @abstractmethod
    def _search(self, grid: List[List[int]], start: Coord,
                end: Coord) -> Tuple[Optional[List[Coord]], int]:
        """Return (path nodes or None, number of explored nodes)."""


def visit_matrix(visited: Sequence[Sequence[bool]]) -> np.ndarray:
    """Convert a boolean visit table into a uint8 numpy matrix."""
    return np.array(visited, dtype=np.uint8)
