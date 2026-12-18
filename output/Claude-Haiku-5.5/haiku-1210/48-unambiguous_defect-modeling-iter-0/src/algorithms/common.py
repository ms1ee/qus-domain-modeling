"""Shared helpers for generators, solvers, validators and utilities.

Maze encoding: a 2-D numpy array where 0 marks an open cell (path) and
1 marks a wall. All coordinates are [row, column].
"""

from __future__ import annotations

import time  # noqa: F401  (re-exported convenience for solvers)
from collections import deque
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

WALL = 1
OPEN = 0
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))
Point = Tuple[int, int]


def check_maze_matrix(maze_matrix: Any) -> List[str]:
    """Return a list of human-readable errors for a maze matrix (empty if valid)."""
    if maze_matrix is None:
        return ["maze matrix is None"]
    if not isinstance(maze_matrix, np.ndarray):
        return [f"maze matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"]
    if maze_matrix.size == 0:
        return ["maze matrix is empty"]
    dtype = maze_matrix.dtype
    if not (np.issubdtype(dtype, np.number) or np.issubdtype(dtype, np.bool_)):
        return [f"maze matrix must contain numeric values, got dtype {dtype}"]
    if maze_matrix.ndim != 2:
        return [f"maze matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions"]
    errors: List[str] = []
    if not bool(np.all(np.isin(maze_matrix, [0, 1]))):
        errors.append("maze matrix may only contain 0 (path) and 1 (wall)")
    return errors


def normalize_point(point: Any, name: str, shape: Optional[Tuple[int, int]] = None) -> Point:
    """Convert a [row, column] coordinate into a tuple of ints, checking bounds if shape is given."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    if shape is not None:
        height, width = shape
        if not (0 <= row < height and 0 <= col < width):
            raise ValueError(
                f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
            )
    return row, col


def prepare_search(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[np.ndarray, Point, Point]:
    """Validate solver inputs and return (uint8 walls matrix, start, end)."""
    errors = check_maze_matrix(maze_matrix)
    if errors:
        raise ValueError("; ".join(errors))
    walls = np.asarray(maze_matrix).astype(np.uint8)
    shape = walls.shape
    start = normalize_point(start_point, "start_point", shape)
    end = normalize_point(end_point, "end_point", shape)
    if walls[start] == WALL:
        raise ValueError(f"start_point {list(start)} is a wall")
    if walls[end] == WALL:
        raise ValueError(f"end_point {list(end)} is a wall")
    return walls, start, end


def open_neighbors(walls: np.ndarray, row: int, col: int) -> Iterator[Point]:
    """Yield in-bounds open orthogonal neighbours of (row, col)."""
    height, width = walls.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and walls[n_row, n_col] == OPEN:
            yield n_row, n_col


def reconstruct_path(parents: Dict[Point, Optional[Point]], end: Point) -> List[List[int]]:
    """Rebuild the path [[r, c], ...] from start to end using a parent map."""
    path: List[List[int]] = []
    node: Optional[Point] = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parents[node]
    path.reverse()
    return path


def make_result(found: bool, path: List[List[int]], explored: int, elapsed: float) -> Dict[str, Any]:
    """Build the standard solver result dictionary."""
    return {
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }


def count_open_components(walls: Any) -> int:
    """Count connected regions of open cells (4-connectivity)."""
    grid = np.asarray(walls)
    height, width = grid.shape
    seen = np.zeros((height, width), dtype=bool)
    components = 0
    for row in range(height):
        for col in range(width):
            if grid[row, col] != OPEN or seen[row, col]:
                continue
            components += 1
            seen[row, col] = True
            queue = deque([(row, col)])
            while queue:
                c_row, c_col = queue.popleft()
                for d_row, d_col in DIRECTIONS:
                    n_row, n_col = c_row + d_row, c_col + d_col
                    if (
                        0 <= n_row < height
                        and 0 <= n_col < width
                        and grid[n_row, n_col] == OPEN
                        and not seen[n_row, n_col]
                    ):
                        seen[n_row, n_col] = True
                        queue.append((n_row, n_col))
    return components
