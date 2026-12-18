"""Shared solver infrastructure: result container and template base class."""

import time
from dataclasses import dataclass, field

from maze_validator import (
    OPEN_VALUE,
    in_bounds,
    normalize_matrix,
    parse_coordinate,
)


@dataclass
class SolveResult:
    """Result of a single search.

    Attributes:
        path: list of [row, column] coordinates from start to end (empty if not found).
        nodes_explored: number of nodes expanded by the search.
        search_time: elapsed search time in seconds.
        path_length: number of coordinates in the path (0 if not found).
        found: True when a path was found.
    """

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False


def reconstruct_path(parent, end):
    """Rebuild a path from a parent map as a list of (row, col) tuples."""
    path = []
    current = end
    while current is not None:
        path.append(current)
        current = parent[current]
    path.reverse()
    return path


class BaseSolver:
    """Template for maze solvers. Subclasses implement _search."""

    name = "base"

    def solve(self, maze_matrix, start_point, end_point):
        """Run the search and return a SolveResult.

        Raises:
            ValueError: for invalid matrices or coordinates.
        """
        arr, errors = normalize_matrix(maze_matrix)
        if errors:
            raise ValueError("; ".join(errors))
        start = parse_coordinate(start_point, "start_point")
        end = parse_coordinate(end_point, "end_point")
        for label, cell in (("start_point", start), ("end_point", end)):
            if not in_bounds(cell, arr.shape):
                raise ValueError(f"{label} {list(cell)} is out of bounds for maze of shape {arr.shape}")
            if arr[cell] != OPEN_VALUE:
                raise ValueError(f"{label} {list(cell)} is a wall cell")

        started = time.perf_counter()
        cells, explored = self._search(arr, start, end)
        elapsed = time.perf_counter() - started

        path = [[row, col] for row, col in cells]
        return SolveResult(
            path=path,
            nodes_explored=int(explored),
            search_time=float(elapsed),
            path_length=len(path),
            found=bool(path),
        )

    def _search(self, maze, start, end):
        """Return (list of (row, col) tuples, nodes explored)."""
        raise NotImplementedError
