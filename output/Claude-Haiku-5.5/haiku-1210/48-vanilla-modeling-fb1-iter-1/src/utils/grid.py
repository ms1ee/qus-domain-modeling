"""Grid utilities shared by the generators, solvers, validators and analysis code.

Coordinate convention: every coordinate is a [row, column] pair of Python ints.
Maze matrices use 0 for open paths and 1 for walls.
"""

from __future__ import annotations

import numbers
from collections import deque
from typing import Any, List, Tuple

import numpy as np

NEIGHBOR_OFFSETS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_integer(value: Any) -> bool:
    """Return True for integer-like values (Python or NumPy), excluding bool."""
    return isinstance(value, numbers.Integral) and not isinstance(value, bool)


def normalize_point(point: Any, name: str = "point") -> Tuple[int, int]:
    """Convert a [row, col] sequence into a tuple of Python ints.

    Raises:
        ValueError: if the point is not a sequence of exactly two integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None; expected [row, col]")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence [row, col], got {type(point).__name__}")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(
            f"{name} must be a sequence [row, col], got {type(point).__name__}"
        ) from exc
    if len(items) != 2:
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, col], got {len(items)} values"
        )
    if not all(is_integer(v) for v in items):
        raise ValueError(f"{name} coordinates must be integers, got {items}")
    return int(items[0]), int(items[1])


def coerce_binary_maze(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return a uint8 copy with values 0/1.

    Raises:
        ValueError: with a descriptive message when the matrix is invalid.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise ValueError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
        )
    is_numeric = np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_
    if not is_numeric:
        raise ValueError(
            f"maze_matrix contains non-numeric data (dtype {maze_matrix.dtype})"
        )
    if not np.isin(maze_matrix, (0, 1)).all():
        raise ValueError("maze_matrix contains values other than 0 (path) and 1 (wall)")
    return maze_matrix.astype(np.uint8)


def open_neighbors(open_mask: np.ndarray, row: int, col: int) -> List[Tuple[int, int]]:
    """Return the 4-connected neighbours of (row, col) that are open."""
    rows, cols = open_mask.shape
    result: List[Tuple[int, int]] = []
    for dr, dc in NEIGHBOR_OFFSETS:
        nr, nc = row + dr, col + dc
        if 0 <= nr < rows and 0 <= nc < cols and open_mask[nr, nc]:
            result.append((nr, nc))
    return result


def bfs_distances(open_mask: np.ndarray, start: Tuple[int, int]) -> np.ndarray:
    """Return a matrix of shortest step distances from start (-1 if unreachable)."""
    dist = np.full(open_mask.shape, -1, dtype=np.int64)
    sr, sc = start
    dist[sr, sc] = 0
    queue = deque([(sr, sc)])
    while queue:
        r, c = queue.popleft()
        for nr, nc in open_neighbors(open_mask, r, c):
            if dist[nr, nc] < 0:
                dist[nr, nc] = dist[r, c] + 1
                queue.append((nr, nc))
    return dist


def count_components(open_mask: np.ndarray) -> int:
    """Count the number of 4-connected regions made of open cells."""
    rows, cols = open_mask.shape
    seen = np.zeros(open_mask.shape, dtype=bool)
    components = 0
    for r in range(rows):
        for c in range(cols):
            if open_mask[r, c] and not seen[r, c]:
                components += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    cr, cc = queue.popleft()
                    for nr, nc in open_neighbors(open_mask, cr, cc):
                        if not seen[nr, nc]:
                            seen[nr, nc] = True
                            queue.append((nr, nc))
    return components
