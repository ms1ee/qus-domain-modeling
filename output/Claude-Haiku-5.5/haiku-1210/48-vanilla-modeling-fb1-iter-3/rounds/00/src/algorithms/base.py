"""Shared helpers and base classes for maze generators and solvers.

Coordinates are always [row, column]. Maze matrices use 0 for paths and
1 for walls.
"""

from __future__ import annotations

import random
import time

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def parse_point(point, name="point"):
    """Convert a [row, column] value into a tuple of Python ints.

    Raises:
        ValueError: if the value is not a pair of integers.
    """
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {point!r}")
        values.append(int(value))
    return values[0], values[1]


def parse_size(size):
    """Convert a maze size (int or (rows, cols)) into (rows, cols).

    Raises:
        ValueError: if the size is malformed or not positive.
    """
    if isinstance(size, np.ndarray):
        size = size.tolist()
    if isinstance(size, bool):
        raise ValueError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif (
        isinstance(size, (list, tuple))
        and len(size) == 2
        and all(isinstance(v, (int, np.integer)) and not isinstance(v, bool) for v in size)
    ):
        rows, cols = int(size[0]), int(size[1])
    else:
        raise ValueError(f"size must be an integer or a (rows, cols) pair, got {size!r}")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got {size!r}")
    return rows, cols


def check_in_bounds(point, shape, name="point"):
    """Return an error message if point is outside shape, otherwise None."""
    rows, cols = shape
    r, c = point
    if not (0 <= r < rows and 0 <= c < cols):
        return f"{name} {list(point)} is out of bounds for maze of shape {rows}x{cols}"
    return None


def validate_search_inputs(maze_matrix, start_point, end_point):
    """Validate inputs of a search.

    Returns:
        (start, end, error) where start and end are tuples or None, and
        error is a message string or None.
    """
    if not isinstance(maze_matrix, np.ndarray):
        return None, None, f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
    if maze_matrix.size == 0:
        return None, None, "maze_matrix is empty"
    if maze_matrix.ndim != 2:
        return None, None, f"maze_matrix must be 2-dimensional, got shape {maze_matrix.shape}"
    if maze_matrix.dtype.kind not in "biuf":
        return None, None, f"maze_matrix must be numeric, got dtype {maze_matrix.dtype}"
    try:
        start = parse_point(start_point, "start_point")
        end = parse_point(end_point, "end_point")
    except ValueError as exc:
        return None, None, str(exc)
    for name, point in (("start_point", start), ("end_point", end)):
        message = check_in_bounds(point, maze_matrix.shape, name)
        if message is not None:
            return None, None, message
    if maze_matrix[start] != 0:
        return None, None, f"start_point {list(start)} is a wall"
    if maze_matrix[end] != 0:
        return None, None, f"end_point {list(end)} is a wall"
    return start, end, None


def open_grid_of(maze_matrix):
    """Return a list-of-lists boolean grid where True means walkable."""
    return (maze_matrix == 0).tolist()


def open_neighbors(grid, rows, cols, r, c):
    """Yield walkable 4-neighbours of (r, c)."""
    for dr, dc in DIRECTIONS:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            yield nr, nc


def reconstruct_path(parent, end):
    """Rebuild a [row, col] path from a parent map ending at end."""
    path = []
    node = end
    limit = len(parent) + 1
    while node is not None and limit > 0:
        path.append([int(node[0]), int(node[1])])
        node = parent.get(node)
        limit -= 1
    path.reverse()
    return path


def build_search_result(algorithm, found, path, explored, elapsed, error=None):
    """Build the standard search result dictionary."""
    path = path or []
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "error": error,
    }


class BaseSolver:
    """Common driver for all pathfinding algorithms."""

    algorithm_name = "base"

    def __init__(self):
        self.visit_status = None

    def solve(self, maze_matrix, start_point, end_point) -> dict:
        """Find a path from start_point to end_point.

        Returns a dict with keys found_solution, path, explored_nodes_count,
        path_length, search_time, algorithm and error.
        """
        start, end, error = validate_search_inputs(maze_matrix, start_point, end_point)
        if error is not None:
            return build_search_result(self.algorithm_name, False, [], 0, 0.0, error)
        rows, cols = maze_matrix.shape
        began = time.perf_counter()
        grid = open_grid_of(maze_matrix)
        path, explored = self._search(grid, rows, cols, start, end)
        elapsed = time.perf_counter() - began
        if path is None:
            return build_search_result(self.algorithm_name, False, [], explored, elapsed, None)
        return build_search_result(self.algorithm_name, True, path, explored, elapsed, None)

    def _search(self, grid, rows, cols, start, end):
        """Return (path or None, explored_count)."""
        raise NotImplementedError


def generation_failure(algorithm, message) -> dict:
    """Standard failure dictionary for generation."""
    return {
        "success": False,
        "error": message,
        "algorithm": algorithm,
        "maze_matrix": None,
        "start_point": None,
        "end_point": None,
        "generation_time": 0.0,
    }


def last_cell(n):
    """Largest even index that is < n (cells live on even indices)."""
    return n - 1 if (n - 1) % 2 == 0 else n - 2


class BaseGenerator:
    """Common driver for maze generation algorithms.

    Cells are placed at even (row, col) indices and walls/passages at the
    positions between them, so every size >= 1 is supported. The start
    point is snapped down to the nearest cell (even indices). The end point
    is the bottom-right cell.
    """

    algorithm_name = "base"

    def __init__(self, rng=None):
        self.rng = rng if rng is not None else random.Random()

    def _carve(self, rows, cols, start) -> np.ndarray:
        raise NotImplementedError

    def generate(self, size, start_point=None) -> dict:
        """Generate a maze of the given size starting from start_point."""
        try:
            rows, cols = parse_size(size)
            point = [0, 0] if start_point is None else parse_point(start_point, "start_point")
        except ValueError as exc:
            return generation_failure(self.algorithm_name, str(exc))
        sr, sc = point
        if not (0 <= sr < rows and 0 <= sc < cols):
            return generation_failure(
                self.algorithm_name,
                f"start_point {[sr, sc]} is out of bounds for maze of shape {rows}x{cols}",
            )
        start = (sr - sr % 2, sc - sc % 2)
        began = time.perf_counter()
        matrix = np.asarray(self._carve(rows, cols, start), dtype=np.uint8)
        elapsed = time.perf_counter() - began
        end = (last_cell(rows), last_cell(cols))
        return {
            "success": True,
            "error": None,
            "algorithm": self.algorithm_name,
            "maze_matrix": matrix,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "generation_time": float(elapsed),
        }
