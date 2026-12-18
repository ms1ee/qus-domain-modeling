"""Shared grid and graph helpers.

All coordinates use the [row, column] convention. Internally, search
algorithms use tuples (row, column) as node keys; public results use lists.
"""
from __future__ import annotations

from collections import deque
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from config import PATH, WALL

DIRECTIONS: Tuple[Tuple[int, int], ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


def normalize_point(point: Any, name: str = "point") -> List[int]:
    """Convert a coordinate into a plain [row, col] list of Python ints.

    Raises:
        ValueError: if the point is None or does not have exactly two coordinates.
        TypeError: if the point is not a sequence or its coordinates are not integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence of two integers [row, col]")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence of two integers [row, col]") from exc
    if len(values) != 2:
        raise ValueError(
            f"{name} must have exactly two coordinates [row, col], got {len(values)}"
        )
    result = []
    for value in values:
        if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        result.append(int(value))
    return result


def in_bounds(point: Sequence[int], shape: Tuple[int, int]) -> bool:
    """Return True if the [row, col] point lies inside a grid of the given shape."""
    row, col = int(point[0]), int(point[1])
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def padded_shape(rows: int, cols: int) -> Tuple[int, int]:
    """Return the odd-sized internal shape used by cell-based generators."""
    mr = rows if rows % 2 == 1 else rows + 1
    mc = cols if cols % 2 == 1 else cols + 1
    return mr, mc


def coerce_maze(maze_matrix: Any) -> Tuple[Optional[np.ndarray], Optional[str]]:
    """Convert a maze into a 2-D uint8 array containing only 0 and 1.

    Returns:
        (maze, None) on success, or (None, error_message) on failure.
    """
    if maze_matrix is None:
        return None, "maze matrix is None"
    if isinstance(maze_matrix, np.ndarray):
        arr = maze_matrix
    elif isinstance(maze_matrix, (list, tuple)):
        try:
            arr = np.array(maze_matrix)
        except (ValueError, TypeError) as exc:
            return None, f"maze matrix could not be converted to an array: {exc}"
    else:
        return None, (
            "maze matrix must be a numpy.ndarray or list, "
            f"got {type(maze_matrix).__name__}"
        )
    if arr.size == 0:
        return None, "maze matrix is empty"
    if arr.ndim != 2:
        return None, f"maze matrix must be 2-dimensional, got {arr.ndim} dimension(s)"
    if arr.dtype.kind not in "biuf":
        return None, f"maze matrix must contain numeric values, got dtype {arr.dtype}"
    if not np.all(np.isin(arr, [0, 1])):
        return None, "maze matrix may only contain 0 (path) and 1 (wall) values"
    return arr.astype(np.uint8), None


def prepare_search(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[np.ndarray, List[int], List[int]]:
    """Validate inputs for a path search.

    Returns:
        (maze uint8 array, start [row, col], end [row, col])

    Raises:
        ValueError / TypeError with a descriptive message on invalid input.
    """
    maze, err = coerce_maze(maze_matrix)
    if err is not None:
        raise ValueError(err)
    start = normalize_point(start_point, "start_point")
    end = normalize_point(end_point, "end_point")
    for name, point in (("start_point", start), ("end_point", end)):
        if not in_bounds(point, maze.shape):
            raise ValueError(
                f"{name} {point} is out of bounds for maze shape {maze.shape[0]}x{maze.shape[1]}"
            )
        if maze[point[0], point[1]] == WALL:
            raise ValueError(f"{name} {point} is a wall cell")
    return maze, start, end


def open_neighbors(maze: np.ndarray, point: Sequence[int]) -> List[Tuple[int, int]]:
    """Return the 4-connected open (PATH) neighbours of a point as (row, col) tuples."""
    rows, cols = maze.shape
    row, col = int(point[0]), int(point[1])
    result: List[Tuple[int, int]] = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == PATH:
            result.append((n_row, n_col))
    return result


def bfs_distances(maze: np.ndarray, start: Sequence[int]) -> Dict[Tuple[int, int], int]:
    """Return shortest step distances from start to every reachable open cell."""
    origin = (int(start[0]), int(start[1]))
    distances = {origin: 0}
    queue = deque([origin])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(maze, node):
            if neighbour not in distances:
                distances[neighbour] = distances[node] + 1
                queue.append(neighbour)
    return distances


def count_components(maze: np.ndarray) -> int:
    """Count the connected regions formed by open (PATH) cells."""
    rows, cols = maze.shape
    seen = np.zeros((rows, cols), dtype=bool)
    count = 0
    for row in range(rows):
        for col in range(cols):
            if maze[row, col] == PATH and not seen[row, col]:
                count += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for n_row, n_col in open_neighbors(maze, node):
                        if not seen[n_row, n_col]:
                            seen[n_row, n_col] = True
                            queue.append((n_row, n_col))
    return count


def build_path(parent: Dict[Tuple[int, int], Optional[Tuple[int, int]]],
               end: Tuple[int, int]) -> List[List[int]]:
    """Reconstruct a [row, col] path from a parent map ending at end."""
    path: List[List[int]] = []
    node: Optional[Tuple[int, int]] = end
    while node is not None:
        path.append([int(node[0]), int(node[1])])
        node = parent[node]
    path.reverse()
    return path
