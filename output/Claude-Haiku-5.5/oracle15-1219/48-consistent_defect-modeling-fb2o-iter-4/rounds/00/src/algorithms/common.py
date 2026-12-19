"""Shared helpers for maze generators, solvers and the validator.

Conventions
-----------
* Maze matrices are 2-D numpy arrays where ``0`` is an open passage and
  ``1`` is a wall.
* Coordinates are ``(row, column)`` pairs. Public outputs use ``[row, column]``.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Deque, Dict, Iterator, List, Optional, Tuple

import numpy as np

Coord = Tuple[int, int]
NEIGHBOR_OFFSETS: Tuple[Coord, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a pathfinding run."""

    path: List[Coord] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found_solution: bool = False
    visited_order: List[Coord] = field(default_factory=list)
    peak_frontier_size: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert the result into a plain dictionary."""
        return {
            "found_solution": self.found_solution,
            "path": [list(coord) for coord in self.path],
            "explored_nodes_count": self.nodes_explored,
            "search_time": self.search_time,
            "path_length": self.path_length,
            "visited_order": [list(coord) for coord in self.visited_order],
            "peak_frontier_size": self.peak_frontier_size,
            "error": self.error,
        }


def to_grid(maze_matrix: Any) -> np.ndarray:
    """Convert input into a validated 2-D numeric numpy array."""
    if maze_matrix is None:
        raise ValueError("Maze matrix is None.")
    if isinstance(maze_matrix, (str, bytes)):
        raise ValueError("Maze matrix must be a numeric 2-D array, not a string.")
    try:
        grid = np.asarray(maze_matrix)
    except Exception as exc:  # numpy raises several exception types for ragged input
        raise ValueError(f"Maze matrix cannot be converted to an array: {exc}") from exc
    if grid.size == 0:
        raise ValueError("Maze matrix is empty.")
    if grid.dtype.kind not in "biuf":
        raise ValueError(f"Maze matrix must be numeric, got dtype {grid.dtype}.")
    if grid.ndim != 2:
        raise ValueError(f"Maze matrix must be 2-dimensional, got {grid.ndim} dimension(s).")
    return grid


def parse_point(point: Any, name: str, shape: Tuple[int, int]) -> Coord:
    """Validate a [row, column] point against a matrix shape."""
    if point is None:
        raise ValueError(f"{name} must not be None.")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, column] pair.")
    try:
        values = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair.") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {len(values)}.")
    coords: List[int] = []
    for value in values:
        if isinstance(value, (bool, np.bool_)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}.")
        if isinstance(value, (int, np.integer)):
            coords.append(int(value))
        elif isinstance(value, (float, np.floating)) and float(value).is_integer():
            coords.append(int(value))
        else:
            raise ValueError(f"{name} coordinates must be integers, got {value!r}.")
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for a maze of shape ({rows}, {cols})."
        )
    return row, col


def prepare_search(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[np.ndarray, np.ndarray, Coord, Coord]:
    """Validate solver inputs.

    Returns ``(grid, open_mask, start, end)``. Raises ``ValueError`` on bad input.
    """
    grid = to_grid(maze_matrix)
    start = parse_point(start_point, "Start point", grid.shape)
    end = parse_point(end_point, "End point", grid.shape)
    open_mask = grid == 0
    if not open_mask[start]:
        raise ValueError(f"Start point {list(start)} is a wall.")
    if not open_mask[end]:
        raise ValueError(f"End point {list(end)} is a wall.")
    return grid, open_mask, start, end


def open_neighbors(node: Coord, open_mask: np.ndarray) -> Iterator[Coord]:
    """Yield open 4-connected neighbours of a node in up, down, left, right order."""
    row, col = node
    rows, cols = open_mask.shape
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and open_mask[n_row, n_col]:
            yield (n_row, n_col)


def reconstruct_path(parent: Dict[Coord, Optional[Coord]], end: Coord) -> List[Coord]:
    """Build the start-to-end path from parent links."""
    path: List[Coord] = []
    node: Optional[Coord] = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def reachable(open_mask: np.ndarray, start: Coord, end: Coord) -> bool:
    """Return True if ``end`` can be reached from ``start`` through open cells."""
    if start == end:
        return True
    seen = {start}
    queue: Deque[Coord] = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in open_neighbors(node, open_mask):
            if neighbor == end:
                return True
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return False


def count_open_components(open_mask: np.ndarray) -> int:
    """Count connected components of open cells."""
    seen = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    for row, col in np.argwhere(open_mask):
        start = (int(row), int(col))
        if seen[start]:
            continue
        components += 1
        seen[start] = True
        stack = [start]
        while stack:
            node = stack.pop()
            for neighbor in open_neighbors(node, open_mask):
                if not seen[neighbor]:
                    seen[neighbor] = True
                    stack.append(neighbor)
    return components
