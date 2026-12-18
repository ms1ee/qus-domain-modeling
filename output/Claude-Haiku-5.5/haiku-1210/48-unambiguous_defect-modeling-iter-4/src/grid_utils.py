"""Shared grid helpers: input checks, neighbour iteration, connectivity,
path reconstruction and the SearchResult container.

Maze encoding: 0 = open cell (path), 1 = wall. Coordinates are [row, column].
"""

import time
from collections import deque
from dataclasses import dataclass
from typing import List, Optional

import numpy as np

from config import OPEN

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Result of a single pathfinding run."""

    path: List[List[int]]
    nodes_explored: int
    search_time: float
    path_length: int
    found: bool = False
    error: Optional[str] = None


def check_matrix(maze_matrix) -> Optional[str]:
    """Return an error message if the object is not a usable 2-D numeric maze."""
    if maze_matrix is None:
        return "maze_matrix must not be None"
    if not isinstance(maze_matrix, np.ndarray):
        return f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
    if maze_matrix.dtype != np.bool_ and not np.issubdtype(maze_matrix.dtype, np.number):
        return f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}"
    return None


def parse_point(point, shape, name="point"):
    """Validate a [row, column] point against a matrix shape.

    Returns a tuple ``((row, col), None)`` on success or ``(None, message)``.
    """
    if point is None:
        return None, f"{name} must not be None"
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        return None, f"{name} must be a [row, column] pair"
    r, c = point
    for value in (r, c):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            return None, f"{name} coordinates must be integers, got {point!r}"
    r, c = int(r), int(c)
    rows, cols = shape
    if not (0 <= r < rows and 0 <= c < cols):
        return None, f"{name} [{r}, {c}] is out of bounds for maze of shape ({rows}, {cols})"
    return (r, c), None


def neighbors(maze_matrix, r, c):
    """Yield in-bounds open orthogonal neighbours of cell (r, c)."""
    rows, cols = maze_matrix.shape
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and maze_matrix[nr, nc] == OPEN:
            yield (nr, nc)


def count_components(maze_matrix) -> int:
    """Count connected regions formed by open cells (4-connectivity)."""
    rows, cols = maze_matrix.shape
    seen = np.zeros((rows, cols), dtype=bool)
    components = 0
    for r in range(rows):
        for c in range(cols):
            if maze_matrix[r, c] == OPEN and not seen[r, c]:
                components += 1
                seen[r, c] = True
                queue = deque([(r, c)])
                while queue:
                    cr, cc = queue.popleft()
                    for nr, nc in neighbors(maze_matrix, cr, cc):
                        if not seen[nr, nc]:
                            seen[nr, nc] = True
                            queue.append((nr, nc))
    return components


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate matrix and endpoints for solving.

    Returns ``(start, end, error)`` where start/end are (row, col) tuples.
    """
    err = check_matrix(maze_matrix)
    if err is not None:
        return None, None, err
    start, err = parse_point(start_point, maze_matrix.shape, "start_point")
    if err is not None:
        return None, None, err
    end, err = parse_point(end_point, maze_matrix.shape, "end_point")
    if err is not None:
        return None, None, err
    if maze_matrix[start] != OPEN:
        return None, None, f"start_point {list(start)} is a wall"
    if maze_matrix[end] != OPEN:
        return None, None, f"end_point {list(end)} is a wall"
    return start, end, None


def reconstruct_path(parents, end):
    """Rebuild the [row, col] path from start to end using parent links."""
    path = []
    node = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def make_result(found, parents, end, explored, start_time):
    """Build a SearchResult from search bookkeeping."""
    elapsed = time.perf_counter() - start_time
    path = reconstruct_path(parents, end) if found else []
    return SearchResult(
        path=path,
        nodes_explored=int(explored),
        search_time=float(elapsed),
        path_length=len(path) - 1 if path else 0,
        found=bool(found),
        error=None if found else "no path exists between start_point and end_point",
    )
