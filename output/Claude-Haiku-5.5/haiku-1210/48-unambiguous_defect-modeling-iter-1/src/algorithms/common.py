"""Shared grid helpers for generation, solving, validation and analysis.

Conventions
-----------
* A maze is a 2-D numpy array of dtype uint8: 0 = open path, 1 = wall.
* Every coordinate is a ``[row, column]`` pair of Python ints.
* Generated mazes are carved on a cell grid: cells sit at odd
  ``(row, col)`` positions and walls between cells sit at the even
  positions in between.
"""

from __future__ import annotations

from collections import deque
from typing import Dict, List, Sequence, Tuple

import numpy as np

Coord = Tuple[int, int]

MIN_MAZE_SIZE = 3
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_int_value(value) -> bool:
    """Return True for real integers (booleans are rejected)."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def normalize_size(size) -> Tuple[int, int]:
    """Convert a size specification to an odd ``(rows, cols)`` tuple.

    Raises:
        ValueError: for non-integer, non-positive or too small sizes.
    """
    if isinstance(size, (list, tuple)):
        if len(size) != 2:
            raise ValueError("size pair must contain exactly two values (rows, cols)")
        values = list(size)
        if not all(is_int_value(v) for v in values):
            raise ValueError("size values must be integers")
        rows, cols = int(values[0]), int(values[1])
    elif is_int_value(size):
        rows = cols = int(size)
    else:
        raise ValueError("size must be an integer or a (rows, cols) pair of integers")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {size!r}")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_SIZE} in each dimension, got ({rows}, {cols})"
        )
    if rows % 2 == 0:
        rows += 1
    if cols % 2 == 0:
        cols += 1
    return rows, cols


def normalize_point(point, shape: Tuple[int, int], name: str = "point") -> List[int]:
    """Validate a ``[row, col]`` point against a maze shape.

    Raises:
        ValueError: when the point is malformed or out of bounds.
    """
    rows, cols = shape
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)) or not isinstance(point, (list, tuple, np.ndarray)):
        raise ValueError(f"{name} must be a [row, column] pair")
    if len(point) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates, got {len(point)}")
    values: List[int] = []
    for value in point:
        if not is_int_value(value):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        values.append(int(value))
    row, col = values
    if not (0 <= row < rows and 0 <= col < cols):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape ({rows}, {cols})"
        )
    return [row, col]


def normalize_maze(maze_matrix) -> np.ndarray:
    """Convert input to a valid uint8 maze matrix.

    Raises:
        ValueError: with a descriptive message for any invalid matrix.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind == "f" and not np.all(np.isfinite(arr)):
        raise ValueError("maze matrix contains NaN or infinite values")
    unique = np.unique(arr)
    if not np.all(np.isin(unique, [0, 1])):
        raise ValueError(
            f"maze matrix values must be 0 (path) or 1 (wall), found {unique[:5].tolist()}"
        )
    return arr.astype(np.uint8)


def anchor_for_point(row: int, col: int) -> Coord:
    """Return the nearest odd (cell) position for a point."""

    def nearest_odd(value: int) -> int:
        if value % 2 == 1:
            return value
        if value > 0:
            return value - 1
        return 1

    return nearest_odd(row), nearest_odd(col)


def _span(a: int, b: int) -> List[int]:
    """Inclusive integer range from ``a`` to ``b`` in either direction."""
    if a == b:
        return [a]
    step = 1 if b > a else -1
    return list(range(a, b + step, step))


def connect_point_to_maze(maze: np.ndarray, point: Sequence[int]) -> None:
    """Open a corridor from ``point`` to the nearest cell so it joins the maze."""
    row, col = int(point[0]), int(point[1])
    anchor_row, anchor_col = anchor_for_point(row, col)
    for rr in _span(row, anchor_row):
        maze[rr, col] = 0
    for cc in _span(col, anchor_col):
        maze[anchor_row, cc] = 0
    maze[row, col] = 0


def open_neighbors(grid: List[List[int]], row: int, col: int):
    """Yield open (value 0) orthogonal neighbours of a cell in a Python grid."""
    n_rows = len(grid)
    n_cols = len(grid[0])
    for d_row, d_col in DIRECTIONS:
        nr, nc = row + d_row, col + d_col
        if 0 <= nr < n_rows and 0 <= nc < n_cols and grid[nr][nc] == 0:
            yield nr, nc


def bfs_distances(grid: List[List[int]], start: Coord) -> Dict[Coord, int]:
    """Breadth-first distances from ``start`` to every reachable open cell."""
    dist: Dict[Coord, int] = {start: 0}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        for nb in open_neighbors(grid, current[0], current[1]):
            if nb not in dist:
                dist[nb] = dist[current] + 1
                queue.append(nb)
    return dist


def farthest_from(grid: List[List[int]], start: Coord) -> Tuple[Coord, int]:
    """Return the reachable cell farthest from ``start`` and its distance."""
    dist = bfs_distances(grid, start)
    far_cell, far_dist = max(dist.items(), key=lambda kv: kv[1])
    return far_cell, far_dist


def farthest_point(maze: np.ndarray, start: Sequence[int]) -> List[int]:
    """Return ``[row, col]`` of the cell farthest from ``start``."""
    far_cell, _ = farthest_from(maze.tolist(), (int(start[0]), int(start[1])))
    return [far_cell[0], far_cell[1]]


def count_components(grid: List[List[int]]) -> Tuple[int, List[int]]:
    """Count connected open regions; returns (count, sizes)."""
    seen = set()
    sizes: List[int] = []
    for r, row in enumerate(grid):
        for c, value in enumerate(row):
            if value == 0 and (r, c) not in seen:
                region = bfs_distances(grid, (r, c))
                seen.update(region.keys())
                sizes.append(len(region))
    return len(sizes), sizes
