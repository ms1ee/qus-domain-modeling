"""Shared helpers used by generators, solvers, the validator and utilities.

Coordinates are always ``[row, column]``. Internally they are represented as
tuples of Python ints; public results convert them to lists.
"""

from collections import deque

import numpy as np

from config import PASSABLE, WALL

NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def to_coordinate(point):
    """Convert a ``[row, column]`` coordinate into a tuple of ints.

    Args:
        point: list, tuple or numpy array with exactly two integers.

    Returns:
        tuple: ``(row, column)``.

    Raises:
        TypeError: If the point is not a sequence or its values are not integers.
        ValueError: If the point does not contain exactly two values.
    """
    if point is None:
        raise ValueError("coordinate is None; expected [row, column]")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)):
        raise TypeError(
            "coordinate must be a list or tuple [row, column], "
            f"got {type(point).__name__}"
        )
    if len(point) != 2:
        raise ValueError(f"coordinate must have exactly 2 values, got {len(point)}")
    row, col = point
    for value in (row, col):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"coordinate values must be integers, got {value!r}")
    return (int(row), int(col))


def in_bounds(shape, coord):
    """Return True if ``coord`` lies inside a matrix of the given shape."""
    return 0 <= coord[0] < shape[0] and 0 <= coord[1] < shape[1]


def iter_neighbors(coord, shape):
    """Yield the in-bounds 4-connected neighbours of ``coord``."""
    row, col = coord
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            yield (n_row, n_col)


def iter_cell_neighbors(cell, shape):
    """Yield ``(wall, neighbour_cell)`` pairs for maze cell grid stepping.

    Maze cells live on even indices. The wall between two adjacent cells sits
    exactly halfway between them.
    """
    row, col = cell
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + 2 * d_row, col + 2 * d_col
        if 0 <= n_row < shape[0] and 0 <= n_col < shape[1]:
            yield (row + d_row, col + d_col), (n_row, n_col)


def last_cell_index(size):
    """Return the largest even index that is a valid maze cell for ``size``."""
    return ((size - 1) // 2) * 2


def snap_to_cell(point, rows, cols):
    """Snap a point to the nearest maze cell at or above-left of it."""
    row = min(point[0] - point[0] % 2, last_cell_index(rows))
    col = min(point[1] - point[1] % 2, last_cell_index(cols))
    return (row, col)


def check_grid(maze_matrix):
    """Validate that the input is a non-empty 2D integer or boolean matrix.

    Returns:
        numpy.ndarray: The matrix converted to an ndarray (no copy guaranteed).

    Raises:
        ValueError: If the matrix is None, empty or not 2-dimensional.
        TypeError: If the matrix cannot be converted or has a non-integer dtype.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        grid = np.asarray(maze_matrix)
    except Exception as exc:  # noqa: BLE001 - report any conversion failure
        raise TypeError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if grid.size == 0:
        raise ValueError("maze matrix is empty")
    if grid.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {grid.ndim} dimension(s)")
    if not (np.issubdtype(grid.dtype, np.integer) or np.issubdtype(grid.dtype, np.bool_)):
        raise TypeError(
            f"maze matrix must contain integers (0 or 1), got dtype {grid.dtype}"
        )
    return grid


def check_binary_grid(maze_matrix):
    """Validate a maze matrix whose values must be exactly 0 or 1.

    Returns:
        numpy.ndarray: A uint8 copy of the matrix.

    Raises:
        ValueError / TypeError: On invalid structure, dtype or values.
    """
    grid = check_grid(maze_matrix)
    invalid = (grid != PASSABLE) & (grid != WALL)
    if np.any(invalid):
        sample = grid[invalid][:5].tolist()
        raise ValueError(f"maze matrix values must be 0 (path) or 1 (wall); found {sample}")
    return grid.astype(np.uint8)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate search inputs and build the passability mask.

    Returns:
        tuple: ``(passable, start, end)`` where ``passable`` is a boolean array.

    Raises:
        ValueError / TypeError: With a descriptive message on invalid input.
    """
    grid = check_grid(maze_matrix)
    start = to_coordinate(start_point)
    end = to_coordinate(end_point)
    shape = grid.shape
    for label, point in (("start", start), ("end", end)):
        if not in_bounds(shape, point):
            raise ValueError(
                f"{label} point {list(point)} is out of bounds for maze of shape {shape}"
            )
    passable = grid == PASSABLE
    if not passable[start]:
        raise ValueError(f"start point {list(start)} is a wall")
    if not passable[end]:
        raise ValueError(f"end point {list(end)} is a wall")
    return passable, start, end


def reconstruct_path(parents, end):
    """Rebuild a ``[row, column]`` path from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path


def make_result(algorithm, path, explored, elapsed, error=None):
    """Build the standard result dictionary returned by every solver."""
    path_list = [[int(r), int(c)] for r, c in path] if path else []
    return {
        "algorithm": algorithm,
        "found_solution": bool(path_list) and error is None,
        "path": path_list,
        "explored_nodes_count": int(explored),
        "search_time": float(elapsed),
        "path_length": len(path_list),
        "error": error,
    }


def count_regions(passable):
    """Count the 4-connected regions of passable cells."""
    shape = passable.shape
    seen = np.zeros(shape, dtype=bool)
    regions = 0
    for row, col in np.argwhere(passable):
        start = (int(row), int(col))
        if seen[start]:
            continue
        regions += 1
        seen[start] = True
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for nb in iter_neighbors(node, shape):
                if passable[nb] and not seen[nb]:
                    seen[nb] = True
                    queue.append(nb)
    return regions


def bfs_reachable(passable, start, end):
    """Return True if ``end`` is reachable from ``start`` over passable cells."""
    shape = passable.shape
    visited = np.zeros(shape, dtype=bool)
    visited[start] = True
    queue = deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            return True
        for nb in iter_neighbors(node, shape):
            if passable[nb] and not visited[nb]:
                visited[nb] = True
                queue.append(nb)
    return False
