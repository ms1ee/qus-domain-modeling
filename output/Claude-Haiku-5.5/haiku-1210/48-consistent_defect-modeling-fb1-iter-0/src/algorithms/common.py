"""Shared helpers for maze generation and maze solving algorithms.

Conventions used throughout the project:
    * Maze matrices are 2-D numpy arrays. 0 = passable path, 1 = wall.
    * Coordinates are [row, column] pairs.
    * Paths are lists of coordinates ordered from end to start; path_length is
      the number of coordinates in the path (matching Path.length in the domain model).
"""

from __future__ import annotations

import time
from collections import deque
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

Coordinate = Tuple[int, int]

# Order: up, down, left, right
DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def as_int(value, name: str) -> int:
    """Convert an integer-like value, rejecting bools and non-integers."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} must be an integer, got {type(value).__name__}")
    return int(value)


def normalize_size(size) -> Tuple[int, int]:
    """Return (rows, columns) for an int or a 2-element sequence size."""
    if isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError(
                f"size must contain exactly two values (rows, columns), got {len(size)}"
            )
        rows = as_int(size[0], "size rows")
        cols = as_int(size[1], "size columns")
    else:
        rows = cols = as_int(size, "size")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {rows}x{cols}")
    if rows < 3 or cols < 3:
        raise ValueError(f"maze size must be at least 3x3, got {rows}x{cols}")
    return rows, cols


def parse_point(point, rows: int, cols: int, name: str) -> Coordinate:
    """Validate a [row, column] coordinate against matrix bounds."""
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise TypeError(f"{name} must be a coordinate pair [row, column], got {point!r}")
    r = as_int(point[0], f"{name} row")
    c = as_int(point[1], f"{name} column")
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"{name} [{r}, {c}] is out of bounds for a {rows}x{cols} maze"
        )
    return r, c


def snap_to_lattice(point: Coordinate, offset: int, rows: int, cols: int) -> Coordinate:
    """Move a coordinate onto the generator lattice (indices = offset mod 2)."""
    r, c = point
    if (r - offset) % 2:
        r = r - 1 if r - 1 >= offset else r + 1
    if (c - offset) % 2:
        c = c - 1 if c - 1 >= offset else c + 1
    return r, c


def lattice_last_index(n: int, offset: int) -> int:
    """Return the largest index below n that has the given lattice parity."""
    last = n - 1
    if (last - offset) % 2:
        last -= 1
    return last


def validate_maze_array(maze_matrix) -> np.ndarray:
    """Ensure the value is a non-empty 2-D integer array containing only 0 and 1.

    Raises TypeError for wrong types and ValueError for wrong shape or values.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(
            f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}"
        )
    if maze_matrix.dtype.kind not in "biu":
        raise TypeError(
            f"maze_matrix must have an integer data type, got {maze_matrix.dtype}"
        )
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimension(s)"
        )
    values = np.unique(maze_matrix).tolist()
    bad = [v for v in values if v not in (0, 1)]
    if bad:
        raise ValueError(f"maze_matrix contains values other than 0 and 1: {bad[:5]}")
    return maze_matrix


def bfs_distances(maze: np.ndarray, start: Coordinate) -> Dict[Coordinate, int]:
    """Return shortest step distances from start to every reachable path cell."""
    rows, cols = maze.shape
    dist: Dict[Coordinate, int] = {start: 0}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        for dr, dc in DIRECTIONS:
            nr, nc = r + dr, c + dc
            if 0 <= nr < rows and 0 <= nc < cols and (nr, nc) not in dist and maze[nr, nc] == 0:
                dist[(nr, nc)] = dist[(r, c)] + 1
                queue.append((nr, nc))
    return dist


def reconstruct_path(parent: Dict[Coordinate, Optional[Coordinate]], end: Coordinate) -> List[Coordinate]:
    """Walk parent links from end back to start; result is ordered end -> start."""
    path = [end]
    current = end
    while current in parent and parent[current] is not None:
        current = parent[current]
        path.append(current)
    return path


def build_result(
    found: bool,
    path: Sequence[Coordinate],
    explored_count: int,
    search_time: float,
    algorithm: str,
    visit_order: Optional[Sequence[Coordinate]] = None,
    error: Optional[str] = None,
) -> dict:
    """Assemble the standard search result dictionary.

    path_length is the number of coordinates in the path (len(path)).
    """
    path_list = [[int(r), int(c)] for r, c in path] if found else []
    order = [[int(r), int(c)] for r, c in (visit_order or [])]
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored_count),
        "path_length": len(path_list),
        "search_time": float(search_time),
        "visit_order": order,
        "error": error,
    }


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and return (maze, start, end)."""
    maze = maze_matrix
    if isinstance(maze, (list, tuple)):
        try:
            maze = np.array(maze)
        except Exception as exc:  # pragma: no cover - defensive
            raise TypeError(f"maze_matrix could not be converted to an array: {exc}") from exc
    validate_maze_array(maze)
    rows, cols = maze.shape
    start = parse_point(start_point, rows, cols, "start_point")
    end = parse_point(end_point, rows, cols, "end_point")
    if maze[start] != 0:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != 0:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def run_search(
    algorithm: str,
    maze_matrix,
    start_point,
    end_point,
    search_fn: Callable,
) -> dict:
    """Validate inputs, time the search function, and build the result dict.

    search_fn(maze, start, end) must return (found, path_end_to_start, visit_order).
    """
    try:
        maze, start, end = prepare_search(maze_matrix, start_point, end_point)
    except (TypeError, ValueError) as exc:
        return build_result(False, [], 0, 0.0, algorithm, [], str(exc))
    t0 = time.perf_counter()
    found, path, order = search_fn(maze, start, end)
    elapsed = time.perf_counter() - t0
    return build_result(found, path, len(order), elapsed, algorithm, order)
