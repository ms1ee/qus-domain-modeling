"""Shared helpers for maze generators and search algorithms.

Coordinate convention everywhere: [row, column] (tuples are accepted as input).
"""

from collections import deque

import numpy as np

from config import DIRECTIONS, MAX_MAZE_SIZE, PATH_VALUE, WALL_VALUE


def validate_size(size):
    """Validate a maze size (number of cells per side).

    Returns:
        int: the validated size.

    Raises:
        TypeError: if size is not an integer.
        ValueError: if size is not positive or exceeds MAX_MAZE_SIZE.
    """
    if isinstance(size, bool) or not isinstance(size, (int, np.integer)):
        raise TypeError(f"size must be an integer, got {type(size).__name__}")
    if size <= 0:
        raise ValueError(f"size must be a positive integer, got {size}")
    if size > MAX_MAZE_SIZE:
        raise ValueError(f"size {size} exceeds the maximum supported size {MAX_MAZE_SIZE}")
    return int(size)


def coerce_point(point, name="point"):
    """Convert a [row, column] sequence into a tuple of Python ints.

    Raises:
        ValueError: if the point is None or does not contain exactly two values.
        TypeError: if the point is not a sequence or its values are not integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise TypeError(f"{name} must be a sequence [row, column]")
    try:
        items = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a sequence [row, column]") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column], got {len(items)}")
    coords = []
    for value in items:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
        coords.append(int(value))
    return coords[0], coords[1]


def check_cell_in_range(point, n, name="start_point"):
    """Validate that a cell coordinate lies inside an n x n cell grid.

    Returns:
        tuple[int, int]: the validated (row, column).
    """
    row, col = coerce_point(point, name)
    if not (0 <= row < n and 0 <= col < n):
        raise ValueError(f"{name} {[row, col]} is out of bounds for a maze of size {n}")
    return row, col


def coerce_grid(maze_matrix):
    """Check that the input is a non-empty, 2-D, numeric numpy array.

    Returns:
        numpy.ndarray: the same array object.

    Raises:
        TypeError: if the input is not a numpy array or not numeric.
        ValueError: if the array is empty or not 2-dimensional.
    """
    if not isinstance(maze_matrix, np.ndarray):
        raise TypeError(f"maze_matrix must be a numpy.ndarray, got {type(maze_matrix).__name__}")
    if maze_matrix.size == 0:
        raise ValueError("maze_matrix is empty")
    if maze_matrix.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {maze_matrix.ndim} dimensions")
    if not (np.issubdtype(maze_matrix.dtype, np.number) or maze_matrix.dtype == np.bool_):
        raise TypeError(f"maze_matrix must contain numeric values, got dtype {maze_matrix.dtype}")
    return maze_matrix


def in_bounds(grid, row, col):
    """Return True if (row, col) lies inside the grid."""
    return 0 <= row < grid.shape[0] and 0 <= col < grid.shape[1]


def iter_open_neighbors(grid, row, col):
    """Yield the open (non-wall) four-connected neighbours of a cell."""
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if in_bounds(grid, n_row, n_col) and grid[n_row, n_col] != WALL_VALUE:
            yield (n_row, n_col)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs.

    Returns:
        tuple: (grid, start tuple, end tuple)

    Raises:
        TypeError / ValueError with a descriptive message on invalid input.
    """
    grid = coerce_grid(maze_matrix)
    start = coerce_point(start_point, "start_point")
    end = coerce_point(end_point, "end_point")
    for point, name in ((start, "start_point"), (end, "end_point")):
        if not in_bounds(grid, point[0], point[1]):
            raise ValueError(f"{name} {list(point)} is out of bounds for maze shape {grid.shape}")
        if grid[point[0], point[1]] == WALL_VALUE:
            raise ValueError(f"{name} {list(point)} is a wall")
    return grid, start, end


def reconstruct_path(parents, start, end):
    """Rebuild a [row, column] path list from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path


def reachable_cells(grid, start):
    """Return the set of open cells reachable from start (BFS)."""
    seen = {start}
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for neighbour in iter_open_neighbors(grid, row, col):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def build_result(path, explored, elapsed):
    """Build the standard search result dictionary."""
    return {
        "found_solution": bool(path),
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
    }
