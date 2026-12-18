"""Shared helpers for maze generation, solving and validation.

Encoding used throughout the project:
    0 -> open path cell
    1 -> wall
Coordinates are always [row, column].
"""

from __future__ import annotations

import time  # noqa: F401  (re-exported convenience for solvers)
from collections import deque
from dataclasses import dataclass, field

import numpy as np

PATH = 0
WALL = 1
DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Result of a single pathfinding run.

    ``path_length`` is the number of coordinates on the path, including the
    start and end cells.
    """

    path: list = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    error: str | None = None


def failure_result(message: str, nodes: int = 0, elapsed: float = 0.0) -> SearchResult:
    """Build a SearchResult describing a failed search."""
    return SearchResult(
        path=[],
        nodes_explored=nodes,
        search_time=elapsed,
        path_length=0,
        found=False,
        error=message,
    )


def to_grid(maze_matrix) -> tuple[np.ndarray | None, list[str]]:
    """Convert input to a uint8 0/1 grid, returning (grid, errors)."""
    if maze_matrix is None:
        return None, ["maze_matrix is None"]
    try:
        array = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - reported to caller
        return None, [f"maze_matrix cannot be converted to a numpy array: {exc}"]
    if array.size == 0:
        return None, ["maze_matrix is empty"]
    if array.ndim != 2:
        return None, [f"maze_matrix must be 2-dimensional, got {array.ndim} dimension(s)"]
    if array.dtype.kind not in "biuf":
        return None, [f"maze_matrix must be numeric, got dtype {array.dtype}"]
    if not np.all(np.isin(array, (0, 1))):
        return None, ["maze_matrix may only contain 0 (path) and 1 (wall)"]
    return array.astype(np.uint8), []


def parse_point(point, shape: tuple, name: str) -> tuple[tuple[int, int] | None, list[str]]:
    """Validate a [row, column] point against a shape, returning (point, errors)."""
    if point is None:
        return None, [f"{name} is missing"]
    if isinstance(point, (str, bytes, dict)):
        return None, [f"{name} must be a [row, column] pair"]
    try:
        values = list(point)
    except TypeError:
        return None, [f"{name} must be a [row, column] pair"]
    if len(values) != 2:
        return None, [f"{name} must contain exactly two coordinates, got {len(values)}"]
    coords = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            return None, [f"{name} coordinates must be integers, got {value!r}"]
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        return None, [f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"]
    return (row, col), []


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns (grid, start, end, errors). When errors is non-empty the other
    values are None.
    """
    grid, errors = to_grid(maze_matrix)
    if errors:
        return None, None, None, errors
    start, start_errors = parse_point(start_point, grid.shape, "start_point")
    end, end_errors = parse_point(end_point, grid.shape, "end_point")
    errors = start_errors + end_errors
    if errors:
        return None, None, None, errors
    for name, point in (("start_point", start), ("end_point", end)):
        if grid[point] == WALL:
            errors.append(f"{name} {list(point)} is a wall")
    if errors:
        return None, None, None, errors
    return grid, start, end, []


def open_neighbors(grid: np.ndarray, node: tuple[int, int]):
    """Yield in-bounds orthogonal neighbours of ``node`` that are open paths."""
    row, col = node
    rows, cols = grid.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == PATH:
            yield (n_row, n_col)


def bfs_distances(grid: np.ndarray, start: tuple[int, int]) -> dict:
    """Return a dict mapping every cell reachable from ``start`` to its distance."""
    distances = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(grid, node):
            if neighbour not in distances:
                distances[neighbour] = distances[node] + 1
                queue.append(neighbour)
    return distances


def farthest_cell(grid: np.ndarray, start: tuple[int, int]) -> tuple[int, int]:
    """Return the reachable cell farthest from ``start`` (deterministic tie-break)."""
    distances = bfs_distances(grid, start)
    best = max(distances.items(), key=lambda item: (item[1], item[0][0], item[0][1]))
    return best[0]


def reconstruct_path(parent: dict, start: tuple[int, int], end: tuple[int, int]) -> list:
    """Rebuild a [row, column] list path from a parent map."""
    node = end
    path = [node]
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()
    return [[int(row), int(col)] for row, col in path]


def resolve_generation_params(size, start_point):
    """Validate generation parameters.

    ``size`` is the requested maze side length. Even sizes are increased by one
    so that walls and cells alternate. Returns
    (matrix_size, cells_per_side, start_cell, start_matrix).
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError("size must be an integer")
    if size < 3:
        raise ValueError(f"size must be at least 3, got {size}")
    size = int(size)
    matrix_size = size if size % 2 == 1 else size + 1
    cells = (matrix_size - 1) // 2
    if start_point is None:
        start_point = [0, 0]
    start, errors = parse_point(start_point, (size, size), "start_point")
    if errors:
        raise ValueError("; ".join(errors))
    start_cell = (min(start[0] // 2, cells - 1), min(start[1] // 2, cells - 1))
    start_matrix = (2 * start_cell[0] + 1, 2 * start_cell[1] + 1)
    return matrix_size, cells, start_cell, start_matrix
