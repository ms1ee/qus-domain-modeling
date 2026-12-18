"""Shared grid helpers for maze generation, solving and validation.

Conventions used throughout the project:
    * A maze is a 2-D integer array indexed as [row, column].
    * 0 marks a path cell, 1 marks a wall cell.
    * Coordinates are [row, column] lists at the API boundary and
      (row, column) tuples internally.
"""

import time
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def is_integer(value):
    """Return True for Python or NumPy integers (booleans are excluded)."""
    return isinstance(value, (int, np.integer)) and not isinstance(
        value, (bool, np.bool_)
    )


def parse_size(size):
    """Parse a maze size given as an int (square) or a (rows, cols) pair.

    Raises:
        ValueError: if the size is malformed, negative or smaller than 3x3.
    """
    if is_integer(size):
        rows = cols = int(size)
    else:
        try:
            items = list(size)
        except TypeError as exc:
            raise ValueError(
                "maze size must be an integer or a pair (rows, cols)"
            ) from exc
        if len(items) != 2 or not all(is_integer(v) for v in items):
            raise ValueError("maze size must be a pair of integers (rows, cols)")
        rows, cols = int(items[0]), int(items[1])
    if rows < 0 or cols < 0:
        raise ValueError(f"negative maze size is not allowed: {(rows, cols)}")
    if rows < 3 or cols < 3:
        raise ValueError(f"maze size must be at least 3x3, got {(rows, cols)}")
    return rows, cols


def parse_point(point, name="point"):
    """Convert a [row, column] sequence into an (int, int) tuple.

    Raises:
        ValueError: if the point is not a two-element sequence of integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence [row, column]")
    try:
        items = list(point)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence [row, column]") from exc
    if len(items) != 2:
        raise ValueError(f"{name} must contain exactly two values [row, column]")
    if not all(is_integer(v) for v in items):
        raise ValueError(f"{name} coordinates must be integers")
    return int(items[0]), int(items[1])


def check_in_bounds(point, shape, name="point"):
    """Raise ValueError if the (row, col) point lies outside the shape."""
    row, col = point
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}"
        )


def coerce_maze(maze_matrix):
    """Validate that the input is a usable 2-D 0/1 integer maze.

    Returns:
        numpy.ndarray: the maze (not copied).

    Raises:
        ValueError: with a descriptive message for any invalid input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix must not be None")
    if isinstance(maze_matrix, np.ndarray):
        maze = maze_matrix
    else:
        try:
            maze = np.asarray(maze_matrix)
        except Exception as exc:  # noqa: BLE001 - report any conversion failure
            raise ValueError("maze matrix cannot be converted to an array") from exc
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(
            f"maze matrix must be 2-dimensional, got shape {maze.shape}"
        )
    if maze.dtype.kind not in "biu":
        raise ValueError(
            f"maze matrix must contain integer values, got dtype {maze.dtype}"
        )
    if np.any((maze != 0) & (maze != 1)):
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall)")
    return maze


def snap_to_node(point, shape, parity):
    """Snap a point onto the node lattice of a maze.

    parity 0 -> nodes at even row/column indices (DFS generator).
    parity 1 -> nodes at odd row/column indices, excluding the border (PRIM).
    """
    row, col = point
    return (_snap_axis(row, shape[0], parity), _snap_axis(col, shape[1], parity))


def _snap_axis(value, size, parity):
    if parity == 0:
        value = min(max(value, 0), size - 1)
        if value % 2:
            value -= 1
        return value
    value = min(max(value, 1), size - 2)
    if value % 2 == 0:
        value = value - 1 if value - 1 >= 1 else value + 1
    return value


def open_neighbors(maze, row, col):
    """Yield the in-bounds 4-neighbours of (row, col) that are path cells."""
    rows, cols = maze.shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols and maze[n_row, n_col] == 0:
            yield n_row, n_col


def distances_from(maze, start):
    """Breadth-first distances from start; unreachable cells are -1."""
    dist = np.full(maze.shape, -1, dtype=np.int32)
    dist[start] = 0
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        for n_row, n_col in open_neighbors(maze, row, col):
            if dist[n_row, n_col] < 0:
                dist[n_row, n_col] = dist[row, col] + 1
                queue.append((n_row, n_col))
    return dist


def farthest_point(maze, start):
    """Return the path cell with the largest BFS distance from start."""
    dist = distances_from(maze, start)
    row, col = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return int(row), int(col)


def is_connected(maze):
    """True if all path cells form a single connected region."""
    open_cells = np.argwhere(maze == 0)
    if len(open_cells) == 0:
        return True
    first = (int(open_cells[0][0]), int(open_cells[0][1]))
    dist = distances_from(maze, first)
    return bool(np.all((maze != 0) | (dist >= 0)))


def build_result(path_cells, explored, elapsed, visit_order):
    """Assemble the standard solver result dictionary.

    path_cells must be ordered from end to start.
    """
    path = [[int(r), int(c)] for r, c in path_cells]
    return {
        "found_solution": len(path) > 0,
        "path": path,
        "explored_nodes_count": int(explored),
        "path_length": len(path),
        "search_time": float(elapsed),
        "visit_order": [[int(r), int(c)] for r, c in visit_order],
    }


def timer():
    """Return a high-resolution timestamp."""
    return time.perf_counter()
