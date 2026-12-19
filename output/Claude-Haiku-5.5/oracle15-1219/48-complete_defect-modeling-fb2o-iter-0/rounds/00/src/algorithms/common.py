"""Shared helpers for maze validation, grid navigation and search results."""
from collections import deque
from dataclasses import dataclass

import numpy as np

from config import DIRECTIONS, PASSAGE, WALL


class MazeInputError(ValueError):
    """Raised when user-supplied maze data or parameters are invalid."""


@dataclass
class SearchResult:
    """Outcome of a pathfinding run.

    Attributes:
        path: Coordinate list ``[[row, col], ...]`` from start to end
            (empty when no path was found).
        nodes_explored: Number of nodes expanded during the search.
        search_time: Wall-clock search time in seconds.
        path_length: Number of coordinates in ``path``.
        found: Whether a path from start to end was found.
    """

    path: list
    nodes_explored: int
    search_time: float
    path_length: int
    found: bool


def validate_grid(maze_matrix):
    """Validate a maze matrix and return it as a uint8 array of 0/1 values.

    Args:
        maze_matrix: numpy.ndarray or nested list of integers.

    Returns:
        numpy.ndarray: Copy of the maze with dtype uint8.

    Raises:
        MazeInputError: If the matrix is missing, empty, not 2-D,
            non-numeric, or contains values other than 0 and 1.
    """
    if maze_matrix is None:
        raise MazeInputError("maze_matrix must not be None")
    if isinstance(maze_matrix, (str, bytes, dict)):
        raise MazeInputError(
            "maze_matrix must be a numpy.ndarray or nested list, "
            f"got {type(maze_matrix).__name__}"
        )
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - report any conversion failure
        raise MazeInputError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise MazeInputError("maze_matrix is empty")
    if arr.ndim != 2:
        raise MazeInputError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if arr.dtype == np.bool_:
        arr = arr.astype(np.uint8)
    elif not np.issubdtype(arr.dtype, np.integer):
        raise MazeInputError(
            f"maze_matrix must contain integer values 0/1, got dtype {arr.dtype}"
        )
    invalid = (arr != WALL) & (arr != PASSAGE)
    if np.any(invalid):
        example = arr[invalid][0]
        raise MazeInputError(
            "maze_matrix values must be 0 or 1; found "
            f"{int(np.count_nonzero(invalid))} invalid entries (example: {example})"
        )
    return arr.astype(np.uint8)


def normalize_point(point, shape, name="point"):
    """Validate a ``[row, column]`` coordinate and return it as a tuple of ints.

    Args:
        point: list, tuple or numpy array of two integers.
        shape: (rows, cols) of the maze.
        name: Name used in error messages.

    Returns:
        tuple[int, int]: The normalized coordinate.

    Raises:
        MazeInputError: If the point is malformed or out of bounds.
    """
    if point is None:
        raise MazeInputError(f"{name} must not be None")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise MazeInputError(f"{name} must be a [row, column] pair, got {point!r}")
    coords = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise MazeInputError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    row, col = coords
    rows, cols = shape
    if not (0 <= row < rows and 0 <= col < cols):
        raise MazeInputError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape ({rows}, {cols})"
        )
    return (row, col)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns:
        tuple: (grid, start, end) where grid is uint8, start/end are tuples.

    Raises:
        MazeInputError: On any invalid input, including endpoints on walls.
    """
    grid = validate_grid(maze_matrix)
    start = normalize_point(start_point, grid.shape, "start_point")
    end = normalize_point(end_point, grid.shape, "end_point")
    if grid[start] == WALL:
        raise MazeInputError(f"start_point {list(start)} is located on a wall")
    if grid[end] == WALL:
        raise MazeInputError(f"end_point {list(end)} is located on a wall")
    return grid, start, end


def open_neighbors(grid, node):
    """Yield the in-bounds, open (passage) 4-neighbours of ``node``."""
    row, col = node
    rows, cols = grid.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and grid[n_row, n_col] == PASSAGE:
            yield (n_row, n_col)


def reconstruct_path(parent, start, end):
    """Rebuild a ``[row, col]`` coordinate path from a parent map.

    Returns an empty list if ``end`` is unreachable according to ``parent``.
    """
    if end != start and end not in parent:
        return []
    path = []
    node = end
    while True:
        path.append([node[0], node[1]])
        if node == start:
            break
        node = parent[node]
    path.reverse()
    return path


def manhattan(a, b):
    """Manhattan distance between two grid coordinates."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def euclidean(a, b):
    """Euclidean distance between two grid coordinates."""
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


def bfs_distances(grid, start):
    """Return a dict mapping every node reachable from ``start`` to its step distance."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbor in open_neighbors(grid, node):
            if neighbor not in dist:
                dist[neighbor] = dist[node] + 1
                queue.append(neighbor)
    return dist


def farthest_open_cell(grid, start):
    """Return ``(cell, distance)`` for the open cell farthest (in steps) from ``start``."""
    dist = bfs_distances(grid, start)
    far_cell, best = start, 0
    for node, value in dist.items():
        if value > best:
            far_cell, best = node, value
    return far_cell, best


def count_components(grid):
    """Count 4-connected regions of open cells in the maze."""
    rows, cols = grid.shape
    seen = np.zeros(grid.shape, dtype=bool)
    components = 0
    for row in range(rows):
        for col in range(cols):
            if grid[row, col] == PASSAGE and not seen[row, col]:
                components += 1
                seen[row, col] = True
                queue = deque([(row, col)])
                while queue:
                    node = queue.popleft()
                    for neighbor in open_neighbors(grid, node):
                        if not seen[neighbor]:
                            seen[neighbor] = True
                            queue.append(neighbor)
    return components


def _as_int(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise MazeInputError(f"{name} must be an integer, got {value!r}")
    return int(value)


def validate_size(size):
    """Validate a maze size given as an int (square) or a (rows, cols) pair.

    Returns:
        tuple[int, int]: (rows, cols), both positive.

    Raises:
        MazeInputError: If the size is malformed or not positive.
    """
    if isinstance(size, bool):
        raise MazeInputError("maze size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = _as_int(size, "size")
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        rows = _as_int(size[0], "rows")
        cols = _as_int(size[1], "cols")
    else:
        raise MazeInputError("maze size must be an integer or a (rows, cols) pair")
    if rows <= 0 or cols <= 0:
        raise MazeInputError(f"maze size must be positive, got ({rows}, {cols})")
    return rows, cols


def normalize_generation_start(start_point, shape):
    """Map a requested start point onto the generator's cell lattice.

    Cells of a generated maze sit at even row/column indices, so an odd
    coordinate is floored to the enclosing cell.

    Returns:
        tuple[int, int]: The cell coordinate used as the generation start.
    """
    if start_point is None:
        start_point = [0, 0]
    row, col = normalize_point(start_point, shape, "start_point")
    return (row - row % 2, col - col % 2)
