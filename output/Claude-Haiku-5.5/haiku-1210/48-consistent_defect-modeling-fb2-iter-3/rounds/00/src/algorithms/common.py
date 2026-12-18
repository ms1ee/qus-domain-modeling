"""Shared helpers for maze generation, solving, validation and analysis.

Conventions used across the project:
  * A maze is a 2-D integer numpy array.
  * 0 marks a passable path cell, 1 marks a wall.
  * Coordinates are [row, column] pairs.
  * Solution paths are lists of [row, column] pairs ordered from start to end.
"""

from __future__ import annotations

import operator
from collections import deque
from typing import Any, Dict, Iterable, Iterator, List, Optional, Set, Tuple

import numpy as np

PATH_VALUE = 0
WALL_VALUE = 1
MIN_MAZE_SIZE = 3
NEIGHBOR_OFFSETS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))

Point = Tuple[int, int]
OpenGrid = List[List[bool]]


def to_maze_array(maze_matrix: Any) -> np.ndarray:
    """Convert input to a non-empty 2-D integer numpy array.

    Raises:
        ValueError: with a descriptive message for invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze_matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    else:
        try:
            arr = np.asarray(maze_matrix)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"maze_matrix cannot be converted to a numeric array: {exc}"
            ) from exc
    if arr.dtype == object:
        raise ValueError("maze_matrix contains non-numeric values (object dtype)")
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.ndim != 2:
        raise ValueError(
            f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
        )
    if arr.dtype.kind not in "iub":
        raise ValueError(
            f"maze_matrix must contain integer values, got dtype {arr.dtype}"
        )
    return arr


def ensure_binary(arr: np.ndarray) -> None:
    """Raise ValueError unless every value of ``arr`` is 0 or 1."""
    if not np.isin(arr, (PATH_VALUE, WALL_VALUE)).all():
        raise ValueError("maze_matrix must contain only 0 (path) and 1 (wall) values")


def normalize_point(point: Any, shape: Tuple[int, int], name: str = "point") -> Point:
    """Validate a [row, column] coordinate against ``shape`` and return a tuple."""
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a [row, column] pair") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {len(items)} values")
    coords: List[int] = []
    for item in items:
        try:
            coords.append(operator.index(item))
        except TypeError as exc:
            raise ValueError(f"{name} coordinates must be integers, got {item!r}") from exc
    row, col = coords
    height, width = shape
    if not (0 <= row < height and 0 <= col < width):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for a maze of shape {(height, width)}"
        )
    return (row, col)


def validate_search_inputs(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[np.ndarray, Point, Point]:
    """Validate maze and endpoints for a search. Returns (array, start, end)."""
    arr = to_maze_array(maze_matrix)
    ensure_binary(arr)
    start = normalize_point(start_point, arr.shape, "start_point")
    end = normalize_point(end_point, arr.shape, "end_point")
    if arr[start] != PATH_VALUE:
        raise ValueError(f"start_point {list(start)} is a wall")
    if arr[end] != PATH_VALUE:
        raise ValueError(f"end_point {list(end)} is a wall")
    return arr, start, end


def parse_size(size: Any) -> Tuple[int, int]:
    """Parse an int or a (rows, cols) pair into a validated tuple."""
    if isinstance(size, bool):
        raise ValueError("maze size must be an integer or a (rows, cols) pair")
    if isinstance(size, (list, tuple, np.ndarray)):
        dims = list(size)
        if len(dims) != 2:
            raise ValueError("maze size pair must contain exactly two values")
    else:
        dims = [size, size]
    values: List[int] = []
    for dim in dims:
        if isinstance(dim, bool):
            raise ValueError("maze size must be an integer")
        try:
            value = operator.index(dim)
        except TypeError as exc:
            raise ValueError(f"maze size must be an integer, got {dim!r}") from exc
        if value < 0:
            raise ValueError(f"maze size must not be negative, got {value}")
        if value < MIN_MAZE_SIZE:
            raise ValueError(f"maze size must be at least {MIN_MAZE_SIZE}, got {value}")
        values.append(value)
    return values[0], values[1]


def open_grid_of(arr: np.ndarray) -> OpenGrid:
    """Return a Python list-of-lists of booleans where True means passable."""
    return (arr == PATH_VALUE).tolist()


def open_neighbors(open_grid: OpenGrid, point: Point) -> Iterator[Point]:
    """Yield passable 4-connected neighbours of ``point``."""
    row, col = point
    height = len(open_grid)
    width = len(open_grid[0])
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and open_grid[n_row][n_col]:
            yield (n_row, n_col)


def flood_fill(open_grid: OpenGrid, start: Point) -> Set[Point]:
    """Return every passable cell reachable from ``start``."""
    seen: Set[Point] = {start}
    queue: deque = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(open_grid, node):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def shortest_distance(open_grid: OpenGrid, start: Point, end: Point) -> Optional[int]:
    """Return the number of steps on a shortest path, or None if unreachable."""
    dist: Dict[Point, int] = {start: 0}
    queue: deque = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return dist[node]
        for neighbour in open_neighbors(open_grid, node):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return None


def reconstruct_path(parents: Dict[Point, Optional[Point]], end: Point) -> List[Point]:
    """Rebuild a path from start to ``end`` using parent pointers."""
    path: List[Point] = []
    node: Optional[Point] = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def manhattan(a: Point, b: Point) -> int:
    """Manhattan distance between two grid points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def build_result(
    found: bool,
    path: Iterable[Point],
    explored: int,
    search_time: float,
    visit_order: Optional[Iterable[Point]] = None,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    """Create the standard solver result dictionary."""
    path_list = [[int(r), int(c)] for r, c in path]
    order_list = [[int(r), int(c)] for r, c in (visit_order or [])]
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": (len(path_list) - 1) if (found and path_list) else -1,
        "search_time": float(search_time),
        "visit_order": order_list,
        "error": error,
    }
