"""Shared helpers for maze generation, solving, validation and analysis.

Conventions used across the project:
* Maze matrices are 2-D numpy arrays where 0 = passable path and 1 = wall.
* Coordinates are [row, column] pairs.
"""

from collections import deque

import numpy as np

from config import PATH_VALUE, WALL_VALUE

# up, down, left, right
NEIGHBOR_OFFSETS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def _as_int(value, name):
    """Return value as a Python int, rejecting bools and non-integers."""
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise TypeError(f"{name} values must be integers, got {value!r}")
    return int(value)


def normalize_size(size):
    """Convert a size argument (int or (rows, cols)) into a (rows, cols) tuple.

    Raises:
        TypeError: if the size has an unsupported type.
        ValueError: if the size is malformed or not positive.
    """
    if isinstance(size, bool):
        raise TypeError("size must be an integer or a (rows, cols) pair, not a bool")
    if isinstance(size, (int, np.integer)):
        rows = cols = int(size)
    elif isinstance(size, (list, tuple, np.ndarray)):
        if len(size) != 2:
            raise ValueError("size must contain exactly two values (rows, cols)")
        rows = _as_int(size[0], "size")
        cols = _as_int(size[1], "size")
    else:
        raise TypeError("size must be an integer or a (rows, cols) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got ({rows}, {cols})")
    return rows, cols


def normalize_point(point, shape, name="point"):
    """Convert a [row, column] point into an (int, int) tuple.

    Args:
        point: list, tuple or ndarray with two integer entries.
        shape: maze shape used for bounds checking.
        name: argument name used in error messages.

    Raises:
        TypeError / ValueError on malformed or out-of-bounds points.
    """
    if point is None:
        raise ValueError(f"{name} must not be None")
    try:
        values = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair") from exc
    if len(values) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates [row, column]")
    row = _as_int(values[0], name)
    col = _as_int(values[1], name)
    if shape is not None and not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} [{row}, {col}] is out of bounds for maze of shape {tuple(shape)}"
        )
    return row, col


def to_coordinate_list(points):
    """Convert an iterable of (row, col) tuples into a list of [row, col] lists."""
    return [[int(r), int(c)] for r, c in points]


def in_bounds(row, col, shape):
    """Return True if (row, col) lies inside the given shape."""
    return 0 <= row < shape[0] and 0 <= col < shape[1]


def iter_neighbors(row, col, shape):
    """Yield in-bounds 4-neighbours of (row, col)."""
    for d_row, d_col in NEIGHBOR_OFFSETS:
        n_row, n_col = row + d_row, col + d_col
        if in_bounds(n_row, n_col, shape):
            yield n_row, n_col


def as_maze_array(maze_matrix):
    """Validate a maze matrix and return it as a uint8 numpy array.

    Raises:
        TypeError: for non-numeric content.
        ValueError: for None, empty, non-2D or out-of-range (not 0/1) content.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise TypeError(f"maze matrix could not be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got shape {arr.shape}")
    if arr.dtype != np.bool_ and not np.issubdtype(arr.dtype, np.number):
        raise TypeError(f"maze matrix must contain numeric values, got dtype {arr.dtype}")
    if not np.isin(arr, (PATH_VALUE, WALL_VALUE)).all():
        bad = sorted({v.item() for v in np.unique(arr) if v not in (PATH_VALUE, WALL_VALUE)})
        raise ValueError(f"maze matrix may only contain 0 (path) and 1 (wall); found {bad}")
    return arr.astype(np.uint8)


def prepare_search(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search. Returns (maze, start, end)."""
    maze = as_maze_array(maze_matrix)
    start = normalize_point(start_point, maze.shape, "start_point")
    end = normalize_point(end_point, maze.shape, "end_point")
    if maze[start] != PATH_VALUE:
        raise ValueError(f"start_point [{start[0]}, {start[1]}] is a wall")
    if maze[end] != PATH_VALUE:
        raise ValueError(f"end_point [{end[0]}, {end[1]}] is a wall")
    return maze, start, end


def reconstruct_path(parents, end):
    """Rebuild a start->end path from a parent dictionary."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def bfs_distances(maze, start):
    """Return a matrix of BFS step distances from start (-1 for unreachable)."""
    shape = maze.shape
    dist = np.full(shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        row, col = queue.popleft()
        next_dist = dist[row, col] + 1
        for n_row, n_col in iter_neighbors(row, col, shape):
            if maze[n_row, n_col] == PATH_VALUE and dist[n_row, n_col] < 0:
                dist[n_row, n_col] = next_dist
                queue.append((n_row, n_col))
    return dist


def farthest_point(maze, start):
    """Return the (row, col) of the path cell farthest from start."""
    dist = bfs_distances(maze, start)
    idx = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return int(idx[0]), int(idx[1])


def count_components(maze):
    """Count connected components formed by passable cells."""
    shape = maze.shape
    seen = np.zeros(shape, dtype=bool)
    components = 0
    for row, col in np.argwhere(maze == PATH_VALUE):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        components += 1
        seen[row, col] = True
        queue = deque([(row, col)])
        while queue:
            r, c = queue.popleft()
            for n_row, n_col in iter_neighbors(r, c, shape):
                if maze[n_row, n_col] == PATH_VALUE and not seen[n_row, n_col]:
                    seen[n_row, n_col] = True
                    queue.append((n_row, n_col))
    return components
