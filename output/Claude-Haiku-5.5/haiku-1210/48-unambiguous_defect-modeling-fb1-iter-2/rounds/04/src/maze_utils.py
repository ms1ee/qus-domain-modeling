"""Shared helper functions for maze generation, solving and validation.

Conventions used across the project:
- A maze is a 2-D numpy.ndarray of dtype uint8 with 0 = open path, 1 = wall.
- Coordinates are [row, column] pairs.
- Path lists are lists of [row, column] lists.
"""

import math
from collections import deque

import numpy as np

DIRECTIONS = ((-1, 0), (1, 0), (0, -1), (0, 1))
MIN_MAZE_DIMENSION = 5


def _is_int(value):
    """Return True for Python or numpy integers (excluding bool)."""
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool)


def to_maze_array(maze_matrix):
    """Convert input to a validated uint8 maze matrix.

    Raises TypeError for non-numeric or unconvertible input and ValueError
    for empty, non-2D or out-of-range (not 0/1) data.
    """
    if maze_matrix is None:
        raise TypeError("maze_matrix must not be None")
    if isinstance(maze_matrix, (str, bytes, dict)):
        raise TypeError("maze_matrix must be a numpy.ndarray or a nested list of numbers")
    try:
        arr = np.asarray(maze_matrix)
    except Exception as exc:  # pragma: no cover - defensive
        raise TypeError(f"maze_matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze_matrix is empty")
    if arr.dtype == object or not (np.issubdtype(arr.dtype, np.number)
                                  or arr.dtype == np.bool_):
        raise TypeError("maze_matrix contains non-numeric values")
    if arr.ndim != 2:
        raise ValueError(f"maze_matrix must be 2-dimensional, got {arr.ndim} dimension(s)")
    if not np.isin(arr, (0, 1)).all():
        raise ValueError("maze_matrix values must be only 0 (path) or 1 (wall)")
    return arr.astype(np.uint8)


def normalize_size(size):
    """Normalize a maze size into a (rows, columns) tuple of ints.

    An int N produces (N, N). Raises TypeError for wrong types and
    ValueError for non-positive or too small dimensions.
    """
    if isinstance(size, bool):
        raise TypeError("size must be an int or a (rows, columns) pair")
    if _is_int(size):
        rows = cols = int(size)
    elif isinstance(size, (tuple, list, np.ndarray)) and len(size) == 2:
        if not all(_is_int(v) for v in size):
            raise TypeError("size dimensions must be integers")
        rows, cols = int(size[0]), int(size[1])
    else:
        raise TypeError("size must be an int or a (rows, columns) pair")
    if rows <= 0 or cols <= 0:
        raise ValueError(f"maze size must be positive, got {(rows, cols)}")
    if rows < MIN_MAZE_DIMENSION or cols < MIN_MAZE_DIMENSION:
        raise ValueError(
            f"maze size must be at least {MIN_MAZE_DIMENSION}x{MIN_MAZE_DIMENSION}, "
            f"got {(rows, cols)}")
    return rows, cols


def normalize_point(point, shape, name="point"):
    """Validate a [row, column] point against a matrix shape.

    Returns a tuple (row, column) of Python ints.
    """
    if point is None:
        raise TypeError(f"{name} must not be None")
    try:
        seq = list(point)
    except TypeError as exc:
        raise TypeError(f"{name} must be a [row, column] pair") from exc
    if len(seq) != 2:
        raise ValueError(f"{name} must contain exactly two coordinates")
    if not all(_is_int(v) for v in seq):
        raise TypeError(f"{name} coordinates must be integers")
    row, col = int(seq[0]), int(seq[1])
    if not (0 <= row < shape[0] and 0 <= col < shape[1]):
        raise ValueError(
            f"{name} {[row, col]} is out of bounds for maze of shape {tuple(shape)}")
    return row, col


def snap_to_cell(point, shape):
    """Map a matrix point to the nearest carved cell position (odd row/col).

    Cells of a maze are placed at odd indices. The returned tuple is the
    matrix position of the cell that contains or is nearest to the point.
    """
    rows, cols = shape
    n_rows = (rows - 1) // 2
    n_cols = (cols - 1) // 2
    row, col = point
    cell_row = min(max((row - 1) // 2, 0), n_rows - 1)
    cell_col = min(max((col - 1) // 2, 0), n_cols - 1)
    return 2 * cell_row + 1, 2 * cell_col + 1


def _grid_neighbors(shape, row, col):
    """Yield in-bounds 4-neighbours of (row, col)."""
    rows, cols = shape
    for d_row, d_col in DIRECTIONS:
        n_row, n_col = row + d_row, col + d_col
        if 0 <= n_row < rows and 0 <= n_col < cols:
            yield n_row, n_col


def open_neighbors(maze, row, col):
    """Return list of open (0-valued) 4-neighbours of (row, col)."""
    result = []
    for n_row, n_col in _grid_neighbors(maze.shape, row, col):
        if maze[n_row, n_col] == 0:
            result.append((n_row, n_col))
    return result


def count_open_neighbors(maze, row, col):
    """Count open 4-neighbours of (row, col)."""
    return len(open_neighbors(maze, row, col))


def bfs_distances(maze, start):
    """Return a distance matrix from start over open cells (-1 = unreachable)."""
    dist = np.full(maze.shape, -1, dtype=np.int64)
    dist[start] = 0
    queue = deque([start])
    while queue:
        current = queue.popleft()
        base = int(dist[current])
        for nb in open_neighbors(maze, current[0], current[1]):
            if dist[nb] < 0:
                dist[nb] = base + 1
                queue.append(nb)
    return dist


def count_components(maze):
    """Count connected components of open cells in a maze."""
    open_mask = np.asarray(maze) == 0
    seen = np.zeros(open_mask.shape, dtype=bool)
    count = 0
    for row, col in np.argwhere(open_mask):
        row, col = int(row), int(col)
        if seen[row, col]:
            continue
        count += 1
        seen[row, col] = True
        queue = deque([(row, col)])
        while queue:
            c_row, c_col = queue.popleft()
            for n_row, n_col in _grid_neighbors(open_mask.shape, c_row, c_col):
                if open_mask[n_row, n_col] and not seen[n_row, n_col]:
                    seen[n_row, n_col] = True
                    queue.append((n_row, n_col))
    return count


def find_farthest_point(maze, start):
    """Return the open cell farthest (in steps) from start."""
    dist = bfs_distances(maze, start)
    index = np.unravel_index(np.argmax(dist), dist.shape)
    return int(index[0]), int(index[1])


def reconstruct_path(parent, start, end):
    """Rebuild the path start->end from a parent mapping."""
    path = [end]
    current = end
    while current != start:
        current = parent[current]
        path.append(current)
    path.reverse()
    return path


def path_to_list(path):
    """Convert a list of (row, col) tuples to a list of [row, col] lists."""
    return [[int(row), int(col)] for row, col in path]


def build_search_result(found, path, explored, elapsed):
    """Build the standard search result dictionary.

    path_length is the number of coordinates in the returned path list
    (including start and end), so it always equals len(path).
    """
    path_list = path_to_list(path) if found else []
    length = len(path_list)
    return {
        "found_solution": bool(found),
        "path": path_list,
        "explored_nodes_count": int(explored),
        "path_length": int(length),
        "search_time": float(elapsed),
    }


def prepare_search_inputs(maze_matrix, start_point, end_point):
    """Validate maze and endpoints for a search.

    Returns (maze, start, end) where maze is uint8 and start/end are tuples.
    """
    maze = to_maze_array(maze_matrix)
    start = normalize_point(start_point, maze.shape, "start_point")
    end = normalize_point(end_point, maze.shape, "end_point")
    if maze[start] != 0:
        raise ValueError(f"start_point {list(start)} is a wall")
    if maze[end] != 0:
        raise ValueError(f"end_point {list(end)} is a wall")
    return maze, start, end


def euclidean(a, b):
    """Euclidean distance between two grid cells."""
    return math.hypot(a[0] - b[0], a[1] - b[1])
