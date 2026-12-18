"""Shared helpers for maze generation and search algorithms.

Coordinate convention everywhere: [row, column], integers.
Maze convention everywhere: 0 = open cell, 1 = wall.
"""

from __future__ import annotations

from collections import deque
from typing import Any, List, Sequence, Tuple

import numpy as np

# Unit steps for moving between adjacent cells (up, down, left, right).
STEPS_1 = ((-1, 0), (1, 0), (0, -1), (0, 1))
# Steps between cells in a cell-grid maze (cells sit on even indices).
STEPS_2 = ((-2, 0), (2, 0), (0, -2), (0, 2))


def _as_int(value: Any, name: str) -> int:
    """Return value as a Python int, rejecting bools and non-integers."""
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    return int(value)


def normalize_point(point: Any, name: str = "point") -> List[int]:
    """Convert a coordinate (list, tuple or ndarray) into a [row, col] list of ints.

    Raises ValueError with a descriptive message on any malformed input.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    try:
        items = list(point)
    except TypeError:
        raise ValueError(
            f"{name} must be a [row, column] pair, got {type(point).__name__}"
        ) from None
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly 2 values [row, column], got {len(items)}")
    return [_as_int(items[0], f"{name} row"), _as_int(items[1], f"{name} column")]


def normalize_size(size: Any) -> Tuple[int, int]:
    """Convert a maze size (int or (rows, cols)) into a (rows, cols) tuple of positive ints."""
    if size is None:
        raise ValueError("maze size must not be None")
    if isinstance(size, (int, np.integer)) and not isinstance(size, (bool, np.bool_)):
        rows = cols = int(size)
    else:
        if isinstance(size, (str, bytes, bool, np.bool_)):
            raise ValueError(f"maze size must be an integer or a (rows, cols) pair, got {size!r}")
        try:
            items = list(size)
        except TypeError:
            raise ValueError(
                f"maze size must be an integer or a (rows, cols) pair, got {type(size).__name__}"
            ) from None
        if len(items) != 2:
            raise ValueError(f"maze size must contain exactly 2 values (rows, cols), got {len(items)}")
        rows = _as_int(items[0], "maze rows")
        cols = _as_int(items[1], "maze columns")
    if rows < 1 or cols < 1:
        raise ValueError(f"maze size must be positive, got rows={rows}, cols={cols}")
    return rows, cols


def snap_to_cell(point: Sequence[int], rows: int, cols: int) -> List[int]:
    """Snap a point onto the cell grid (even indices) of a maze with the given shape.

    Raises ValueError if the point is outside the maze.
    """
    r, c = int(point[0]), int(point[1])
    if not (0 <= r < rows and 0 <= c < cols):
        raise ValueError(
            f"start_point [{r}, {c}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return [r - r % 2, c - c % 2]


def open_grid(maze: Any) -> List[List[bool]]:
    """Return a list-of-lists boolean grid where True marks an open cell (value 0)."""
    return (np.asarray(maze) == 0).tolist()


def open_neighbors(r: int, c: int, grid: List[List[bool]], rows: int, cols: int) -> List[Tuple[int, int]]:
    """Return the open 4-neighbours of cell (r, c)."""
    result = []
    for dr, dc in STEPS_1:
        nr, nc = r + dr, c + dc
        if 0 <= nr < rows and 0 <= nc < cols and grid[nr][nc]:
            result.append((nr, nc))
    return result


def count_components(grid: List[List[bool]], rows: int, cols: int) -> int:
    """Count connected components formed by open cells."""
    seen = [[False] * cols for _ in range(rows)]
    count = 0
    for r in range(rows):
        for c in range(cols):
            if grid[r][c] and not seen[r][c]:
                count += 1
                seen[r][c] = True
                queue = deque([(r, c)])
                while queue:
                    cr, cc = queue.popleft()
                    for nr, nc in open_neighbors(cr, cc, grid, rows, cols):
                        if not seen[nr][nc]:
                            seen[nr][nc] = True
                            queue.append((nr, nc))
    return count


def bfs_distances(grid: List[List[bool]], rows: int, cols: int, start: Sequence[int]) -> List[List[int]]:
    """Return a grid of step distances from start; -1 marks unreachable or wall cells."""
    dist = [[-1] * cols for _ in range(rows)]
    sr, sc = int(start[0]), int(start[1])
    dist[sr][sc] = 0
    queue = deque([(sr, sc)])
    while queue:
        r, c = queue.popleft()
        for nr, nc in open_neighbors(r, c, grid, rows, cols):
            if dist[nr][nc] < 0:
                dist[nr][nc] = dist[r][c] + 1
                queue.append((nr, nc))
    return dist


def prepare_search(maze_matrix: Any, start_point: Any, end_point: Any):
    """Validate inputs for a search and return (grid, rows, cols, start, end).

    Raises ValueError with a descriptive message for any invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype.kind not in "biuf":
        raise ValueError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze matrix values must be 0 (open) or 1 (wall)")

    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    rows, cols = arr.shape
    for name, p in (("start_point", start), ("end_point", end)):
        if not (0 <= p[0] < rows and 0 <= p[1] < cols):
            raise ValueError(f"{name} {p} is out of bounds for maze of shape ({rows}, {cols})")
        if arr[p[0], p[1]] != 0:
            raise ValueError(f"{name} {p} is a wall cell")
    return open_grid(arr), rows, cols, start, end


def reconstruct_path(parent: dict, start: Tuple[int, int], end: Tuple[int, int]) -> List[Tuple[int, int]]:
    """Rebuild the start-to-end path from a parent map. Returns [] if unreachable."""
    if start == end:
        return [start]
    path = [end]
    node = end
    while node != start:
        node = parent.get(node)
        if node is None:
            return []
        path.append(node)
    path.reverse()
    return path


def make_result(algorithm: str, found: bool, path: Sequence[Tuple[int, int]],
                explored: int, elapsed: float) -> dict:
    """Build the standard search result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    return {
        "algorithm": algorithm,
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": max(len(path_list) - 1, 0),
        "search_time": float(elapsed),
        "error": None,
    }
