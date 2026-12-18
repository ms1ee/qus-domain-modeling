"""Shared helpers and data structures for maze generation and solving.

Conventions used throughout the project:
- Maze matrices are 2D numpy arrays with dtype uint8; 1 is a wall, 0 is open.
- Coordinates are [row, column] pairs.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from numbers import Integral
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

WALL: int = 1
OPEN: int = 0
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a single pathfinding run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False


def to_coordinate(point: Any, name: str = "point") -> Tuple[int, int]:
    """Convert a [row, column] pair into a tuple of Python ints.

    Raises ValueError with a descriptive message for malformed input.
    """
    if point is None:
        raise ValueError(f"{name} is None; expected a [row, column] pair")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    values = []
    for item in point:
        if isinstance(item, bool) or not isinstance(item, Integral):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
        values.append(int(item))
    return values[0], values[1]


def normalize_maze(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises ValueError with a descriptive message when the input is invalid.
    """
    if maze_matrix is None:
        raise ValueError("Maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - report any conversion problem
        raise ValueError(f"Maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("Maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"Maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype != bool and not np.issubdtype(arr.dtype, np.number):
        raise ValueError(f"Maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("Maze matrix values must be only 0 (open) or 1 (wall)")
    return arr.astype(np.uint8)


def check_point(maze: np.ndarray, point: Any, name: str = "point") -> Tuple[int, int]:
    """Validate that a coordinate lies inside the maze and on an open cell."""
    row, col = to_coordinate(point, name)
    rows, cols = maze.shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for a maze of size {rows}x{cols}"
        )
    if maze[row, col] != OPEN:
        raise ValueError(f"{name} {[row, col]} is a wall, not an open cell")
    return row, col


def open_neighbors(maze: np.ndarray, cell: Tuple[int, int]) -> List[Tuple[int, int]]:
    """Return the in-bounds, open 4-neighbours of a cell."""
    rows, cols = maze.shape
    row, col = cell
    result: List[Tuple[int, int]] = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == OPEN:
            result.append((n_row, n_col))
    return result


def bfs_distances(maze: np.ndarray, start: Tuple[int, int]) -> np.ndarray:
    """Return step distances from ``start`` to every cell (-1 if unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for neighbour in open_neighbors(maze, current):
            if dist[neighbour] < 0:
                dist[neighbour] = dist[current] + 1
                queue.append(neighbour)
    return dist


def is_connected(maze: np.ndarray) -> bool:
    """True when all open cells form a single region and at least one exists."""
    open_cells = np.argwhere(maze == OPEN)
    if len(open_cells) == 0:
        return False
    first = (int(open_cells[0][0]), int(open_cells[0][1]))
    dist = bfs_distances(maze, first)
    return bool(np.all(dist[maze == OPEN] >= 0))


def reconstruct_path(
    parent: Dict[Tuple[int, int], Tuple[int, int]],
    start: Tuple[int, int],
    end: Tuple[int, int],
) -> List[Tuple[int, int]]:
    """Rebuild the start-to-end path from a parent mapping."""
    path = [end]
    while path[-1] != start:
        path.append(parent[path[-1]])
    path.reverse()
    return path


def to_path_list(cells: Sequence[Tuple[int, int]]) -> List[List[int]]:
    """Convert tuple coordinates into [row, column] lists."""
    return [[int(row), int(col)] for row, col in cells]
