"""Shared grid helpers used by generators, solvers, validator and utilities.

Maze layout convention used throughout the project:
    * A maze matrix is a 2D numpy.ndarray with dtype uint8; 0 = path, 1 = wall.
    * Coordinates are always [row, column].
    * Generated mazes place logical cells at even matrix indices (2*i, 2*j);
      odd-indexed positions between cells are either passages (0) or walls (1).
"""

from collections import deque

import numpy as np

from config import MIN_MAZE_SIZE

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def parse_size(size):
    """Parse a maze size given as an int or a (rows, cols) pair.

    Args:
        size: int or two-element sequence of integers.

    Returns:
        tuple[int, int]: (rows, cols) requested dimensions.

    Raises:
        TypeError: If the size has the wrong type.
        ValueError: If the size is negative, zero, or below the minimum.
    """
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)) and len(size) == 2:
        for value in size:
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
                raise TypeError("size values must be integers")
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if rows < MIN_MAZE_SIZE or cols < MIN_MAZE_SIZE:
        raise ValueError(
            f"maze size must be a positive integer of at least {MIN_MAZE_SIZE} "
            f"in each dimension, got {size}"
        )
    return rows, cols


def layout_for_size(rows, cols):
    """Compute the internal cell grid and the final matrix shape.

    The matrix always has odd dimensions so that cells sit at even indices and
    the bottom-right corner is a cell.

    Returns:
        tuple: (cell_rows, cell_cols, matrix_height, matrix_width)
    """
    cell_rows = (rows + 1) // 2
    cell_cols = (cols + 1) // 2
    return cell_rows, cell_cols, 2 * cell_rows - 1, 2 * cell_cols - 1


def normalize_point(point, shape, name="point"):
    """Convert a [row, col] point into a tuple of ints and check bounds.

    Raises:
        ValueError: If the point is None, has the wrong length, or is out of bounds.
        TypeError: If the point is not a pair of integers.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    if isinstance(point, (str, bytes)):
        raise TypeError(f"{name} must be a [row, column] pair")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair") from exc
    if len(values) != 2:
        raise ValueError(
            f"{name} must contain exactly two coordinates [row, column], got {len(values)}"
        )
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise TypeError(f"{name} coordinates must be integers, got {value!r}")
    row, col = int(values[0]), int(values[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze shape {tuple(shape)}"
        )
    return row, col


def check_maze_matrix(maze):
    """Validate that maze is a non-empty 2D integer matrix containing only 0 and 1.

    Returns:
        numpy.ndarray: the same matrix, if valid.

    Raises:
        TypeError: If the input is not a numpy array or has a non-integer dtype.
        ValueError: If the matrix is empty, not 2D, or contains values other than 0/1.
    """
    if not isinstance(maze, np.ndarray):
        raise TypeError(f"maze matrix must be a numpy.ndarray, got {type(maze).__name__}")
    if maze.size == 0:
        raise ValueError("maze matrix is empty")
    if maze.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {maze.ndim} dimensions")
    if maze.dtype.kind not in "biu":
        raise TypeError(f"maze matrix must have an integer dtype, got {maze.dtype}")
    if not np.isin(maze, (0, 1)).all():
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall) values")
    return maze


def prepare_search(maze, start_point, end_point):
    """Validate a maze and normalize start/end points for searching.

    Returns:
        tuple: (start, end) as (row, col) tuples of ints.

    Raises:
        TypeError / ValueError on invalid inputs, including walls at the endpoints.
    """
    check_maze_matrix(maze)
    start = normalize_point(start_point, maze.shape, "start_point")
    end = normalize_point(end_point, maze.shape, "end_point")
    if maze[start] != 0:
        raise ValueError(f"start_point [{start[0]}, {start[1]}] is a wall (value 1)")
    if maze[end] != 0:
        raise ValueError(f"end_point [{end[0]}, {end[1]}] is a wall (value 1)")
    return start, end


def open_neighbors(maze, node):
    """Return the 4-neighbours of node that are open paths (value 0)."""
    row, col = node
    height, width = maze.shape
    result = []
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < height and 0 <= n_col < width and maze[n_row, n_col] == 0:
            result.append((n_row, n_col))
    return result


def reachable_nodes(maze, start):
    """Return the set of open cells reachable from start (BFS flood fill)."""
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for neighbour in open_neighbors(maze, node):
            if neighbour not in seen:
                seen.add(neighbour)
                queue.append(neighbour)
    return seen


def count_components(maze):
    """Return the number of connected regions formed by open cells."""
    remaining = {(int(r), int(c)) for r, c in np.argwhere(maze == 0)}
    components = 0
    while remaining:
        start = next(iter(remaining))
        remaining -= reachable_nodes(maze, start)
        components += 1
    return components


def find_removable_walls(maze):
    """Return wall positions whose opposite neighbours are both open.

    Removing such a wall links two open cells and creates an additional route,
    so connectivity is preserved while the number of cycles grows.
    """
    walls = maze == 1
    vertical = np.zeros(maze.shape, dtype=bool)
    horizontal = np.zeros(maze.shape, dtype=bool)
    vertical[1:-1, :] = (maze[:-2, :] == 0) & (maze[2:, :] == 0)
    horizontal[:, 1:-1] = (maze[:, :-2] == 0) & (maze[:, 2:] == 0)
    candidates = walls & (vertical | horizontal)
    return [(int(r), int(c)) for r, c in np.argwhere(candidates)]


def reconstruct_path(parent, end):
    """Rebuild a path from a parent map ending at end (start maps to None)."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parent[node]
    path.reverse()
    return path


def path_to_lists(path):
    """Convert a list of (row, col) tuples into a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in path]
